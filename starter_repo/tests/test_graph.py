"""ingest() adds or updates ONE record without rebuilding the graph."""
import pytest

from fabric import build, ingest


@pytest.fixture
def G():
    # fresh graph per test: ingest() mutates it
    return build()


def snapshot(G):
    """Every node and edge, with their data, so we can prove nothing else changed."""
    nodes = {n: dict(d) for n, d in G.nodes(data=True)}
    edges = {(u, v): dict(d) for u, v, d in G.edges(data=True)}
    return nodes, edges


NEW_TICKET = {"ticket_id": "ZD-40001", "org_name": "Acme", "requester_email": "ops@acme.com",
              "subject": "Login slow", "priority": "P3", "status": "open",
              "created": "2026-09-14", "updated": "2026-09-14"}


def test_ingest_adds_one_record_without_rebuilding(G):
    graph_id = id(G)
    nodes_before, edges_before = snapshot(G)

    res = ingest(G, NEW_TICKET)                         # source detected from "ticket_id"

    assert id(G) == graph_id                            # same object, not a rebuilt one
    assert res["account_id"] == "ACC-1003"
    assert res["method"] == "email_domain"
    assert G.edges["ZD-40001", "ACC-1003"]["type"] == "BELONGS_TO"
    assert G.edges["person:ops@acme.com", "ZD-40001"]["type"] == "REQUESTED"

    # Everything that was there before is still there, unchanged.
    nodes_after, edges_after = snapshot(G)
    assert set(nodes_after) - set(nodes_before) == {"ZD-40001", "person:ops@acme.com"}
    assert all(nodes_after[n] == d for n, d in nodes_before.items())
    assert set(edges_after) - set(edges_before) == {("ZD-40001", "ACC-1003"),
                                                    ("person:ops@acme.com", "ZD-40001")}
    assert all(edges_after[e] == d for e, d in edges_before.items())


def test_resending_a_record_updates_it_instead_of_duplicating(G):
    ingest(G, NEW_TICKET)
    n_nodes, n_edges = G.number_of_nodes(), G.number_of_edges()

    # Same ticket id, now from a Kestrel address: the old Acme link must be replaced.
    moved = {**NEW_TICKET, "requester_email": "it@kestrel-semi.com"}
    res = ingest(G, moved)

    assert res["account_id"] == "ACC-1010"
    assert not G.has_edge("ZD-40001", "ACC-1003")       # stale link removed
    assert G.has_edge("ZD-40001", "ACC-1010")
    assert [v for _, v in G.out_edges("ZD-40001")] == ["ACC-1010"]   # exactly one account link
    # one new person (it@kestrel-semi.com); the ticket itself was not duplicated
    assert G.number_of_nodes() == n_nodes + 1
    assert G.number_of_edges() == n_edges


def test_new_account_resolves_a_previously_unresolved_record(G):
    # GONG-9009 (Summit Ridge Partners) has no account in Salesforce yet.
    assert G.nodes["GONG-9009"]["resolution"]["account_id"] is None

    ingest(G, {"account_id": "ACC-2001", "account_name": "Summit Ridge Partners",
               "website": "summitridgepartners.com", "segment": "Mid-Market",
               "owner_email": "dana.reyes@sbigrowth.com", "arr_usd": "0", "region": "NAM"})

    res = G.nodes["GONG-9009"]["resolution"]
    assert res["account_id"] == "ACC-2001"
    assert res["method"] == "email_domain"
    assert G.has_edge("GONG-9009", "ACC-2001")

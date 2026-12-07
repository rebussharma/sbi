"""GTM Knowledge Fabric: link Gong calls, Zendesk tickets and contracts to Salesforce accounts.

Public entry points:
    build()  -> load every file in data/ and return the finished graph
    ingest() -> add ONE record to an existing graph without rebuilding it
"""
from datetime import date

from .extract import load_all
from .graph import build_graph, ingest as _graph_ingest

TODAY = date(2026, 9, 14)  # dataset snapshot date; keep this a parameter


def build(data_dir=None, today=TODAY):
    """Load all four sources, resolve every record, and return the graph.

    e.g. G = build()
         G.nodes["ZD-33104"]["resolution"] -> {"account_id": "ACC-1010", "method": "email_domain", ...}

    Args:
        data_dir (str | Path | None): folder with the raw files; None = the repo's data/.
        today (date): the "as of" date for date-based answers, stored in G.graph["as_of"].

    Returns:
        nx.DiGraph: the finished graph.
    """
    G = build_graph(load_all(data_dir))
    G.graph["as_of"] = today          # answers read it from here, never date.today()
    return G


def ingest(graph, record, source=None):
    """Add or update ONE record of any source type, without rebuilding the graph.

    Used live in the defense. Re-sending an existing record id updates it, not duplicates it.
    Thin wrapper around graph.ingest() so callers only need `from fabric import ingest`.

    e.g. ingest(G, {"ticket_id": "ZD-40001", "org_name": "Acme", "requester_email": "ops@acme.com"})
         -> {"account_id": "ACC-1003", "method": "email_domain", "confidence": 0.95, ...}

    Args:
        graph (nx.DiGraph): a graph from build(), changed in place.
        record (dict): one raw record.
        source (str | None): "account", "opportunity", "gong", "zendesk", "contract";
            None = detect it from the record's id field.

    Returns:
        dict | None: the resolver's answer for a call/ticket/contract, else None.
    """
    return _graph_ingest(graph, record, source)

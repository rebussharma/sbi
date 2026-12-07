"""
The knowledge graph: connects Salesforce accounts to every opportunity, call,
ticket, contract and person that belongs to them.

                    GONG-9008 (call)
                        │ BELONGS_TO {email_domain, 0.95}
                        ▼
    ZD-33104 ───► ACC-1010 Kestrel ◄─── CTR-7005 (contract)
    (ticket)            ▲               BELONGS_TO {name_exact, 0.8}
                        │ FOR_ACCOUNT
          OPP-5504 (opportunity)

Nodes (one networkx DiGraph; every edge has a FROM and a TO):
    - id = the record's own id: "ACC-1010", "OPP-5504", "GONG-9008", "ZD-33104", "CTR-7005"
    - people use "person:<email>" so they can never collide with a record id
    - every node has a "type": account, opportunity, call, ticket, contract, person
    - the raw row is kept whole under "record" (G.nodes["ZD-33104"]["record"]), not
      spread onto the node: opportunities have their own "type" column (Expansion/Renewal)
      that would clash with the node "type"

Edges (always point "up" toward the account, or from a person to a record):
    opportunity --FOR_ACCOUNT-->      account   Salesforce foreign key, certain
    call/ticket/contract --BELONGS_TO--> account resolver result; method, confidence,
                                                 notes live ON the edge
    account     --OWNED_BY-->         person    the SBI rep who owns the account
    person      --PARTICIPATED_IN-->  call      Gong participants
    person      --REQUESTED-->        ticket    Zendesk requester

Build order (build_graph() calls ingest() for every record, so the live demo and the
full build run the SAME code):
    1. start with an empty graph
    2. add accounts first: they are the source of truth the resolver matches against
    3. add opportunities (already carry account_id, no resolving)
    4. add calls, tickets and contracts (resolved against the accounts)
    5. add the people on each record
"""

import networkx as nx

from .resolver import build_account_lookup, resolve

# 1. start with new graph
def new_graph():
    """Make an empty graph, ready to receive records.

    - DiGraph = directed graph: every edge goes FROM one node TO another
    - G.graph is a dict for data about the graph as a whole. We reserve "index" there
      for the resolver's account cheat sheet, filled in when accounts are added (step 2).
      Keeping it on G means ingest() only needs the graph, not a separate lookup.

    Returns:
        nx.DiGraph: empty graph with G.graph["index"] == [].
    """
    G = nx.DiGraph()
    G.graph["index"] = []
    return G

# Step 2: add accounts
def add_account(G, record):
    """Add one Salesforce account as a node and register it in the resolver's index.

    Appending to G.graph["index"] (not rebuilding it) is what lets a later call,
    ticket or contract resolve against an account added at runtime.

    e.g. {"account_id": "ACC-1010", "account_name": "Kestrel Semiconductor",
          "website": "kestrel-semi.com", ...}
      -> node  "ACC-1010" with type "account" and the row
      -> index gains {"account_id": "ACC-1010", "domain": "kestrel-semi.com",
                      "name": "kestrel semiconductor"}

    Args:
        G (nx.DiGraph): the graph, changed in place.
        record (dict): one row from salesforce_accounts.csv.
    """
    G.add_node(record['account_id'], type="account", record=record)

    # add this account's cleaned domain + name to the cheat sheet
    G.graph["index"] += build_account_lookup([record])
    add_people(G, record, "account")

# Step 3: add opportunities
def add_opportunity(G, record):
    """Add one opportunity as a node, with an edge to its account.

    No resolving needed: Salesforce already wrote the account_id on the opportunity.

    e.g. {"opp_id": "OPP-5504", "account_id": "ACC-1010", "type": "Expansion", ...}
      -> node "OPP-5504" with type "opportunity" (the row's own "type" stays in "record")
      -> edge OPP-5504 --FOR_ACCOUNT--> ACC-1010

    Args:
        G (nx.DiGraph): the graph, changed in place.
        record (dict): one row from salesforce_opportunities.csv.
    """
    G.add_node(record["opp_id"], type="opportunity", record=record)
    G.add_edge(record["opp_id"], record["account_id"], type="FOR_ACCOUNT")

# Step 4: add calls, tickets and contracts
# For each source: which field holds the record's id, and what type of node it becomes.
ID_FIELD = {"gong": "call_id", "zendesk": "ticket_id", "contract": "doc_id"}
NODE_TYPE = {"gong": "call", "zendesk": "ticket", "contract": "contract"}

def add_record(G, record, source):
    """Add one call / ticket / contract, ask the resolver which account it belongs to,
    and add an edge to that account if there is one.

    The node is ALWAYS added, with the resolver's answer stored on it under
    "resolution"; question 3 reads that to list unresolved records.

    e.g. linked:
      source "zendesk", {"ticket_id": "ZD-33104", "requester_email": "it.helpdesk@kestrel-semi.com", ...}
      -> resolver says {"account_id": "ACC-1010", "method": "email_domain", "confidence": 0.95, ...}
      -> node "ZD-33104" with type "ticket", source "zendesk", the row, and the resolver's answer
      -> edge ZD-33104 --BELONGS_TO {email_domain, 0.95, "matched kestrel-semi.com"}--> ACC-1010

    e.g. unresolved:
      source "gong", {"call_id": "GONG-9009", "account_free_text": "Summit Ridge Partners", ...}
      -> resolver says {"account_id": None, "method": "no_match", ...}
      -> node "GONG-9009" only, no edge

    Args:
        G (nx.DiGraph): the graph, changed in place.
        record (dict): one raw record from that source.
        source (str): one of "gong", "zendesk", "contract".

    Returns:
        dict: the resolver's answer (account_id, method, confidence, notes).
    """
    rid = record[ID_FIELD[source]]
    res = resolve(source, record, G.graph["index"])

    # The dot is ALWAYS added, even with no account: question 3 needs to find those.
    G.add_node(rid, type=NODE_TYPE[source], source=source, record=record, resolution=res)

    # Only draw a line when the resolver found an account. Never guess.
    # The evidence goes ON the line, so every link can explain why it exists.
    if res["account_id"]:
        G.add_edge(rid, res["account_id"], type="BELONGS_TO",
                   method=res["method"], confidence=res["confidence"], notes=res["notes"])
    add_people(G, record, source)
    return res


# Step 5: add people

def add_person(G, email, name=None):
    """One node per email address, with id "person:<email>".

    The same email seen twice (e.g. on a call AND a ticket) reuses the SAME node,
    which is how a person ends up connecting records from different systems.

    e.g. add_person(G, "Wei.Chen@kestrel-semi.com", "Wei Chen") -> "person:wei.chen@kestrel-semi.com"
         add_person(G, "wei.chen@kestrel-semi.com")             -> same id, node not re-added
         add_person(G, None)                                    -> None

    Args:
        G (nx.DiGraph): the graph, changed in place.
        email (str | None): the person's email; lowercased for the id.
        name (str | None): display name, if the source has one.

    Returns:
        str | None: the person's node id, or None if there is no email.
    """
    if not email:
        return None                            # no email -> can't tell who it is
    pid = "person:" + email.strip().lower()
    if pid not in G:
        G.add_node(pid, type="person", name=name)
    return pid


def add_people(G, record, source):
    """Add the edges between a record and the people on it.

    account:  ACC-1010 --OWNED_BY--> person:j.okafor@sbigrowth.com
    gong:     person:wei.chen@kestrel-semi.com --PARTICIPATED_IN--> GONG-9008
              (every participant, including our own reps)
    zendesk:  person:wei.chen@kestrel-semi.com --REQUESTED--> ZD-33105
    contract / opportunity: no people fields, nothing to do

    Args:
        G (nx.DiGraph): the graph, changed in place.
        record (dict): one raw record.
        source (str): "account", "gong", "zendesk", "contract" or "opportunity".
    """
    if source == "account":
        owner = add_person(G, record.get("owner_email"))
        if owner:
            G.add_edge(record["account_id"], owner, type="OWNED_BY")
    elif source == "gong":
        for p in record.get("participants", []):
            pid = add_person(G, p.get("email"), p.get("name"))
            if pid:
                G.add_edge(pid, record["call_id"], type="PARTICIPATED_IN")
    elif source == "zendesk":
        pid = add_person(G, record.get("requester_email"))
        if pid:
            G.add_edge(pid, record["ticket_id"], type="REQUESTED")

# Step 6: ingest one record / build the whole graph
def detect_source(record):
    """Work out what kind of record this is from its id field.

    {"opp_id": ..., "account_id": ...} -> "opportunity"
    {"call_id": ...}                   -> "gong"
    {"ticket_id": ...}                 -> "zendesk"
    {"doc_id": ...}                    -> "contract"
    {"account_id": ...}                -> "account"
    {"foo": ...}                       -> ValueError (never guess)

    Opportunity is checked BEFORE account, because opportunities also have an account_id.

    Args:
        record (dict): one raw record of any source.

    Returns:
        str: "opportunity", "gong", "zendesk", "contract" or "account".
    """
    if "opp_id" in record:
        return "opportunity"
    for source, field in ID_FIELD.items():          # gong / zendesk / contract
        if field in record:
            return source
    if "account_id" in record:
        return "account"
    raise ValueError(f"unknown record: {list(record)}")   # never guess


def ingest(G, record, source=None):
    """Add or update ONE record of any type. Nothing else in the graph is rebuilt.

    New record: added like build_graph() would add it.
    Re-sent record (id already in the graph): its old edges are removed first, so we
    never keep a stale link or a duplicate. Then it is added fresh.
    New account: every unresolved record is resolved again, since this account
    may be the missing match (e.g. adding a Summit Ridge account links GONG-9009).

    e.g. ingest(G, {"ticket_id": "ZD-40001", "requester_email": "ops@acme.com", ...})
      -> source detected as "zendesk"
      -> node ZD-40001 --BELONGS_TO {email_domain, 0.95}--> ACC-1003
      -> returns {"account_id": "ACC-1003", "method": "email_domain", ...}

    Args:
        G (nx.DiGraph): the graph, changed in place.
        record (dict): one raw record of any source.
        source (str | None): "account", "opportunity", "gong", "zendesk", "contract";
            None means work it out with detect_source().

    Returns:
        dict | None: the resolver's answer for a call/ticket/contract;
            None for an account or opportunity (nothing to resolve).
    """
    source = source or detect_source(record)

    if source == "account":
        aid = record["account_id"]
        if aid in G:
            G.remove_edges_from(list(G.out_edges(aid)))            # old owner line
            G.graph["index"] = [e for e in G.graph["index"] if e["account_id"] != aid]
            # (lines INTO the account, from its calls/tickets/opps, are kept)
        add_account(G, record)
        # A new account may be the missing piece for a record that was unresolved
        # (e.g. GONG-9009 Summit Ridge): give every unresolved record another try.
        for rid, d in list(G.nodes(data=True)):
            if d.get("resolution") and d["resolution"]["account_id"] is None:
                ingest(G, d["record"], d["source"])
        return None

    if source == "opportunity":
        if record["opp_id"] in G:
            G.remove_edges_from(list(G.out_edges(record["opp_id"])))   # old account line
        add_opportunity(G, record)
        return None

    # call / ticket / contract
    rid = record[ID_FIELD[source]]
    if rid in G:
        G.remove_edges_from(list(G.out_edges(rid)))   # old BELONGS_TO line
        G.remove_edges_from(list(G.in_edges(rid)))    # old people lines
    return add_record(G, record, source)


def build_graph(data):
    """The whole graph = ingest every record, accounts first.

    Same code path as live ingest, so what works here works in the demo.
    Accounts go first so the resolver's index is full before any call,
    ticket or contract is matched.

    Args:
        data (dict): output of extract.load_all().

    Returns:
        nx.DiGraph: the finished graph; its index is in G.graph["index"].
    """
    G = new_graph()
    for key in ("accounts", "opportunities", "calls", "tickets", "contracts"):
        for record in data[key]:
            ingest(G, record)
    return G


# Step 7: generic queries the three answers are built from

def nodes_of_type(G, node_type):
    """All nodes of one type.

    nodes_of_type(G, "contract") -> ["CTR-7001", ..., "CTR-7009"]
    nodes_of_type(G, "person")   -> ["person:dana.reyes@sbigrowth.com", ...]

    Args:
        G (nx.DiGraph): the graph.
        node_type (str): account, opportunity, call, ticket, contract or person.

    Returns:
        list[str]: node ids, in insertion order.
    """
    return [n for n, d in G.nodes(data=True) if d.get("type") == node_type]


def account_of(G, rid):
    """The account a record points to, or None.

    Follows the record's FOR_ACCOUNT or BELONGS_TO edge; a record has at most one.

    account_of(G, "OPP-5504")  -> "ACC-1010"   (FOR_ACCOUNT)
    account_of(G, "ZD-33104")  -> "ACC-1010"   (BELONGS_TO)
    account_of(G, "GONG-9009") -> None         (unresolved, no edge)

    Args:
        G (nx.DiGraph): the graph.
        rid (str): a record's node id.

    Returns:
        str | None: the account id, or None if the record isn't linked.
    """
    for _, target, d in G.out_edges(rid, data=True):
        if d["type"] in ("BELONGS_TO", "FOR_ACCOUNT"):
            return target
    return None


def link_evidence(G, rid):
    """The data on a record's edge to its account: WHY it was linked.

    link_evidence(G, "ZD-33104")  -> {"type": "BELONGS_TO", "method": "email_domain",
                                      "confidence": 0.95, "notes": "matched kestrel-semi.com"}
    link_evidence(G, "OPP-5504")  -> {"type": "FOR_ACCOUNT"}   (Salesforce key, no evidence needed)
    link_evidence(G, "GONG-9009") -> None                      (unresolved; see its "resolution")

    Args:
        G (nx.DiGraph): the graph.
        rid (str): a record's node id.

    Returns:
        dict | None: the edge's attributes, or None if the record isn't linked.
    """
    acc = account_of(G, rid)
    return G.edges[rid, acc] if acc else None


def records_for_account(G, account_id, node_type=None):
    """Everything pointing at an account, optionally only one type.

    records_for_account(G, "ACC-1010")           -> ["OPP-5504", "GONG-9008", "ZD-33104",
                                                     "ZD-33105", "CTR-7005"]
    records_for_account(G, "ACC-1010", "ticket") -> ["ZD-33104", "ZD-33105"]

    Only follows FOR_ACCOUNT and BELONGS_TO edges, so the owner (OWNED_BY) is not included.

    Args:
        G (nx.DiGraph): the graph.
        account_id (str): e.g. "ACC-1010".
        node_type (str | None): keep only this type ("call", "ticket", ...); None = all.

    Returns:
        list[str]: node ids of the records linked to the account.
    """
    out = []
    for src, _, d in G.in_edges(account_id, data=True):
        if d["type"] in ("BELONGS_TO", "FOR_ACCOUNT"):
            if node_type is None or G.nodes[src]["type"] == node_type:
                out.append(src)
    return out

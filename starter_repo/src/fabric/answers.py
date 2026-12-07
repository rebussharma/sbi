"""
    Answers 3 business questions, writes to answers.md

    Every answer is a generic graph query (graph.nodes_of_type, records_for_account,
    account_of, link_evidence); there is no per-question data access.
"""

from datetime import date, timedelta
from pathlib import Path

from .graph import account_of, link_evidence, nodes_of_type, records_for_account
from .normalize import domain_from_email, is_free_mail
from .resolver import INTERNAL_DOMAIN, extract_signals

# Lowercase substrings matched against a call's title and snippets.
# Found in data/gong_calls.json (call that uses it in brackets):
EXPANSION_WORDS = [
    "expan",          # expansion / expand                        (GONG-9001, 9005, 9007)
    "upsell",         #                                           (GONG-9004 title)
    "tier 2",         # upgrade to a higher tier                  (GONG-9004, 9005)
    "extend",         # "extend it system-wide"                   (GONG-9007)
    "system-wide",    #                                           (GONG-9007)
    "whole",          # "the whole analytics org"                 (GONG-9005)
    "another",        # "another 400 seats"                       (GONG-9008)
    "any more",       # "add any more workloads"                  (GONG-9004)
    "next site",      #                                           (GONG-9006)
    "other two",      # "the other two distribution centers"      (GONG-9001)
    "new region",     #                                           (GONG-9006 title)
    # Not in this sample, added for a bigger feed:
    "more seats", "add seats", "roll out to", "upgrade",
]

PRIORITIES = ("P1", "P2")                 # Q1: ticket priorities that count
OPEN_STATUSES = {"open", "pending", "hold", "new"}   # Q1: unsolved Zendesk statuses (data has open/pending/solved)
WINDOW_DAYS = 60                          # Q2: look-ahead window from the brief
# Q1 + Q3: a link at or above this counts as confident. name_exact (0.8) and
# email_domain (0.95) pass; name_partial (0.6) and unresolved (0.0) do not.
CONFIDENT = 0.8


def rec(G, rid):
    """The raw source row stored on a node."""
    return G.nodes[rid]["record"]


def is_confident(G, rid):
    """True if the record's edge to its account has confidence >= CONFIDENT.

    FOR_ACCOUNT edges (opportunities) carry no confidence: they are Salesforce keys, so certain.
    """
    ev = link_evidence(G, rid)
    return ev is not None and ev.get("confidence", 1.0) >= CONFIDENT


# Q1 ------------------------------------------------------------------------

def expansion_quotes(call):
    """Return the texts in a call that contain an expansion word.

    Looks at the title and every snippet's text, case-insensitive.

    e.g. GONG-9008 {"title": "Kestrel - APAC seats",
                    "snippets": [{"text": "We want another 400 seats across Taipei and Penang ..."},
                                 {"text": "But the SSO issue from June is still open ..."}]}
      -> ["We want another 400 seats across Taipei and Penang ..."]
         GONG-9010 (renewal risk, no expansion words) -> []

    Args:
        call (dict): one raw Gong call record.

    Returns:
        list[str]: matching texts, quoted as evidence in answers.md; empty = no signal.
    """
    texts = [call.get("title", "")] + [s.get("text", "") for s in call.get("snippets", [])]
    return [t for t in texts if any(w in t.lower() for w in EXPANSION_WORDS)]


def is_open_high_priority(ticket):
    """True for a P1/P2 ticket that is not solved. e.g. ZD-33105 (P1, pending) -> True"""
    return (ticket.get("priority") in PRIORITIES
            and ticket.get("status", "").lower() in OPEN_STATUSES)


def q1(G):
    """Accounts with an expansion signal in a call AND an open P1/P2 ticket, ranked by urgency.

    Only confident links count (confidence >= CONFIDENT): a wrong link could put an
    account on this list that doesn't belong there. Weaker links show up in Q3 instead.

    Ranking (descending, in order): open P1 count, then open P2 count, then ARR.
    Ticket severity first because an unresolved outage blocks the expansion;
    ARR breaks ties because more revenue is at risk.

    e.g. ACC-1010 Kestrel: GONG-9008 "another 400 seats" + ZD-33104 (P1, open), ZD-33105 (P1, pending)
      -> {"account_id": "ACC-1010", "calls": {"GONG-9008": [...quotes]},
          "tickets": ["ZD-33104", "ZD-33105"], "p1": 2, "p2": 0, "arr": 2650000.0}

    Args:
        G (nx.DiGraph): a graph from build().

    Returns:
        list[dict]: one row per qualifying account, most urgent first.
    """
    rows = []
    for acc in nodes_of_type(G, "account"):
        calls = {c: q for c in records_for_account(G, acc, "call")
                 if is_confident(G, c) and (q := expansion_quotes(rec(G, c)))}
        tickets = [t for t in records_for_account(G, acc, "ticket")
                   if is_confident(G, t) and is_open_high_priority(rec(G, t))]
        if calls and tickets:
            p1 = sum(rec(G, t)["priority"] == "P1" for t in tickets)
            arr = float(rec(G, acc).get("arr_usd") or 0)
            rows.append({"account_id": acc, "calls": calls, "tickets": tickets,
                         "p1": p1, "p2": len(tickets) - p1, "arr": arr})
    return sorted(rows, key=lambda r: (r["p1"], r["p2"], r["arr"]), reverse=True)


# Q2 ------------------------------------------------------------------------

def contract_status(auto_renew, days_to_notice, days_to_renewal, renewal):
    """Plain-English action for a contract; what "missed" means depends on auto_renew.

    auto_renew True:  the notice date is the real deadline; after it we're committed to another term.
    auto_renew False: nothing locks in; the contract simply expires on the renewal date unless renewed.
    Anything else (None, "false", "yes", ...): unknown. Checked with `is True` / `is False`
    because a non-empty string like "false" is truthy and would read as "auto-renews".

    e.g. (True,  17, 47, 2026-10-31)  -> "give notice within 17 days or it auto-renews on 2026-10-31"
         (False, -43, 47, 2026-10-31) -> "notice date passed 43 days ago; no auto-renew,
                                          expires 2026-10-31 (in 47 days) unless renewed"
         (None,  17, 47, 2026-10-31)  -> "auto-renew unknown: notice due in 17 days, renewal
                                          2026-10-31 (in 47 days); check the contract"
    """
    if auto_renew is not True and auto_renew is not False:
        if days_to_notice < 0:
            notice_text = f"notice date passed {-days_to_notice} days ago"
        else:
            notice_text = f"notice due in {days_to_notice} days"
        if days_to_renewal < 0:
            renewal_text = f"passed {-days_to_renewal} days ago"
        else:
            renewal_text = f"in {days_to_renewal} days"
        return (f"auto-renew unknown: {notice_text}, renewal {renewal} ({renewal_text}); "
                f"check the contract")
    if days_to_renewal < 0:
        return (f"renewal date passed {-days_to_renewal} days ago"
                + (" (auto-renewed)" if auto_renew is True else "; EXPIRED unless renewed"))
    if auto_renew is True:
        if days_to_notice < 0:
            return f"MISSED notice by {-days_to_notice} days; auto-renews on {renewal}"
        return f"give notice within {days_to_notice} days or it auto-renews on {renewal}"
    if days_to_notice < 0:
        return (f"notice date passed {-days_to_notice} days ago; no auto-renew, "
                f"expires {renewal} (in {days_to_renewal} days) unless renewed")
    return (f"notice due in {days_to_notice} days; no auto-renew, "
            f"expires {renewal} (in {days_to_renewal} days) unless renewed")


def q2(G, today):
    """Contracts whose notice deadline is within WINDOW_DAYS of today, or already passed.

    notice deadline = renewal_date - notice_days. It is never later than the renewal
    date, so checking it alone covers both.

    e.g. CTR-7001 renewal 2027-01-14, notice_days 90 -> notice 2026-10-16,
         today 2026-09-14 -> 32 days to notice -> included

    Args:
        G (nx.DiGraph): a graph from build().
        today (date): the as-of date (G.graph["as_of"]), never date.today().

    Returns:
        list[dict]: one row per contract, earliest notice deadline first: contract_id,
            account_id (None if unresolved), confidence, renewal, notice,
            days_to_notice, days_to_renewal (negative = passed), auto_renew, status.
    """
    rows = []
    for c in nodes_of_type(G, "contract"):
        r = rec(G, c)
        if not r.get("renewal_date") or r.get("notice_days") is None:
            continue                                    # can't compute a deadline
        renewal = date.fromisoformat(r["renewal_date"])
        notice = renewal - timedelta(days=int(r["notice_days"]))
        if notice <= today + timedelta(days=WINDOW_DAYS):
            ev = link_evidence(G, c)
            days_to_notice = (notice - today).days
            days_to_renewal = (renewal - today).days
            rows.append({"contract_id": c, "account_id": account_of(G, c),
                         "confidence": ev["confidence"] if ev else None,
                         "renewal": renewal, "notice": notice,
                         "days_to_notice": days_to_notice, "days_to_renewal": days_to_renewal,
                         "auto_renew": r.get("auto_renew"),
                         "status": contract_status(r.get("auto_renew"), days_to_notice,
                                                   days_to_renewal, renewal)})
    return sorted(rows, key=lambda r: r["notice"])


# Q3 ------------------------------------------------------------------------

def what_would_resolve(source, record, method):
    """Say what evidence would settle THIS record, using what the record itself contains.

    e.g. ("gong", GONG-9009 with emarsh@summitridgepartners.com, "no_match")
           -> "a Salesforce account with website summitridgepartners.com, or confirmation
               that 'Summit Ridge Partners' is a new prospect"
         ("zendesk", ZD-33108 from ruth.pemberton1954@gmail.com, "name_partial")
           -> "a corporate email for the requester (only free-mail seen: gmail.com),
               or the Salesforce account id on the record"
         ("contract", CTR-7002, "name_partial")
           -> "the Salesforce account id on the contract, or a Salesforce account whose
               legal name matches 'Northwind Freight Europe B.V.'"

    Args:
        source (str): "gong", "zendesk" or "contract".
        record (dict): the raw record.
        method (str): the resolver's method, e.g. "no_match", "name_partial".

    Returns:
        str: the missing evidence, in one sentence.
    """
    if source == "contract":                            # contracts have no emails
        legal = record.get("counterparty_legal_name") or record.get("dba")
        return (f"the Salesforce account id on the contract, or a Salesforce account "
                f"whose legal name matches '{legal}'")

    emails, names = extract_signals(source, record)
    domains = {domain_from_email(e) for e in emails} - {None, INTERNAL_DOMAIN}
    free = sorted(d for d in domains if is_free_mail(d))
    corporate = sorted(d for d in domains if not is_free_mail(d))
    name = next((n for n in names if n), "this company")

    if method == "no_match":
        if corporate:
            return (f"a Salesforce account with website {', '.join(corporate)}, "
                    f"or confirmation that '{name}' is a new prospect")
        return f"a corporate email for '{name}', or confirmation it is a new prospect"
    if method == "domain_conflict":
        return (f"a human choosing between the accounts that {', '.join(corporate)} point to, "
                f"or the Salesforce account id on the record")
    seen = f" (only free-mail seen: {', '.join(free)})" if free else ""
    return f"a corporate email for the customer{seen}, or the Salesforce account id on the record"


def q3(G):
    """Calls, tickets and contracts with no account link, or a link below CONFIDENT.

    Reads each node's stored "resolution" (method, confidence, notes).

    e.g. GONG-9009 no_match          -> UNRESOLVED, fix: a Salesforce account with website ...
         ZD-33108  name_partial 0.6  -> linked to ACC-1007 but low confidence (gmail requester)

    Args:
        G (nx.DiGraph): a graph from build().

    Returns:
        list[dict]: one row per record: record_id, source, account_id, method,
            confidence, notes (why), fix (what evidence would resolve it).
    """
    rows = []
    for kind in ("call", "ticket", "contract"):
        for rid in nodes_of_type(G, kind):
            d = G.nodes[rid]
            res = d["resolution"]
            if res["account_id"] is None or res["confidence"] < CONFIDENT:
                rows.append({"record_id": rid, "source": d["source"], **res,
                             "fix": what_would_resolve(d["source"], d["record"], res["method"])})
    return rows


# answers.md ----------------------------------------------------------------

def cell(text):
    """Make text safe inside a markdown table cell."""
    return str(text).replace("|", "\\|").replace("\n", " ")


def write_answers(G, today, path):
    """Write the three answers to answers.md, citing account ids and record ids for every claim.

    Args:
        G (nx.DiGraph): a graph from build().
        today (date): the as-of date.
        path (str | Path): file to write, e.g. output/answers.md.

    Returns:
        Path: path of the written file.
    """
    out = ["# Answers", "",
           f"Generated by `make run`. As-of date: **{today}**. "
           "Evidence for every link is in `output/resolution.csv`.", ""]

    # Q1
    out += ["## 1. Expansion signal in calls + open P1/P2 ticket", "",
            f"Accounts with a Gong call containing an expansion phrase AND an unsolved "
            f"{'/'.join(PRIORITIES)} ticket. Only links with confidence >= {CONFIDENT} count.",
            "Ranked by: open P1 count, then open P2 count, then ARR (all descending).", ""]
    rows = q1(G)
    if not rows:
        out.append("_No account has both._")
    for i, r in enumerate(rows, 1):
        acc = rec(G, r["account_id"])
        out.append(f"{i}. **{r['account_id']} {acc['account_name']}**: {r['p1']} open P1, "
                   f"{r['p2']} open P2, ARR ${r['arr']:,.0f}")
        for c, quotes in r["calls"].items():
            out.append(f"   - {c} (expansion): " + " / ".join(f'"{q}"' for q in quotes))
        for t in r["tickets"]:
            tk = rec(G, t)
            out.append(f"   - {t} ({tk['priority']}, {tk['status']}, opened {tk.get('created')}): "
                       f"{tk.get('subject')}")

    # Q2
    out += ["", f"## 2. Contracts with a notice deadline within {WINDOW_DAYS} days, or already passed",
            "", "Notice deadline = renewal_date − notice_days. Earliest deadline first.", "",
            "| Contract | Owning account | Link confidence | Notice deadline | Renewal | "
            "Auto-renew | Action |",
            "|---|---|---|---|---|---|---|"]
    for r in q2(G, today):
        conf = r["confidence"] if r["confidence"] is not None else "-"
        out.append(f"| {r['contract_id']} | {r['account_id'] or 'UNRESOLVED'} | {conf} | "
                   f"{r['notice']} | {r['renewal']} | "
                   f"{r['auto_renew'] if r['auto_renew'] is True or r['auto_renew'] is False else 'unknown'} | "
                   f"{cell(r['status'])} |")

    # Q3
    out += ["", f"## 3. Records with no confident link (unresolved or confidence < {CONFIDENT})", "",
            "| Record | Current link | Why | What would resolve it |", "|---|---|---|---|"]
    for r in q3(G):
        link = f"{r['account_id']} ({r['confidence']})" if r["account_id"] else "UNRESOLVED"
        out.append(f"| {r['record_id']} | {link} | {r['method']}: {cell(r['notes'])} | "
                   f"{cell(r['fix'])} |")

    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(out) + "\n", encoding="utf-8")
    return path

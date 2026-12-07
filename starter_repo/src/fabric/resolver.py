"""
    Resolve Gong calls, Zendesk tickets and contracts to zero or one Salesforce account.
    Salesforce accounts are the source of truth; everything else is matched against them.
"""

import csv
from pathlib import Path

from .normalize import (domain_from_email, domain_from_website, is_free_mail,
                        normalize_company_name, jaccard_similarity)

# Write output/ next to data/ so the cwd doesn't matter
OUTPUT_DIR = Path(__file__).resolve().parents[2] / "output"

RESOLUTION_COLUMNS = ["source", "record_id", "account_id", "method", "confidence", "notes"]

# (source name, key in load_all() output, which field holds the record id)
SOURCES = [("gong", "calls", "call_id"),
           ("zendesk", "tickets", "ticket_id"),
           ("contract", "contracts", "doc_id")]

INTERNAL_DOMAIN = "sbigrowth.com"
MARGIN = 0.2

def build_account_lookup(accounts):
    """Build lookup tables from Salesforce accounts, used to find candidate matches.
    Resolver's "cheat sheet": each account's clean domain + clean name, computed ONCE.

    Args:
        accounts (list[dict]): rows from salesforce_accounts.csv.

    Returns: list of dict
         [
          {"account_id": "ACC-1003", "domain": "acme.com",            "name": "acme"},
          {"account_id": "ACC-1005", "domain": "vertex-analytica.fr", "name": "vertex analytica"},
          ...
        ]

        Values are lists so that two accounts sharing a key show up as ambiguous.
    """
    lookup_table = []
    for account in accounts:
        lookup_table.append(
            {
                "account_id": account["account_id"],
                "domain": domain_from_website(account["website"]),
                "name": normalize_company_name(account["account_name"]),
            }
        )
    return lookup_table


def extract_signals(source, record):
    """Pull the emails and names out of one record, whatever its source's layout.

    Calls:     participant emails, account_free_text.
    Tickets:   requester_email, org_name.
    Contracts: counterparty_legal_name, dba (no emails).

    Args:
        source (str): one of "calls", "tickets", "contracts".
        record (dict): one raw record from that source.

    Returns:
        Tuple (emails, names): two lists of strings (entries may be None)

    EXAMPLES
      gong     GONG-9004 {"account_free_text": "Vertex",
                          "participants": [{"email": "pia.lund@sbigrowth.com"},
                                           {"email": "c.rousseau@vertex-analytica.fr"}], ...}
               -> (["pia.lund@sbigrowth.com", "c.rousseau@vertex-analytica.fr"], ["Vertex"])

      zendesk  ZD-33108 {"org_name": "Pemberton & Sons",
                         "requester_email": "ruth.pemberton1954@gmail.com", ...}
               -> (["ruth.pemberton1954@gmail.com"], ["Pemberton & Sons"])

      contract CTR-7004 {"counterparty_legal_name": "HHS Enterprises LLC",
                         "dba": "Halcyon Health Systems", ...}
               -> ([], ["HHS Enterprises LLC", "Halcyon Health Systems"])   # contracts have no emails

      anything else, e.g. source="slack" -> ValueError (fail loudly, never guess)
    """
    if source == "gong":
        # every participant's email; .get() so a missing key gives None instead of crashing
        emails = [p.get("email") for p in record.get("participants", [])]
        names = [record.get("account_free_text")]                   # e.g. ["Vertex"]
    elif source == "zendesk":
        emails = [record.get("requester_email")]                    # e.g. ["ruth.pemberton1954@gmail.com"]
        names = [record.get("org_name")]                            # e.g. ["Pemberton & Sons"]
    elif source == "contract":
        emails = []                                                 # no email fields on contracts
        # BOTH the legal name and the dba: either one may be the name Salesforce uses
        names = [record.get("counterparty_legal_name"), record.get("dba")]
    else:
        raise ValueError(f"unknown source: {source}")
    return emails, names

def result(account_id, method, confidence, notes):
    """Package one resolver decision as a dict (the same shape every time).

    INPUT  account_id: "ACC-1005" or None, method: str, confidence: float, notes: str
    OUTPUT {"account_id": "ACC-1005", "method": "email_domain",
            "confidence": 0.95, "notes": "matched vertex-analytica.fr"}

    This dict is what becomes the evidence on the graph's BELONGS_TO edge,
    and one row of output/resolution.csv.
    """
    return {"account_id": account_id, "method": method,
            "confidence": confidence, "notes": notes}


def resolve(source, record, lookup):
    """Match one record to at most one Salesforce account.

    Tries corporate email domain first, then exact normalized name, then fuzzy name.
    Two or more candidates, or no usable signal, means UNRESOLVED.

    Args:
        source (str): one of "gong", "zendesk", "contracts".
        record (dict): one raw record from that source.
        lookup (dict): the tables returned by build_account_lookup().

    Returns:
        dict: {
            "account_id": "ACC-1005", "method": "email_domain", "confidence": 0.95, "notes": "..."
        }
 
    Two example records are traced through the lines below:
      (A) GONG-9004: "Vertex" + c.rousseau@vertex-analytica.fr  -> wins in STEP 1 (domain)
      (B) ZD-33108:  "Pemberton & Sons" + a gmail address       -> falls through to STEP 2/3 (name)
    """
    emails, names = extract_signals(source, record)
    # (A) emails = ["pia.lund@sbigrowth.com", "c.rousseau@vertex-analytica.fr"], names = ["Vertex"]
    # (B) emails = ["ruth.pemberton1954@gmail.com"],                            names = ["Pemberton & Sons"]

    # ---- STEP 1: email domain match (strongest evidence) ---------------
    # Collect EVERY account any customer domain points to, then link only if exactly one.
    # Two ways to get more than one (both -> unresolved, never "pick the first"):
    #   - two customer companies on one call   (bob@acme.com + wei@kestrel-semi.com)
    #   - two accounts share a website          (ACC-A and ACC-B both "acme.com")
    matches = {}                                    # account_id -> the domain that matched it
    for email in emails:
        domain = domain_from_email(email)
        # (A) 1st loop: domain = "sbigrowth.com"        2nd loop: domain = "vertex-analytica.fr"
        # (B) 1st loop: domain = "gmail.com"

        if domain and domain != INTERNAL_DOMAIN and not is_free_mail(domain):
            # (A) 1st loop: "sbigrowth.com" is internal -> SKIPPED (it's our own rep, Pia)
            # (A) 2nd loop: passes the check -> look it up
            # (B) "gmail.com" is free -> SKIPPED (proves nothing about the company)
            for idx in lookup:                       # walk the cheat sheet, one account at a time
                if domain == idx["domain"]:         # EXACT equality: .io never matches .fr
                    matches[idx["account_id"]] = domain
                    # (A) only ACC-1005 "vertex-analytica.fr" matches -> {"ACC-1005": "vertex-analytica.fr"}

    if len(matches) == 1:
        (account_id, domain), = matches.items()
        return result(account_id, "email_domain", 0.95, f"matched {domain}")
        # (A) RETURNS {"account_id": "ACC-1005", "method": "email_domain",
        #              "confidence": 0.95, "notes": "matched vertex-analytica.fr"}
        #     Note: the name "Vertex" was never needed (and would have been ambiguous).
    if len(matches) > 1:
        # Strong evidence pointing two ways. Don't fall back to names: a name could only
        # paper over a real conflict.
        found = ", ".join(f"{a} ({d})" for a, d in sorted(matches.items()))
        return result(None, "domain_conflict", 0.0,
                      f"email domains point to {len(matches)} accounts: {found}; "
                      f"needs the Salesforce account id or a human to pick one")

    # (B) reaches here: no usable domain, so fall back to names.

    # ---- STEP 2: score names against every account ---------------------
    clean_names = [normalize_company_name(n) for n in names]
    # (B) ["Pemberton & Sons"] -> ["pemberton and sons"]
    clean_names = [n for n in clean_names if n]      # drop None / empty (e.g. a contract with dba None)
    # (B) still ["pemberton and sons"]

    pairs = []                                        # will hold (score, account_id) for EVERY account
    for ac in lookup:
        best_for_this_account = 0.0
        for name in clean_names:                      # a contract may have 2 names: keep the better score
            s = jaccard_similarity(name, ac["name"])
            # (B) vs ACC-1007 "pemberton and sons manufacturing":
            #     words in both {pemberton, and, sons} = 3, in either = 4  -> s = 0.75
            # (B) vs ACC-1003 "acme": no shared words -> s = 0.0
            if s > best_for_this_account:
                best_for_this_account = s
        pairs.append((best_for_this_account, ac["account_id"]))
    # (B) pairs = [(0.0, "ACC-1001"), (0.0, "ACC-1002"), ..., (0.75, "ACC-1007"), ..., (0.0, "ACC-1012")]

    pairs.sort(reverse=True)                          # highest score first
    # (B) pairs = [(0.75, "ACC-1007"), (0.0, "ACC-1012"), (0.0, "ACC-1011"), ...]
    #     (ties sort by account_id, descending: harmless, ties at the top are rejected below)

    best_score, best_id = pairs[0]                    # (B) best_score = 0.75, best_id = "ACC-1007"
    second_score = pairs[1][0] if len(pairs) > 1 else 0.0   # (B) second_score = 0.0

    # ---- STEP 3: decision rules (ORDER MATTERS: reject first, then link) ---
    if best_score < 0.5:
        # nothing similar enough. e.g. GONG-9009 "summit ridge partners": best 0.0
        return result(None, "no_match", 0.0,
                      f"no account name similar to {clean_names}; "
                      f"needs a customer email domain or a Salesforce account")
    # (B) 0.75 >= 0.5 -> continue

    if best_score - second_score < MARGIN:
        # top two too close to call. e.g. "Vertex" + gmail: ACC-1005 0.50 vs ACC-1004 0.50, gap 0.0
        return result(None, "ambiguous_name", 0.0,
                      f"{best_id} ({best_score:.2f}) and {pairs[1][1]} ({second_score:.2f}) "
                      f"too close; needs a customer email domain to break the tie")
    # (B) gap = 0.75 - 0.0 = 0.75 >= 0.2 -> clear winner, continue

    if best_score == 1.0:
        # every word matches. e.g. CTR-7004 dba "halcyon health systems" == ACC-1006 name
        return result(best_id, "name_exact", 0.8, f"name matched exactly: {clean_names}")
    # (B) 0.75 is not 1.0 -> continue

    return result(best_id, "name_partial", 0.6,
                  f"name score {best_score:.2f} vs next best {second_score:.2f}")
    # (B) RETURNS {"account_id": "ACC-1007", "method": "name_partial", "confidence": 0.6,
    #              "notes": "name score 0.75 vs next best 0.00"}


def resolve_all(data, lookup):
    """Match every call, ticket and contract against the Salesforce accounts.

    Args:
        data (dict): output of extract.load_all(), keyed by
            "accounts", "opportunities", "calls", "tickets", "contracts".

    Returns:
        list[dict]: one match_record() result per call, ticket and contract.
    """
    rows = []
    for source, key, id_field in SOURCES:            # e.g. ("gong", "calls", "call_id")
        for rec in data[key]:                         # e.g. rec = the GONG-9001 dict
            r = resolve(source, rec, lookup)           # e.g. {"account_id": "ACC-1001", "method": ...}
            # {**r} copies r's keys into the new dict, next to source and record_id:
            # {"source": "gong", "record_id": "GONG-9001", "account_id": "ACC-1001", "method": ...}
            rows.append({"source": source, "record_id": rec[id_field], **r})
    return rows


def write_resolution_csv(results, output_file=OUTPUT_DIR / "resolution.csv"):
    """Write match results to output/resolution.csv.

    Args:
        results (list[dict]): output of resolve_all().
        output_dir (str | Path | None): folder to write into; defaults to OUTPUT_DIR.

    Returns:
        Path: path of the written CSV file.
    """
    with open(output_file, "w", newline="") as f:            # newline="" avoids blank lines on Windows
        writer = csv.DictWriter(f, fieldnames=RESOLUTION_COLUMNS)
        writer.writeheader()                          # first line: the column names
        for row in results:
            # override account_id: None -> "" (empty cell); "ACC-1001" stays "ACC-1001"
            writer.writerow({**row, "account_id": row["account_id"] or ""})
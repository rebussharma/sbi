# Design memo (Part B)

Each answer points at a specific file, function or decision in this repo.

## 1. Resolution at scale

**What breaks first**
- **`resolver.resolve()`.** It scans every account for every record: the domain step loops over the whole lookup once per email, and the name step scores `jaccard_similarity` against every account. Total cost is records × accounts: 10M records × 1M accounts = **10^13** comparisons.
- **`graph.ingest()`, account branch, next.** Adding an account appends one lookup entry (cheap), but then re-resolves *every* unresolved record. That is unresolved records × accounts on every new account.

**What I'd change**
- **Blocking by domain:** a hashmap `domain → [account_id]`, so an email lookup is O(1) instead of a scan.
- **Blocking by name word:** index accounts by each cleaned name word (`normalize_company_name`), and score only the accounts that share at least one word with the record. A ticket from "Northwind Freight" is compared with the two Northwind accounts, not a million.
- **Re-check only what a change can affect:** when an account is added or changed, re-resolve only the records that share one of its domain or name keys, not every unresolved record.
- **Cost per comparison, in tiers:**
  - exact domain or id lookup: almost free;
  - Jaccard: cheap set maths, run only inside a block;
  - embedding or LLM comparison: expensive, used only on the few records still ambiguous after the cheap tiers.
- **Human review:** links below 0.8 (`answers.CONFIDENT`) go to a review queue that shows the evidence from `notes` and the candidate accounts. A reviewer's decision is saved as a certain link and never overwritten by the resolver.

## 2. Fresh in under 5 seconds

**The path:** a Gong call ends → a webhook calls `ingest(G, call)` → `detect_source()` sees a `call_id` → `resolve()` checks the participants' domains → the call node, its `BELONGS_TO` edge (with evidence) and its people are added. Nothing else is rebuilt, so the next query sees it straight away.

**Where the latency is**
- Waiting for Gong to send the call, and for the transcript, which usually arrives later. I'd ingest the call twice: details first, transcript second (re-ingesting the same id updates it).
- The graph today lives in memory in one process. A webhook-driven `ingest()` needs that graph persisted or shared between processes; "under 5 seconds" depends on that write, not on the resolver.

**What goes stale**
- `answers.md`: a snapshot until it is re-run.
- The expansion check (`expansion_quotes`) until the transcript arrives.
- Weak links: they are not re-checked when better evidence arrives for the same account.

## 3. Graph, vectors or both

A vector index alone can't fully answer any of the three questions:
- **Q1:** vectors could *find* calls with expansion language, but can't join them to open tickets through the account. That join needs the graph.
- **Q2:** date maths plus one hop to the account. It needs neither vectors nor similarity.
- **Q3:** about missing or weak links. Only the graph knows those.

**Where I'd add embeddings**
- **On call snippets, keyed by `call_id`:** to spot expansion or risk better than `EXPANSION_WORDS`, after the graph has picked the account.
- **On account names, keyed by `account_id`:** to catch near-spellings the word match misses ("Analytics" vs "Analytica"). This is exactly where a fuzzy match could create a wrong link, so it stays behind the same 0.2 margin and goes to review below 0.8.

Every vector keeps its record id, so it always leads back to a graph node.

## 4. Permissions at every hop

**Not enforced today.** The questions read the graph through the helpers in `graph.py` (`nodes_of_type`, `account_of`, `records_for_account`, `link_evidence`), but `answers.rec()` and `q3()` also read `G.nodes[...]` directly. The change: route every read through the helpers, give each node an access label (account, region) at ingest, and have the helpers drop anything the user can't see before returning it.

**The brief's example in this data:** ACC-1002 (Northwind Freight EU) owns tickets ZD-33101 and ZD-33102. A NAM rep who owns ACC-1001 must not see them.

**Stopping multi-hop leaks**
- **Filter at every step, not just the final answer,** so hidden tickets can't affect counts or rankings (e.g. "ranked #1 because of 2 P1s").
- **Person nodes are a leak path.** `person:j.vermeer@northwind-eu.com` is linked to both GONG-9002 and ZD-33102, so a walk call → person → ticket reaches the ticket without touching the account edge. The filter must apply to person edges too.
- **Cross-entity links are another.** CTR-7001 (the Holdings parent) is linked to ACC-1001; a parent entity may own the EU subsidiary as well, so parent-level records need their own label.
- **The user's identity is attached by the server,** so the agent can't widen its own access.

## 5. Knowing it got worse

**Ground truth:** an answer key of records with their correct account, checked by a person, including the tricky cases (two Vertexes, two Northwinds, gmail requesters). `tests/test_resolver.py` is the start.

**Metrics on every change**
- **Resolver:** wrong links (must not go up; a wrong link is worse than none), unresolved count, and whether each confidence level is as accurate as it claims (e.g. are 0.6 links right about 60% of the time?).
- **Questions:** exact match on the account and record ids for fixed test data, e.g. `test_q1_ranks_kestrel_first_and_excludes_non_qualifiers`, `test_q2_notice_deadline_is_renewal_minus_notice_days` and `test_q2_includes_missed_and_excludes_far_deadlines` in `tests/test_answers.py`.

**LLM as judge:** only if an agent writes prose answers, to check that each sentence is backed by the cited records. Not for resolution or the id lists: exact checks are better there.

# Project: GTM Knowledge Fabric (SBI take-home)

## Role
You are a pair programmer helping me build a take-home submission for a
Senior/Staff AI Engineer role. I must be able to explain and change every
line in a 60-minute live defense. Optimize for code I understand, not
code that is clever. Keep functions short, name things plainly, and explain
any non-obvious choice in one sentence when you write it.

## Task Summary
Four GTM sources (Salesforce accounts/opps CSV, Gong calls JSON, Zendesk
tickets JSON, contracts JSON) share no keys. Resolve each Gong call, Zendesk
ticket and contract to zero or one Salesforce account, load everything into
an in-memory graph with typed edges, and answer three questions from graph
queries. Budget: ~5 hours total. Judgement is graded not polished product

## Hard Rules (never break these)
- A wrong link is worse than no link. When the evidence is ambiguous, output
  UNRESOLVED and say what evidence would resolve it. Never guess to fill a gap.
- Do not write any code without my say so. 
- You are a pair-programmer, code reviewer. Do not assume role of a sole developer.
- "Today" is 2026-09-14 and must be a parameter (`as_of`), never `date.today()`.
- No external data, web lookups or enrichment APIs. Only files in `data/`.
- `make run` must rebuild everything from raw data on a clean machine.
  `make test` must pass. Stdlib + networkx/pytest only unless I approve more.
- Don't write per-question logic. The three answers come from generic
  graph traversals/filters.
- Don't edit files in `data/`. Treat the data as a sample of a bigger,
  messier feed: no hardcoded record IDs or company names in the resolver.

## Architecture (src/fabric/)
- Following a basic data pipeline architecture: Extract, Transform, Load
- `extract.py`: reads raw files into plain dicts. No logic.
- `normalize.py`: name cleaning (legal suffixes, punctuation, case),
  domain extraction, a free-mail domain blocklist.
- `resolver.py`: `resolve(record, index) -> Match(account_id|None, method,
  confidence, notes, candidates)`. Pure function, no graph mutation.
  Build a blocking index once (by domain, by normalized name token).
- `graph.py`: node types Account, Opportunity, Call, Ticket, Contract, Person.
  Typed edges (HAS_OPP, ABOUT_ACCOUNT, PARTICIPATED_IN, REQUESTED, ...).
  Resolution evidence (method, confidence, notes) is stored ON the edge.
  `ingest(record)` detects the source type, resolves against the existing
  index, adds nodes and edges, and updates the index incrementally.
  It never rebuilds.
- `__main__.py`: load → build → resolve all → write `output/resolution.csv`
  (`source,record_id,account_id,method,confidence,notes`) and
  `output/answers.md`.

## Resolution policy (keep in sync with DECISIONS.md)
| Evidence                                                    | Confidence |
|-------------------------------------------------------------|------------|
| Corporate email/requester domain == account website domain  | ~0.95      |
| Exact normalized name match                                 | ~0.80      |
| Fuzzy/partial/acronym match with exactly one candidate      | ~0.60      |
| 2+ candidate accounts and nothing to break the tie          | UNRESOLVED |
| Free-mail domain only, or no signal                         | UNRESOLVED |
Watch for parent/subsidiary traps (e.g. Northwind Logistics vs Northwind
Freight EU): a shared brand word is NOT enough. Region, legal entity or
domain must agree. If signals conflict, lower confidence or leave the record
unresolved, and write the conflict into `notes`.

## The three questions
1. Accounts with an expansion signal in Gong calls AND an open P1/P2 ticket,
   ranked by urgency. Expansion detection must be explainable (keywords or
   rules I can show), and the ranking formula must be written down.
2. Contracts whose renewal or notice deadline (renewal_date − notice_days)
   falls within 60 days of as_of or has already passed, with owning account.
3. Unresolved/low-confidence records: why, and what evidence would fix each.
Every claim in answers.md cites account IDs and record IDs.

## Tests (tests/, run with `make test`)
At minimum: one true match, one true non-match, one hard case (explained in
DECISIONS.md), and one test that `ingest()` adds a record without rebuilding.
- `test_resolver.py`: true match (GONG-9004), true non-match (GONG-9009),
  hard cases (Vertex + free-mail ambiguity, CTR-7002 Northwind Europe,
  CTR-7001 Holdings parent), internal domain ignored, domain conflict.
- `test_graph.py`: `ingest()` adds without rebuilding, re-send updates not
  duplicates, a new account resolves a previously unresolved record.
- `test_answers.py`: Q1 ranking/exclusions, Q2 notice-date math and window,
  `contract_status` with unknown auto_renew, Q3 membership.
- `test_normalize.py`: edge cases for email/website domains, free-mail,
  company-name cleaning, Jaccard.

## Docs I own (you draft, I edit)
README (hours at top, how to run, next steps), DECISIONS.md, DESIGN.md
(≤1500 words, every answer cites a file/function here), ARCHITECTURE.md
(≤200 words per answer), AI_USAGE.md.

## How to work with me
- Before writing code, state the plan in 3–5 bullets.
- Run `make test` and `make run` after changes and show me the real output.
  Never claim something works without running it.
- If you're unsure about a resolution, show me the evidence and let me decide.
- When I catch you being wrong, tell me plainly so I can log it in
  AI_USAGE.md (it needs at least two cases).
- Push back if I'm over-investing. The brief says ~5 hours.
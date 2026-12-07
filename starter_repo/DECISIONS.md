# Decisions

## Assumptions
- **As-of date:** 2026-09-14 is passed in as a parameter (`today` / `as_of`). Nothing calls `date.today()`.
- **Source of truth:** Salesforce is authoritative for accounts and opportunities.
- **Internal domain:** `sbigrowth.com` is our own company. Our reps' emails are never used as evidence.
- **Personal email:** `gmail.com`, `yahoo.com`, `hotmail.com`, `outlook.com`, `aol.com` and `icloud.com` are free-mail domains and say nothing about the company.
- **Open ticket:** a ticket whose status is `new`, `open`, `pending` or `hold`.
- **Notice deadline:** `renewal_date − notice_days`.

## Resolution approach and thresholds

| Evidence | Result | Confidence |
|---|---|---|
| Corporate email domain matches exactly one account's website | Linked (`email_domain`) | 0.95 |
| Email domains point to two or more accounts | Unresolved (`domain_conflict`) | — |
| All words of the cleaned name match an account (Jaccard = 1.0) | Linked (`name_exact`) | 0.8 |
| Best Jaccard ≥ 0.5 **and** beats the runner-up by ≥ 0.2 | Linked (`name_partial`) | 0.6 |
| Best Jaccard ≥ 0.5 but within 0.2 of the runner-up | Unresolved (`ambiguous_name`) | — |
| Best Jaccard < 0.5 | Unresolved (`no_match`) | — |

- **Domain beats name.** Two companies can share a name, but a website domain belongs to one company.
- **The 0.2 margin stops the resolver from guessing** when two accounts score almost the same (e.g. Vertex Analytics vs Vertex Analytica).
- **Parent-entity words are kept.** "Holdings" is not treated as a legal suffix. Dropping it would make a parent company and its subsidiary look like the same entity.

## Hard cases

### CTR-7002: Northwind Freight Europe B.V.
Contracts have no emails, so the match comes down to names. "Northwind" appears in two accounts, and "Europe" ≠ "EU" after cleaning.

- **Scores:** ACC-1002 0.50, ACC-1001 0.25. The gap is 0.25, above the 0.2 margin, so it links to ACC-1002 at 0.6.
- **Supporting evidence outside the resolver:** Netherlands governing law and a B.V. entity both fit the EMEA account.
- **Decision:** left at 0.6 and listed in question 3, instead of adding a "Europe = EU" synonym. A synonym rule written for one record is overfitting.
- **Real fix:** the Salesforce account id on the contract.
- **Test:** `test_contract_northwind_europe_links_to_eu_account_at_low_confidence`.

### CTR-7001: Northwind Logistics Holdings LLC
The legal counterparty is the **parent** entity, "Northwind Logistics Holdings LLC", but the contract's dba is "Northwind Logistics". This is the parent/subsidiary trap.

- **Scores:** the legal name scores 0.67 against ACC-1001 (the extra word "holdings" keeps it from matching exactly). The dba scores 1.0 against ACC-1001. The resolver keeps the better of the two names, so it links to ACC-1001 as `name_exact` at 0.8. ACC-1002 scores at most 0.25.
- **Supporting evidence:** Delaware governing law fits ACC-1001 (NAM region), and the file path (`NorthwindHoldings_MSA_2024.pdf`) shows it is an MSA held by the parent.
- **Risk:** the contract is signed by the Holdings parent, which could also own the EU subsidiary (ACC-1002). The link says "this MSA covers ACC-1001", which may be too narrow.
- **Decision:** kept the link at 0.8, because the dba is the exact trading name of one account and no other account comes close. Known gap: the resolver does not lower confidence when the legal name and the dba disagree, so this record does not appear in question 3. It does appear in question 2 (notice due in 32 days), attributed to ACC-1001.
- **Real fix:** a parent-account hierarchy in Salesforce, or the account id on the contract.
- **Test:** `test_contract_parent_holdings_entity_current_decision` locks in this decision.

## Trade-offs I made for time

### Expansion is detected with a keyword list, not a model
A call counts as expansion if its title or a snippet contains a word like "expand", "upsell" or "another". That is easy to explain and check, but it can:
- **miss** expansion said in other words ("we'd like to bring in the Denver team");
- **count the wrong thing** ("evaluating another vendor" is churn, not expansion).

**Fix:** a classifier trained or evaluated on labelled calls, keeping the matching quote as evidence.

### Re-checks only cover unresolved records
When an account is added or changed, only records with no account are re-checked. Records already linked are left alone, so:
- if a second "Acme" arrives, an earlier "Acme" link is not flagged as ambiguous;
- if an account's website changes, its old links keep evidence that no longer matches (e.g. "matched acme.com" after it moved to acme.io).

**Fix:** when an account changes, also re-check the records already linked to it.

### AI assistance
- AI drafted the test cases; I reviewed each one.
- AI cleaned up the format and grammar of the `.md` files.

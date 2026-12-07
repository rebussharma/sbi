# Decisions

## Assumptions
- Today = 2026-09-14 is passed as today everywhere. Nothing calls date.today()
- Salesforce is the source of truth for account and opportunitues
- sbigrowth.com is us
- gmail.com, yahoo.com, aol.com is personal email
- open ticket = any status of new, pending, open, hold
- Notice deadline = renewal date - notice days

## Resolution approach and thresholds
- domain mathc = .95
- exact name match = .8
- best Jaccard >= .5
    - must beat runner up by .2     0.6
    - else unresolved
- jaccard < .5   unresolved  

- Domain beats name as names may collide but domains don't
- .2 margin is important as it stops the tansformer from guessiing  when two accounts are almost same score
- Parent entity legal suffixes are kept. Example holdings
    - Dropping them would make it seem like parent company and a sub is the same

## Hard cases
<!-- At least one case you found hard, how you handled it, and the test that covers it. -->

## Trade-offs I made for time

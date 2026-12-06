# Knowledge Fabric Take-Home — Candidate Brief

Senior/Staff AI Engineer, GTM Knowledge Fabric · SBI Growth Advisory

## Overview

You have 5 calendar days to submit, and we expect about 5 hours of focused work. Spend more and you are over-investing; we grade judgment, not polish.

The take-home has three parts:

1. **Part A — Build (about 3 hours).** Resolve entities across four GTM data sources that share no keys, load them into a graph, and answer three business questions with evidence.
2. **Part B — Design memo (about 1 hour).** Explain how the system you built would hold up in production. Every answer must reference your own code.
3. **Part C — Architecture questions (about 45 minutes).** Four short written answers on knowledge fabric design, guardrails, ontology and agent orchestration.

After you submit, we schedule a 60-minute live defense. You walk us through your submission, and we hand you new records to run through your pipeline on screenshare. Build something you can explain line by line.

## Rules

AI coding tools are allowed and encouraged — use them the way you would on the job. What we grade is whether you understand, verify and own the result.

- **Log your AI use.** Include `AI_USAGE.md`: which tools, what you delegated, and at least two places where you caught the tool being wrong and what you did.
- **Report your time honestly.** Put total hours at the top of `README.md`. Going over is not penalized; hiding it is.
- **Any stack.** Python is the reference, but use what you are fastest in. No hosted infrastructure required — an in-memory graph (networkx, a dict of dicts, SQLite) is fine.
- **No external data.** Do not enrich from the web or third-party APIs. Everything you need is in the kit.
- **Work alone.** Do not share the kit or your solution.
- **Assumptions are fine.** Where the brief is silent, decide, write it down in `DECISIONS.md`, and move on. Do not email us to ask.

## Scenario and dataset

SBI is building a GTM Knowledge Fabric: one graph that lets people and agents ask cross-system questions about accounts. You are building the first slice of it from a seed dataset in `gtm_fabric_exercise_kit.zip`.

| Source | Format | What it holds |
| --- | --- | --- |
| Salesforce | CSV | Accounts and opportunities — the system of record for account IDs |
| Gong | Calls | Call titles, participants, transcript excerpts |
| Zendesk | Tickets | Support tickets with requester, priority and status |
| Contracts | JSON | Legal agreements with entity names, terms and notice dates |

The four sources share no keys. Names, domains, people and spellings differ between systems, as they do in real life. The kit README has file names and schemas.

The data is small on purpose. It is not clean. Treat it as a sample of a much larger, messier system, and build as if the next batch will be bigger and worse.

Treat **2026-09-14** as today for any date logic, and make it a parameter.

## Part A — Build

Resolve every Gong call, Zendesk ticket and contract to a Salesforce account — or say it cannot be resolved — then answer three questions from the graph.

### A1. Entity resolution

- Link each non-Salesforce record to zero or one Salesforce account.
- Every link carries a **method** (what evidence matched) and a **confidence** you can defend.
- "No confident match" is a valid, expected output. A wrong link is worse than no link.
- Write the full mapping to `output/resolution.csv`: `source, record_id, account_id, method, confidence, notes`.

### A2. Graph

- Load accounts, opportunities, calls, tickets, contracts and people as nodes with typed edges.
- Resolution evidence lives on the edge, not only in a log, so any answer can be traced back to why two records were joined.
- Expose `ingest(record)` that adds one new record of any source type and resolves it **without rebuilding the graph**. We will use this live in the defense.

### A3. Answer three questions

Answer each from a graph query, not hand-written logic per question. For each answer, list the account IDs and the record IDs that support it.

1. **Which accounts show an expansion signal in calls and also have an open P1 or P2 ticket?** Rank them by how urgently someone should act.
2. **Which contracts need renewal or notice action within 60 days of today, or have already missed it?** Name the owning account for each.
3. **Which records could not be confidently linked to an account, and why?** For each, say what evidence would resolve it.

Write answers to `output/answers.md`.

### A4. Tests

Include tests for the resolver — at minimum one true match, one true non-match, and one case you found hard. Explain the hard one in `DECISIONS.md`.

## Part B — Design memo

Write `DESIGN.md`, at most 1,500 words, answering the five prompts below. Each answer must point at a specific file, function or decision in your Part A code — generic architecture essays score low.

1. **Resolution at scale.** Your resolver works on a few dozen records. What breaks first at 10 million records across 50 sources, and what do you change? Cover blocking, cost per comparison, and how a human reviews low-confidence links.
2. **Fresh in under 5 seconds.** A Gong call ends. Walk through what happens, in your system, until it is answerable in a query — without a full reindex. Where is the latency, and what goes stale?
3. **Graph, vectors or both.** Which of the three Part A questions could a vector index alone answer? Which need the graph? Where would you add embeddings, and what would they be keyed on?
4. **Permissions at every hop.** A rep may see their own accounts but not an EU subsidiary's support tickets. In your traversal, where is that enforced, and how do you stop an agent leaking it through a multi-hop answer?
5. **Knowing it got worse.** Describe the eval you would run on every change to the resolver and to the question answering. What is the ground truth, what is the metric, and where — if anywhere — would you use an LLM as judge?

## Part C — Architecture questions

Write `ARCHITECTURE.md` answering the four questions below, at most 200 words each (about 45 minutes). These are conceptual: answer as you would to a staff engineer on our team, and use your Part A build as an example where it helps.

1. **Knowledge fabric vs data fabric vs vector RAG.** What is the difference, and for each, describe a GTM question where it is the wrong choice.
2. **Guardrails in the engineering layer.** Name three guardrails you would enforce in code — not in the prompt — for an agent that answers GTM questions over this fabric. What does each prevent?
3. **Ontology without context bloat.** How do you design an ontology rich enough for questions like "why did this deal stall?" without flooding the LLM's context window? What stays in the graph and what reaches the model?
4. **Swarm vs one agent.** When would you split GTM question answering across specialised agents rather than one agent with many tools? What must a hand-off between agents carry?

## Submission

Send a private Git repo link (preferred) or a zip. Keep your commit history — we read it. A starter layout is included in `starter_repo/`; use it or replace it.

```
README.md         hours spent, how to run, what you would do next
DECISIONS.md      assumptions, trade-offs, the hard resolution cases
DESIGN.md         Part B memo, max 1,500 words
ARCHITECTURE.md   Part C answers, max 200 words each
AI_USAGE.md       tools used, what you delegated, where they were wrong
output/
  resolution.csv  full mapping incl. unresolved records
  answers.md      answers to the three questions with supporting IDs
src/              your code, including ingest(record)
tests/            resolver tests
```

One command must rebuild everything from the raw kit, for example `make run` or `python -m fabric`. If it does not run on a clean machine with the instructions in your README, we stop there.

## The live defense

A 60-minute video call with two engineers, within a week of your submission. Have your repo open and runnable; you will share your screen.

| Block | Time | What happens |
| --- | --- | --- |
| Walkthrough | 10 min | You tour the code and the one decision you are least sure about |
| Live ingest | 20 min | We give you a few new records; you run them through `ingest(record)` and explain the result. Changing code is fine; AI tools are fine |
| Design probes | 20 min | We push on your `DESIGN.md` and `ARCHITECTURE.md` answers with follow-up scenarios |
| Your questions | 10 min | About the team, the platform, the role |

No surprises in scope: the new records use the same schemas as the kit.

## How we evaluate

We score five things, each on a 1–4 scale, from your submission and the defense together.

| Dimension | What a strong submission shows |
| --- | --- |
| Correctness | The three answers are right, and every claim traces to record IDs |
| Resolution judgment | Links you are unsure of are marked as such; you would rather say "unresolved" than guess |
| Engineering quality | Runs in one command, incremental ingest works, tests cover the hard cases |
| Architecture reasoning | `DESIGN.md` is specific to your build, `ARCHITECTURE.md` is precise about trade-offs, and both hold up under follow-up questions |
| Ownership | You can explain and change any line live, including the ones an AI tool wrote |

We do not grade UI, styling, infrastructure choice, or how many lines you wrote.

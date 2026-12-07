# GTM Knowledge Fabric — Take-Home Submission

**Total hours spent:** 5.45

## How to run

Requires Python 3.10+.

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
make run      # rebuilds the graph from data/ and writes output/resolution.csv and output/answers.md
make test     # resolver, graph/ingest, answers and normalize tests
```

`make run` runs `PYTHONPATH=src python3 -m fabric`. Options:

- `--today YYYY-MM-DD`: the as-of date (default 2026-09-14)
- `--data DIR`: folder with the raw files (default `data/`)
- `--out DIR`: folder for the outputs (default `output/`)

The kit's data files are already in `data/`.

### Live ingest

```python
import fabric
G = fabric.build()                                   # builds the graph in memory
fabric.ingest(G, {"ticket_id": "ZD-99001", "org_name": "Northwind Freight",
                  "requester_email": "x@northwind-eu.com", "priority": "P1",
                  "status": "open", "created": "2026-09-13"})
# -> {'account_id': 'ACC-1002', 'method': 'email_domain', 'confidence': 0.95, ...}

from fabric.graph import link_evidence
link_evidence(G, "ZD-99001")                         # why it was linked

from fabric.answers import write_answers
write_answers(G, fabric.TODAY, "output/answers.md")  # refresh answers.md
```

The source type is detected from the id field, so `ingest(G, record)` accepts any of the five
record shapes. Re-sending an existing id updates the record instead of duplicating it. Adding a
new account re-checks every unresolved record.

## Layout

| File | What it does |
|---|---|
| `src/fabric/extract.py` | Reads the five raw files into dicts. |
| `src/fabric/normalize.py` | Domain extraction, free-mail list, company-name cleaning, Jaccard. |
| `src/fabric/resolver.py` | `resolve(source, record, lookup)`: email domain → name rules → link or unresolved. |
| `src/fabric/graph.py` | networkx graph; `ingest()` adds one record and its evidence edge; query helpers. |
| `src/fabric/answers.py` | The three questions as graph traversals, and `write_answers()` for `answers.md`. |
| `src/fabric/__init__.py` | `build()` and `ingest()` entry points. |
| `src/fabric/__main__.py` | `make run`: build the graph, write `resolution.csv` and `answers.md`. |

## What I would do next

- **Expansion detection beyond keywords:** an LLM classifier, evaluated against labelled calls,
  that keeps the matching quote as evidence.
- **Re-check weak links when accounts change,** not only unresolved ones (`graph.ingest`,
  account branch).
- **An answer key for the resolver:** a list of records with their correct account, checked by a
  person, plus an automatic check on every code change that fails if wrong links increase. Today
  the only "correct answers" are the few cases in my tests.

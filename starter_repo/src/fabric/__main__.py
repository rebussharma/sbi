"""`make run` entry point: load -> build graph (resolves everything) -> write outputs.

    PYTHONPATH=src python3 -m fabric [--today YYYY-MM-DD] [--data DIR] [--out DIR]
"""
import argparse
from collections import Counter
from datetime import date
from pathlib import Path

from . import TODAY, build
from .answers import write_answers
from .resolver import write_resolution_csv, OUTPUT_DIR


def resolution_rows(G):
    """Collect the resolver's answer from every call, ticket and contract node.

    Read from the graph (not a second resolve pass) so the CSV shows exactly
    what the graph linked.

    e.g. node "ZD-33104" {source: "zendesk", resolution: {"account_id": "ACC-1010", ...}}
      -> {"source": "zendesk", "record_id": "ZD-33104", "account_id": "ACC-1010", ...}

    Args:
        G (nx.DiGraph): a graph from build().

    Returns:
        list[dict]: one row per resolved-or-not record, in the shape write_resolution_csv() takes.
    """
    rows = []
    for node_id, d in G.nodes(data=True):
        if "resolution" in d:                       # only calls, tickets, contracts have one
            rows.append({"source": d["source"], "record_id": node_id, **d["resolution"]})
    return rows


def main():
    ap = argparse.ArgumentParser(description="Rebuild the GTM graph and write output/.")
    ap.add_argument("--today", type=date.fromisoformat, default=TODAY)
    ap.add_argument("--data", default=None)
    ap.add_argument("--out", default=OUTPUT_DIR)
    args = ap.parse_args()

    G = build(args.data, args.today)

    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)   # clean machine: output/ may not exist
    rows = resolution_rows(G)
    write_resolution_csv(rows, out / "resolution.csv")
    answers_path = write_answers(G, args.today, out / "answers.md")

    # short summary so `make run` shows something useful
    print(f"graph: {G.number_of_nodes()} nodes, {G.number_of_edges()} edges (as of {args.today})")
    print(f"wrote {len(rows)} rows to {out / 'resolution.csv'}")
    print(f"wrote {answers_path}")
    for method, n in Counter(r["method"] for r in rows).most_common():
        print(f"  {method:16} {n}")


if __name__ == "__main__":
    main()
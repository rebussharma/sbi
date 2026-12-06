"""GTM Knowledge Fabric — take-home starter. Replace freely."""
from datetime import date

TODAY = date(2026, 9, 14)  # dataset snapshot date; keep this a parameter


def build(data_dir: str = "data", today: date = TODAY):
    """Load all four sources, resolve entities, return the graph."""
    raise NotImplementedError


def ingest(graph, record: dict, source: str):
    """Add ONE new record of any source type and resolve it without rebuilding the graph.

    Used live in the defense. Re-sending an existing record ID should update it, not duplicate it.
    """
    raise NotImplementedError

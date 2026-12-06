'''
    Read the data files into a dict
'''

import csv, json
from pathlib import Path

# Resolve data/ from this file's location so the cwd doesn't matter
DATA_DIR = Path(__file__).resolve().parents[2] / "data"

def load_csv(path):
    """Read a CSV file into a list of dicts, one per row."""
    with open(path, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))

def load_json(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)

def load_all(data_dir=None):
    d = Path(data_dir) if data_dir else DATA_DIR
    return {
        "accounts": load_csv(d / "salesforce_accounts.csv"),
        "opportunities": load_csv(d / "salesforce_opportunities.csv"),
        "calls": load_json(d / "gong_calls.json"),
        "tickets": load_json(d / "zendesk_tickets.json"),
        "contracts": load_json(d / "contracts.json")
    }

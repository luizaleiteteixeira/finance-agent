"""Shared paths, config loading, CSV helpers and the spend ledger."""

import csv
import json
import os
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CONFIG = ROOT / "config"
DATA = ROOT / "data" / "synthetic"
RUNS = ROOT / "runs"
LEDGER = RUNS / "ledger.jsonl"
# The online version runs on a read-only filesystem; it points this at /tmp.
if os.environ.get("FINANCE_LEDGER"):
    LEDGER = Path(os.environ["FINANCE_LEDGER"])

# USD per million tokens, Standard tier (OpenAI pricing page, checked 2026-10-06).
RATES = {"gpt-6-luna": {"input_uncached": 0.10, "input_cached": 0.01, "output": 0.50},
         "text-embedding-3-small": {"input_uncached": 0.02}}


def load_json(path):
    return json.loads(Path(path).read_text())


def categories():
    return load_json(CONFIG / "categories.json")["categories"]


def category_ids():
    return [c["id"] for c in categories()]


def canonical(cat):
    """Map a retired category id to the one it was merged into (e.g. coffee -> dining)."""
    return load_json(CONFIG / "categories.json").get("merged", {}).get(cat, cat)


def read_csv(path):
    with open(path, newline="") as f:
        return list(csv.DictReader(f))


def write_csv(path, rows, fields=None):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields or list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)


def now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def cost_usd(model, items):
    rate = RATES[model]
    return sum(n * rate[k] / 1_000_000 for k, n in items.items() if n)


def append_ledger(entry):
    LEDGER.parent.mkdir(parents=True, exist_ok=True)
    with LEDGER.open("a") as f:
        f.write(json.dumps(entry) + "\n")

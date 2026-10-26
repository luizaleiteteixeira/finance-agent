"""Baseline: keyword rules on the bank descriptor, the way many finance apps start.

Written to be a fair baseline, not a straw man: it knows the common merchants and bank codes.
It cannot read context (memos, Uber trip vs Uber Eats nuance beyond the literal word, P2P purpose).

    python -m agent.rules                 # writes runs/rules/predictions.csv
    python -m agent.rules --data data/synthetic_test --run-id rules-test
"""

import argparse
import re
from pathlib import Path

from .common import DATA, ROOT, RUNS, read_csv, write_csv

# Order matters: the first matching pattern wins.
RULES = [
    (r"\bEATS\b|DOORDASH|\bDD \*|IFOOD|TST\*|CHIPOTLE|TACOS", "dining"),
    (r"COFFEE|COFF|STARBUCKS|PEETS|BLUE BTL", "coffee"),
    (r"TRADER JOE|SAFEWAY|BERKELEY BOWL|COSTCO|WHOLE FOODS", "groceries"),
    (r"UBER|LYFT|CLIPPER|BART|CHEVRON|SHELL OIL", "transport"),
    (r"UNITED|AIRLINES|AIRBNB|MARRIOTT|HOTEL", "travel"),
    (r"NETFLIX|SPOTIFY|APPLE\.COM/BILL|GOOGLE \*ONE", "subscriptions"),
    (r"CVS|PHARMACY|DROGASIL|FITNESS", "health"),
    (r"TICKETMASTER|\bTM \*|AMC ", "entertainment"),
    (r"CALCENTRAL|STUDENT STORE|TUITION", "education"),
    (r"AMAZON|AMZN|TARGET|UNIQLO", "shopping"),
    (r"RENT|CONDOMINIO", "housing"),
    (r"PG&E|COMCAST|VERIZON|AT&T", "utilities"),
    (r"PAYROLL|STIPEND", "income"),
    (r"FEE|TARIFA|INTEREST", "fees"),
    (r"VENMO|ZELLE|PIX|AUTOPAY|TRANSFER", "transfer"),
]
_COMPILED = [(re.compile(p, re.IGNORECASE), c) for p, c in RULES]


def categorize(txn):
    for pattern, cat in _COMPILED:
        if pattern.search(txn["description"]):
            return cat
    return "shopping"  # most common catch-all for unknown merchants


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", type=Path, default=DATA)
    ap.add_argument("--run-id", default="rules")
    args = ap.parse_args()
    txns = read_csv(ROOT / args.data / "transactions.csv")
    rows = [{"txn_id": t["txn_id"], "category": categorize(t), "confidence": "high", "source": "rules"}
            for t in txns]
    write_csv(RUNS / args.run_id / "predictions.csv", rows)
    print(f"rules: {len(rows)} predictions -> runs/{args.run_id}/predictions.csv")


if __name__ == "__main__":
    main()

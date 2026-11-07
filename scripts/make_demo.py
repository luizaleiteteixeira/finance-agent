"""Build the synthetic demo dataset (data/demo) that the review app serves with --demo.

It is persona A from the synthetic dev world, categorized by the same LLM run (llm-v1-dev),
with monthly statements built from opening balances so balances, coverage and the "does it
fit?" projection work exactly as they do on real data. Nothing here is real.

    .venv/bin/python scripts/make_demo.py
    .venv/bin/python -m review.app --demo          # http://127.0.0.1:8766
"""

import json
import sys
from collections import defaultdict
from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from agent.common import read_csv, write_csv  # noqa: E402

SRC = ROOT / "data" / "synthetic"
PREDS = ROOT / "runs" / "llm-v1-dev" / "predictions.csv"
OUT = ROOT / "data" / "demo"
USER = "persona_a"
OPENING = {"checking": Decimal("9000.00"), "savings": Decimal("9500.00"), "credit": Decimal("0.00")}
KIND = {"checking": "checking", "savings": "savings", "credit": "card"}


def month_end(d):
    nxt = date(d.year + (d.month == 12), d.month % 12 + 1, 1)
    return nxt - timedelta(days=1)


def main():
    accounts = [a for a in read_csv(SRC / "accounts.csv") if a["user"] == USER]
    txns = [t for t in read_csv(SRC / "transactions.csv") if t["user"] == USER]
    ids = {t["txn_id"] for t in txns}
    preds = [p for p in read_csv(PREDS) if p["txn_id"] in ids]
    assert len(preds) == len(txns), "every demo transaction needs an LLM prediction"

    first = date.fromisoformat(min(t["date"] for t in txns))
    last = date.fromisoformat(max(t["date"] for t in txns))
    months = []
    d = date(first.year, first.month, 1)
    while d <= last:
        months.append((d, month_end(d)))
        d = month_end(d) + timedelta(days=1)

    by_acct = defaultdict(list)
    for t in txns:
        by_acct[t["account_id"]].append(t)
    rec = []
    for a in accounts:
        kind = KIND[a["type"]]
        bal = OPENING[a["type"]]
        for start, end in months:
            flow = sum((Decimal(t["amount"]) for t in by_acct[a["account_id"]]
                        if start.isoformat() <= t["date"] <= end.isoformat()), Decimal(0))
            n = sum(1 for t in by_acct[a["account_id"]] if start.isoformat() <= t["date"] <= end.isoformat())
            if kind == "card":
                # The generator's autopay amounts are not tied to the card balance, so model the
                # card as paid in full: what I owe at each closing is that month's charges.
                charges = -sum((Decimal(t["amount"]) for t in by_acct[a["account_id"]]
                                if start.isoformat() <= t["date"] <= end.isoformat() and Decimal(t["amount"]) < 0), Decimal(0))
                begin, bal = bal, charges
                period = f"closing {end.isoformat()}"
            else:
                begin, bal = bal, bal + flow
                period = f"{start.isoformat()}..{end.isoformat()}"
            rec.append({"source": "synthetic", "kind": kind, "account": a["account_id"], "period": period,
                        "begin": f"{begin:.2f}", "end": f"{bal:.2f}", "sum": f"{flow:.2f}", "n": n, "ok": True})

    OUT.mkdir(parents=True, exist_ok=True)
    write_csv(OUT / "transactions.csv", txns)
    write_csv(OUT / "accounts.csv", [{**a, "type": "credit_card" if a["type"] == "credit" else a["type"]} for a in accounts])
    write_csv(OUT / "reconciliation.csv", rec)
    write_csv(OUT / "predictions.csv", preds)
    (OUT / "memory.json").write_text(json.dumps({"note": "Synthetic demo: starts with no memory.", "rules": []}, indent=2) + "\n")
    (OUT / "balances.json").write_text(json.dumps({"note": "Synthetic demo.", "accounts": [
        {"account_id": "brokerage", "name": "Brokerage (synthetic)", "type": "investments", "balance": 18000.00,
         "as_of": months[-1][1].isoformat(), "source": "synthetic"}]}, indent=2) + "\n")
    (OUT / "plan.json").write_text(json.dumps({
        "note": "Synthetic demo persona: analyst, ~$95k salary.",
        "monthly_inflow_estimate": 5300.00, "inflow_note": "take-home pay",
        "floors": {"bofa_checking": 2000.00, "bofa_savings": 8000.00}}, indent=2) + "\n")
    (OUT / "demo.json").write_text(json.dumps({"today": (months[-1][1] + timedelta(days=5)).isoformat(),
                                               "persona": USER, "source": "data/synthetic (dev world, seed 42)"}, indent=2) + "\n")
    print(f"{len(txns)} transactions, {len(accounts)} accounts, {len(rec)} statements -> {OUT.relative_to(ROOT)}")
    for r in rec:
        if r["period"].endswith(months[-1][1].isoformat()):
            print(f"  {r['account']:12} {r['kind']:9} end {r['end']}")


if __name__ == "__main__":
    main()

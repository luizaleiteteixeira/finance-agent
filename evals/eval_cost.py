"""E7: cost per user per month, from the ledger of real model calls (runs/ledger.jsonl).

Unit costs come from actual calls; usage assumptions are stated and easy to change.
    .venv/bin/python -m evals.eval_cost
"""

import json
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
LEDGER = ROOT / "runs" / "ledger.jsonl"
OUT = ROOT / "evals" / "results" / "cost.json"

# Assumptions for one user and one month (my own BofA data: 459 transactions in ~6.5 months).
TXNS_PER_MONTH = 75
SUMMARIES_PER_MONTH = 4          # weekly
QUESTIONS_PER_MONTH = 20


def main():
    rows = [json.loads(l) for l in LEDGER.read_text().splitlines() if l.strip()]
    by_stage = defaultdict(lambda: {"calls": 0, "cost": 0.0, "txns": 0})
    for r in rows:
        s = by_stage[r.get("stage", "?")]
        s["calls"] += 1
        s["cost"] += r.get("cost_usd", 0.0)
        s["txns"] += r.get("n_txns", 0) or 0
    cat = by_stage["categorize"]
    per_txn = cat["cost"] / max(1, cat["txns"])
    per_summary = by_stage["explain"]["cost"] / max(1, by_stage["explain"]["calls"])
    questions = sum(1 for r in rows if r.get("stage") == "agent" and r.get("step") == 1)
    per_question = by_stage["agent"]["cost"] / max(1, questions)
    monthly = {"categorize": per_txn * TXNS_PER_MONTH, "summaries": per_summary * SUMMARIES_PER_MONTH,
               "questions": per_question * QUESTIONS_PER_MONTH}
    out = {"assumptions": {"transactions_per_month": TXNS_PER_MONTH, "summaries_per_month": SUMMARIES_PER_MONTH,
                           "questions_per_month": QUESTIONS_PER_MONTH, "model": "gpt-6-luna (Standard tier)"},
           "unit_costs_usd": {"per_transaction_categorized": round(per_txn, 7), "per_summary": round(per_summary, 6),
                              "per_question": round(per_question, 6)},
           "per_user_per_month_usd": {k: round(v, 5) for k, v in monthly.items()} | {"total": round(sum(monthly.values()), 4)},
           "ledger_totals_usd": {k: round(v["cost"], 4) for k, v in by_stage.items()} | {"all": round(sum(v["cost"] for v in by_stage.values()), 4)},
           "ledger_calls": {k: v["calls"] for k, v in by_stage.items()}}
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(out, indent=2) + "\n")
    print(json.dumps(out, indent=2))


if __name__ == "__main__":
    main()

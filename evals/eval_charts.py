"""E8: "ask for my own chart". Does the model turn requests into the right chart specification?

Twelve requests (English and Portuguese, filters, comparisons, an own category, and two the app must refuse),
each with the fields that matter for it. Synthetic categories and accounts; no personal data is sent.
    .venv/bin/python -m evals.eval_charts
"""

import json
from pathlib import Path

from agent.charts import ask_spec, validate
from agent.llm_categorizer import client

OUT = Path(__file__).resolve().parent / "results" / "charts.json"
cats = {"groceries": "Groceries", "dining": "Eating out", "rideshare": "Rides", "personal_care": "Personal care",
        "home_supplies": "Home supplies", "travel": "Travel", "c_clothing": "Clothing", "income": "Income", "transfer": "Transfers"}
accts = {"a1": "Checking", "a2": "Flat 2% Card"}
months = ["2026-06", "2026-07", "2026-08", "2026-09"]
# request -> expected fields (only the fields that matter for that request)
CASES = [
 ("Groceries by month", dict(supported=True, group_by="month", categories=["groceries"])),
 ("mercado vs restaurante por mês", dict(supported=True, group_by="month", split_by_category=True, categories={"groceries", "dining"})),
 ("My top 10 merchants", dict(supported=True, group_by="merchant", top_n=10)),
 ("Eating out by week", dict(supported=True, group_by="week", categories=["dining"])),
 ("Spending by account", dict(supported=True, group_by="account")),
 ("quanto gastei com roupas desde julho", dict(supported=True, categories=["c_clothing"], start_month="2026-07")),
 ("Uber rides per month", dict(supported=True, group_by="month", categories=["rideshare"])),
 ("where does my money go?", dict(supported=True, group_by="category")),
 ("spending on my credit card only, by month", dict(supported=True, group_by="month", accounts=["a2"])),
 ("Trader Joe's by month", dict(supported=True, group_by="month", merchant_contains="trader")),
 ("forecast my balance for 2030", dict(supported=False)),
 ("show my salary by month", dict(supported=False)),
]
ok = 0; cost = 0; rows = []
for req, exp in CASES:
    raw, c = ask_spec(req, cats, accts, months, client()); cost += c
    spec, _ = validate(raw, cats, accts, months)
    bad = []
    for k, v in exp.items():
        got = spec[k]
        if isinstance(v, set): good = set(got) == v
        elif k == "merchant_contains": good = bool(got) and v in got.lower()
        else: good = got == v
        if not good: bad.append(f"{k}={got!r}")
    ok += not bad
    rows.append((req, "ok" if not bad else "MISS " + ", ".join(bad)))
for r in rows:
    print(f"{r[1]:<40} {r[0]}")
print(f"{ok}/{len(CASES)} correct, cost ${cost:.4f}")
OUT.write_text(json.dumps({"correct": ok, "cases": len(CASES), "cost_usd": round(cost, 5),
                           "results": [{"request": a, "result": b} for a, b in rows]}, indent=1, ensure_ascii=False))

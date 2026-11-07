"""Export a static, shareable demo of the app on the synthetic persona (no server, no real data).

Every number on the page is computed here by the same code the app uses (review/app.py Store
+ agent/tools.py), then embedded in the page:
  - state, spending (both travel views), goal, AI summary
  - "Does it fit?" for every cost from $250 to $10,000 in $250 steps, for the next 12 months
  - Ask: the 30 recorded questions and answers from evals/eval_agent.py
In the demo, approvals live only in the browser tab, rules cannot be saved, and new questions
need the local app.

    .venv/bin/python scripts/export_static.py          # -> dist/demo/index.html
"""

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from review.app import PAGE, Store  # noqa: E402

DEMO = ROOT / "data" / "demo"
OUT = ROOT / "dist" / "demo"
COSTS = list(range(250, 10001, 250))


def next_months(start, n):
    y, m = int(start[:4]), int(start[5:7])
    out = []
    for _ in range(n):
        out.append(f"{y}-{m:02d}")
        y, m = (y + 1, 1) if m == 12 else (y, m + 1)
    return out


def all_actions(st):
    """Every live action, ranked; the page shows the top 3 and hides any I mark."""
    return st.actions(top=99)["top"]


def main():
    cfg = json.loads((DEMO / "demo.json").read_text())
    st = Store(DEMO, DEMO / "predictions.csv", DEMO / "memory.json", DEMO / "decisions.json", DEMO, cfg["today"])
    from agent.common import categories
    state = {"txns": st.resolve(), "categories": [{"id": c["id"], "label": c["label"], "description": c["description"]}
                                                  for c in categories()],
             "rules": [], "dataset_note": "Demo with synthetic data (a made-up analyst, ~$95k). Nothing here is real; "
                                         "changes stay in this browser tab."}
    from agent.tools import to_json
    summary = st.last_summary()
    if not summary:
        summary = st.summary()        # one cheap API call; saved in data/demo/runs/explain
    months = next_months(st.today()[:7], 12)
    trips, inputs = {}, None
    for m in months:
        for c in COSTS:
            r = st.trip(f"{c:.2f}", m)
            inputs = inputs or r["inputs"]
            r = {k: v for k, v in r.items() if k != "inputs"}
            r["path"] = [{"month": p["month"], "cash": p["cash"]} for p in r["path"]]
            trips[f"{c}|{m}"] = r
    evals = json.loads((ROOT / "evals" / "results" / "agent_eval.json").read_text())
    ask = [{k: r[k] for k in ("q", "answer", "tools", "faithful", "unverified", "advice_flags", "steps", "cost_usd")}
           for r in evals["results"]]
    data = {"state": state, "spending": {"paid": st.spending("paid"), "trip": st.spending("trip")},
            "goal": to_json(st.goal()), "summary": summary, "trips": trips, "tripInputs": inputs,
            "tripCosts": [COSTS[0], COSTS[-1], 250], "tripMonths": months, "ask": ask,
            "evalSummary": evals["summary"], "actions": {"all": all_actions(st)}}
    blob = json.dumps(data, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
    page = PAGE.read_text()
    marker = "<script>\nconst TABS"
    assert marker in page, "page layout changed: update export_static.py"
    page = page.replace(marker, f"<script>window.STATIC = {blob};</script>\n{marker}", 1)
    page = page.replace("<title>Transaction Review</title>", "<title>Finance Agent Demo</title>", 1)
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "index.html").write_text(page)
    print(f"{OUT.relative_to(ROOT)}/index.html  {len(page) / 1e6:.2f} MB  "
          f"({len(state['txns'])} transactions, {len(trips)} trip checks, {len(ask)} recorded questions)")


if __name__ == "__main__":
    main()

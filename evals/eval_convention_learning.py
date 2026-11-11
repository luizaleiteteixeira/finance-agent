"""Second user test: does a correction of a confident AI answer stay learned in the next months?

My father's pattern, on the synthetic demo: in the first month he re-files his 6 most frequent merchants that the
AI filed confidently (his own convention, e.g. Uniqlo -> Clothing). How many questions about those merchants do
the following months still ask, and is any of them filed wrong? No API calls.
    .venv/bin/python -m evals.eval_convention_learning
"""
import json, shutil, sys, tempfile
from collections import Counter
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from review.app import Store
tmp = Path(tempfile.mkdtemp())
shutil.copy("data/demo/memory.json", tmp / "memory.json")
st = Store(Path("data/demo"), Path("data/demo/predictions.csv"), tmp / "memory.json", tmp / "decisions.json", home=tmp)
everything = list(st.txns)
months = sorted({t["date"][:7] for t in everything})
st.txns = [t for t in everything if t["date"][:7] == months[0]]
rows = st.resolve()
top = [k for k, _ in Counter(t["pattern"] for t in st.resolve() if t["src"] == "ai_high" and not t.get("marketplace")).most_common(6)]
# his convention for each: a category different from the AI's
mine = {k: ("home_supplies" if next(t for t in rows if t["pattern"] == k)["category"] != "home_supplies" else "shopping") for k in top}
for k in top:   # month 1: he changes one transaction of each merchant
    t = next(t for t in rows if t["pattern"] == k)
    st.decide(t["txn_id"], mine[k])
asked = {}
for m in months[1:]:
    st.txns = [t for t in everything if t["date"][:7] <= m]
    n = 0
    while True:
        q = [t for t in st.resolve() if t["pattern"] in mine and t["src"] in ("ai_medium", "ai_low")]
        if not q: break
        res = st.decide(q[0]["txn_id"], mine[q[0]["pattern"]]); n += 1
        todo = (res or {}).get("to_approve") or []
        if todo:
            st.decide_many(todo, mine[q[0]["pattern"]]); n += 1
    wrong = sum(1 for t in st.resolve() if t["pattern"] in mine and t["date"][:7] == m and t["category"] != mine[t["pattern"]])
    asked[m] = (n, wrong)
print(json.dumps({"merchants": len(top), "clicks_and_wrong_by_month": asked}))

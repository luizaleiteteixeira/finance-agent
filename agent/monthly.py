"""Add a new month of my statements in one command, and keep it a clean held-out test.

1. Import every PDF in data/private/inbox (stable IDs, so nothing old is renumbered).
2. Categorize only the new transactions (the LLM run resumes; old answers are reused).
3. Snapshot what the system decided for the new transactions BEFORE I review them
   (memory first, then the LLM), to data/private/runs/heldout/<date>.csv.
4. Print what needs my review.

After I review the new month in the app, score the snapshot against my decisions:
    .venv/bin/python -m agent.monthly --score data/private/runs/heldout/<file>.csv

    .venv/bin/python -m agent.monthly
"""

import argparse
import subprocess
import sys
from collections import Counter
from datetime import date
from pathlib import Path

from agent.common import ROOT, read_csv, write_csv

P = ROOT / "data" / "private"
RUN = P / "runs" / "llm-v1-bofa"


def store():
    from review.app import Store
    return Store(P / "bofa", RUN / "predictions.csv", P / "memory.json", P / "decisions.json")


def update():
    before = {t["txn_id"] for t in read_csv(P / "bofa" / "transactions.csv")}
    py = sys.executable
    r = subprocess.run([py, "-m", "agent.import_bofa"], cwd=ROOT, capture_output=True, text=True)
    print(r.stdout.strip().splitlines()[0] if r.stdout else r.stderr)
    if r.returncode:
        sys.exit("import failed: a statement did not reconcile (see above); nothing else was changed")
    new = [t for t in read_csv(P / "bofa" / "transactions.csv") if t["txn_id"] not in before]
    if not new:
        print("no new transactions")
        return
    subprocess.run([py, "-m", "agent.llm_categorizer", "--data", "data/private/bofa", "--runs-dir", "data/private/runs",
                    "--run-id", "llm-v1-bofa"], cwd=ROOT, check=True)
    st = store()
    ids = {t["txn_id"] for t in new}
    rows = [t for t in st.resolve() if t["txn_id"] in ids]
    out = P / "runs" / "heldout" / f"{date.today().isoformat()}.csv"
    write_csv(out, [{"txn_id": t["txn_id"], "date": t["date"], "category": t["category"], "src": t["src"],
                     "rule": t["rule"], "ai_category": t["ai_category"], "ai_confidence": t["ai_confidence"]}
                    for t in rows])
    src = Counter(t["src"] for t in rows)
    print(f"{len(rows)} new transactions ({min(t['date'] for t in rows)} to {max(t['date'] for t in rows)}): "
          f"{src['memory']} filed by my memory, {src['ai_high']} by the AI, "
          f"{src['ai_medium'] + src['ai_low']} need my review")
    print(f"snapshot for the held-out score: {out.relative_to(ROOT)}")
    print("next: open the app (python -m review.app), review the new month, then run --score on the snapshot")


def score(snapshot):
    snap = read_csv(snapshot)
    final = {t["txn_id"]: t for t in store().resolve()}
    checked = [s for s in snap if final[s["txn_id"]]["src"] == "you"]
    if not checked:
        sys.exit("none of the new transactions has been reviewed yet")
    asked = [s for s in checked if s["src"] in ("ai_medium", "ai_low")]
    filed = [s for s in checked if s["src"] in ("memory", "ai_high")]
    right = lambda rows: sum(final[s["txn_id"]]["category"] == s["category"] for s in rows)
    print(f"held-out month, {len(checked)} of {len(snap)} new transactions reviewed by me")
    print(f"  filed without asking: {len(filed)}  right: {right(filed)}  "
          f"({right(filed) / max(1, len(filed)):.0%})  <- the number that matters")
    print(f"     by memory: {sum(s['src'] == 'memory' for s in filed)}  right: {right([s for s in filed if s['src'] == 'memory'])}")
    print(f"     by the AI: {sum(s['src'] == 'ai_high' for s in filed)}  right: {right([s for s in filed if s['src'] == 'ai_high'])}")
    print(f"  asked me:             {len(asked)}  AI's suggestion right: {right(asked)}")
    print(f"  review burden: {len(asked)} of {len(snap)} ({len(asked) / len(snap):.0%})")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--score", type=Path)
    a = ap.parse_args()
    score(ROOT / a.score) if a.score else update()


if __name__ == "__main__":
    main()

"""Effort and precision of the monthly "Check the AI's work", with and without trust per category.

Replays the held-out synthetic test world month by month, per persona, with my blind golden labels as
the user's answers and the frozen llm-v1-test predictions as the AI:
  1. I answer the review queue (each answer learns, as in the app).
  2. I check the AI's confident answers grouped by merchant: one click per group if all are right,
     otherwise one "change all" plus one click per transaction that still differs.
  3. Measure clicks, groups shown, and silent errors left in that month.
The only difference between the two runs is whether categories I have proven the AI right in are
skipped (Store.trusted: at least 5 confirmed groups, at most 1 in 10 corrected).

    .venv/bin/python -m evals.eval_audit_trust
"""

import copy
import json
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from agent.common import canonical, now, read_csv  # noqa: E402
from review.app import Store  # noqa: E402

DATA = ROOT / "data" / "synthetic_test"
OUT = ROOT / "evals" / "results" / "audit_trust.json"


class Sim(Store):
    def __init__(self, base, txns, use_trust):
        self.__dict__.update(copy.copy(base.__dict__))
        self.txns = txns
        self._mem, self._dec, self.use_trust = {"rules": []}, {}, use_trust

    def memory(self):
        return copy.deepcopy(self._mem)

    def rules(self):
        from agent.memory import compile_rules
        return compile_rules(self._mem["rules"])

    def save_memory(self, mem):
        self._mem = mem

    def decisions(self):
        return dict(self._dec)

    def save_decision(self, txn_id, category):
        self._dec[txn_id] = {"category": category, "decided_at": now()}

    def save_decisions(self, txn_ids, category):
        for t in txn_ids:
            self.save_decision(t, category)

    def trusted(self):
        return super().trusted() if self.use_trust else set()


def replay(base, all_txns, truth, use_trust):
    months = sorted({t["date"][:7] for t in all_txns})
    report = []
    st = Sim(base, [], use_trust)
    for m in months:
        st.txns = [t for t in all_txns if t["date"][:7] <= m]
        clicks = groups_shown = 0
        while True:   # 1. review queue, oldest first
            q = sorted((t for t in st.resolve() if t["src"] in ("ai_medium", "ai_low") and t["date"][:7] == m),
                       key=lambda t: t["date"])
            if not q:
                break
            st.decide(q[0]["txn_id"], truth[q[0]["txn_id"]])
            clicks += 1
        for g in st.audit_groups():   # 2. check the AI's work, by merchant
            groups_shown += 1
            want = Counter(truth[x] for x in g["txn_ids"]).most_common(1)[0][0]
            st.decide_many(g["txn_ids"], want, learn="once")
            clicks += 1
            for x in g["txn_ids"]:
                if truth[x] != want:
                    st.decide(x, truth[x], learn=False)
                    clicks += 1
        rows = [t for t in st.resolve() if t["date"][:7] == m]
        silent = sum(1 for t in rows if t["src"] in ("ai_high", "memory") and t["category"] != truth[t["txn_id"]])
        report.append({"month": m, "txns": len(rows), "groups_checked": groups_shown, "clicks": clicks,
                       "silent_errors": silent})
    return report


def main():
    base = Store(DATA, ROOT / "runs/llm-v1-test/predictions.csv", ROOT / "data/demo/memory.json",
                 ROOT / "data/demo/decisions.json", ROOT / "data/demo", "2026-10-05")
    truth = {r["txn_id"]: canonical(r["golden_category"]) for r in read_csv(ROOT / "data/golden/golden_test.csv")}
    out = {}
    for label, use in (("without trust", False), ("with trust per category", True)):
        per = {}
        for user in sorted({t["user"] for t in base.txns}):
            txns = [t for t in base.txns if t["user"] == user]
            for row in replay(base, txns, truth, use):
                agg = per.setdefault(row["month"], Counter())
                agg.update({k: v for k, v in row.items() if k != "month"})
        out[label] = [{"month": m, **dict(v)} for m, v in sorted(per.items())]
    OUT.write_text(json.dumps(out, indent=1))
    print("month    | without trust: groups clicks silent | with trust: groups clicks silent")
    for a, b in zip(out["without trust"], out["with trust per category"]):
        print(f"{a['month']}  | {a['groups_checked']:6} {a['clicks']:6} {a['silent_errors']:6}       "
              f"| {b['groups_checked']:6} {b['clicks']:6} {b['silent_errors']:6}")
    for k, rows in out.items():
        print(f"{k:26} total clicks {sum(r['clicks'] for r in rows):4}  months 2-6 clicks "
              f"{sum(r['clicks'] for r in rows[1:]):4}  silent errors {sum(r['silent_errors'] for r in rows):3}")


if __name__ == "__main__":
    main()

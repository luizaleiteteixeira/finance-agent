"""Replay my review of real statements with the online behavior: fresh AI answers (no memory),
the context guardrail, learning from every answer, and "approve all similar".

Inputs (private, never committed): data/private/runs/online_compare/online_preds.txt (the online AI's
answers, from the database) and my local app's final categories as the truth. Outputs only counts.

Policy simulated: I answer the review queue oldest first. After each answer the app learns. When it
offers "approve all N similar", I click it only if every one of them is right; otherwise I answer them
one by one. Each answer or approve-all is one click.

    .venv/bin/python -m evals.eval_learning_real
"""

import copy
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from agent.common import canonical, now  # noqa: E402
from review.app import PRIVATE as P, Store  # noqa: E402

OUT = P / "runs" / "online_compare" / "learning_replay.json"


class Sim(Store):
    """The real Store logic, with memory and decisions kept in memory and switchable features."""

    def __init__(self, base, preds, guard=True, learn=True):
        self.__dict__.update(copy.copy(base.__dict__))
        self.preds = preds
        self._mem, self._dec, self.guard, self.do_learn = {"rules": []}, {}, guard, learn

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

    def remove_decision(self, txn_id):
        self._dec.pop(txn_id, None)

    def learn(self, txn_id, category):
        return super().learn(txn_id, category) if self.do_learn else None

    def resolve(self, rules=None, decisions=None):
        rows = super().resolve(rules, decisions)
        if not self.guard:   # undo the guardrail: confident AI answers file themselves
            for r in rows:
                if r["src"] == "ai_medium" and not r["rule"] and self.preds[r["txn_id"]]["confidence"] == "high":
                    r["src"] = "ai_high"
        return rows


def replay(base, preds, truth, guard, learn, bulk):
    st = Sim(base, preds, guard, learn)
    clicks = answers = bulk_clicks = 0
    while True:
        queue = sorted((t for t in st.resolve() if t["src"] in ("ai_medium", "ai_low")), key=lambda t: t["date"])
        if not queue:
            break
        t = queue[0]
        res = st.decide(t["txn_id"], truth[t["txn_id"]])
        clicks += 1
        answers += 1
        todo = (res or {}).get("to_approve") or []
        if bulk and todo and all(truth[x] == res["category"] for x in todo):
            st.decide_many(todo, res["category"])
            clicks += 1
            bulk_clicks += 1
    final = {t["txn_id"]: t for t in st.resolve()}
    silent = [x for x, t in final.items() if t["src"] in ("memory", "ai_high") and t["category"] != truth[x]]
    rules = st.memory()["rules"]
    return {"clicks": clicks, "answers_one_by_one": answers, "approve_all_clicks": bulk_clicks,
            "silent_errors": len(silent), "rules_learned": len(rules),
            "rules_suggest_only": sum(1 for r in rules if r.get("soft"))}


def replay_by_month(base, preds, truth):
    """Statements arrive one month at a time (the second user test's complaint: a new month asked the
    same questions again). Full app: guardrail, learning, approve all similar. Clicks per month."""
    st = Sim(base, preds, True, True)
    everything = list(base.txns)
    out = {}
    for m in sorted({t["date"][:7] for t in everything}):
        st.txns = [t for t in everything if t["date"][:7] <= m]
        clicks = 0
        while True:
            queue = sorted((t for t in st.resolve() if t["src"] in ("ai_medium", "ai_low")), key=lambda t: t["date"])
            if not queue:
                break
            res = st.decide(queue[0]["txn_id"], truth[queue[0]["txn_id"]])
            clicks += 1
            todo = (res or {}).get("to_approve") or []
            if todo and all(truth[x] == res["category"] for x in todo):
                st.decide_many(todo, res["category"])
                clicks += 1
        n = sum(1 for t in everything if t["date"][:7] == m)
        rows = {t["txn_id"]: t for t in st.resolve()}
        silent = sum(1 for x, t in rows.items() if t["date"][:7] == m
                     and t["src"] in ("memory", "ai_high") and t["category"] != truth[x])
        out[m] = {"transactions": n, "clicks": clicks, "silent_errors": silent}
    return out


def main():
    local = Store(P / "bofa", P / "runs/llm-v1-bofa/predictions.csv", P / "memory.json", P / "decisions.json")
    final = {t["txn_id"]: t for t in local.resolve()}
    online = {}
    for item in (P / "runs/online_compare/online_preds.txt").read_text().strip().split(";"):
        tid, cat, conf = item.split(",")
        online[tid] = {"txn_id": tid, "category": canonical(cat), "confidence": conf, "reason": "online AI"}
    base = copy.copy(local)
    base.txns = [t for t in local.txns if t["txn_id"] in online]
    truth = {tid: final[tid]["category"] for tid in online}
    runs = {
        "no learning, no guardrail (the online version before today)": replay(base, online, truth, False, False, False),
        "guardrail only": replay(base, online, truth, True, False, False),
        "guardrail + learning": replay(base, online, truth, True, True, False),
        "guardrail + learning + approve all similar": replay(base, online, truth, True, True, True),
    }
    monthly = replay_by_month(base, online, truth)
    out = {"transactions": len(online), "runs": runs, "by_month_full_app": monthly}
    OUT.write_text(json.dumps(out, indent=1))
    print(f"{len(online)} transactions (my Aug-Oct statements), truth = my local app's final categories")
    for k, v in runs.items():
        print(f"  {k:62} clicks {v['clicks']:3}  silent errors {v['silent_errors']:2}  "
              f"rules {v['rules_learned']:3} ({v['rules_suggest_only']} suggest-only)")
    print("  one month at a time (full app):  " + "; ".join(f"{m}: {v['transactions']} txns, {v['clicks']} clicks, "
                                                           f"{v['silent_errors']} silent" for m, v in monthly.items()))


if __name__ == "__main__":
    main()

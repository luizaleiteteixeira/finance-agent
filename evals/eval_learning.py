"""E2: the learning curve. Does the review burden shrink, and accuracy rise, as my answers
accumulate as memory?

Replays the held-out TEST world month by month for each persona, using the frozen LLM run
(llm-v1-test, no new API calls). Before month k, the user has answered months 1..k-1; each
answer becomes a merchant-memory rule (the same merchant key the review screen suggests).
Month k is then filed: memory first, otherwise the LLM; what is still uncertain goes to review.

Two user policies (the honest range):
  review-only  the user answers only what the AI asked about (the review queue)
  full-audit   the user also skims what the AI filed on its own and fixes its mistakes

"The user's answer" is my blind golden label when one exists (data/golden/golden_test.csv),
otherwise the generator's truth; the output says which. Never used to tune prompts.

    .venv/bin/python -m evals.eval_learning          # writes evals/results/learning_curve.json
"""

import json
import re
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from agent.common import canonical, now, read_csv  # noqa: E402
from review.app import suggest_pattern  # noqa: E402

DATA = ROOT / "data" / "synthetic_test"
PREDS = ROOT / "runs" / "llm-v1-test" / "predictions.csv"
GOLDEN = ROOT / "data" / "golden" / "golden_test.csv"
OUT = ROOT / "evals" / "results"


def truths():
    gt = {r["txn_id"]: canonical(r["true_category"]) for r in read_csv(DATA / "ground_truth.csv")}
    source = "generator truth (my blind golden labels not done yet)"
    if GOLDEN.exists():
        gold = {r["txn_id"]: canonical(r["golden_category"]) for r in read_csv(GOLDEN) if r.get("golden_category")}
        if gold:
            gt.update(gold)
            source = f"my golden labels where available ({len(gold)} txns), generator truth elsewhere"
    return gt, source


def replay(txns, preds, truth, policy):
    months = sorted({t["date"][:7] for t in txns})
    memory = {}   # merchant pattern -> category (newest answer wins)
    curve = []
    for k, m in enumerate(months):
        rows = [t for t in txns if t["date"][:7] == m]
        n = len(rows)
        correct = review = memory_hits = memory_wrong = errors_auto = 0
        answers = {}
        for t in rows:
            p = preds[t["txn_id"]]
            pat = suggest_pattern(t["description"])
            hit = next((cat for rx, cat in memory.items() if re.search(rx, t["description"], re.I)), None)
            if hit is not None:
                cat, uncertain = hit, False
                memory_hits += 1
                memory_wrong += cat != truth[t["txn_id"]]
            else:
                cat, uncertain = canonical(p["category"]), p["confidence"] != "high" or not p["category"]
            right = cat == truth[t["txn_id"]]
            if uncertain:
                review += 1                      # asked: the user's answer makes it right
                answers[pat] = truth[t["txn_id"]]
                right = True
            else:
                errors_auto += not right
                if policy == "full-audit" and not right:
                    answers[pat] = truth[t["txn_id"]]   # spotted while skimming, fixed
            correct += right
        curve.append({"month": m, "months_of_memory": k, "transactions": n,
                      "review_queue": review, "review_share": round(review / n, 4),
                      "accuracy_after_review": round(correct / n, 4),
                      "auto_filed_errors": errors_auto, "memory_hits": memory_hits,
                      "memory_hit_wrong": memory_wrong, "rules": len(memory)})
        memory.update(answers)
    return curve


def main():
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("--preds", type=Path, default=PREDS)
    ap.add_argument("--out", default="learning_curve.json")
    a = ap.parse_args()
    truth, source = truths()
    preds = {p["txn_id"]: p for p in read_csv(ROOT / a.preds)}
    txns = read_csv(DATA / "transactions.csv")
    users = sorted({t["user"] for t in txns})
    result = {"run_at": now(), "world": "test (held-out, seed 2026)", "predictions": str(a.preds),
              "user_answers": source, "policies": {}}
    for policy in ("review-only", "full-audit"):
        per_user = {u: replay([t for t in txns if t["user"] == u], preds, truth, policy) for u in users}
        months = sorted({c["month"] for cs in per_user.values() for c in cs})
        combined = []
        for m in months:
            cs = [c for cs in per_user.values() for c in cs if c["month"] == m]
            n = sum(c["transactions"] for c in cs)
            combined.append({"month": m, "months_of_memory": cs[0]["months_of_memory"], "transactions": n,
                             "review_queue": sum(c["review_queue"] for c in cs),
                             "review_share": round(sum(c["review_queue"] for c in cs) / n, 4),
                             "auto_filed_errors": sum(c["auto_filed_errors"] for c in cs),
                             "silent_error_rate": round(sum(c["auto_filed_errors"] for c in cs) / n, 4),
                             "memory_hits": sum(c["memory_hits"] for c in cs),
                             "memory_hit_wrong": sum(c["memory_hit_wrong"] for c in cs),
                             "rules": sum(c["rules"] for c in cs)})
        result["policies"][policy] = {"by_month": combined, "by_user": per_user}
        print(f"\n{policy}  (user answers: {source})")
        print(f"{'month':8} {'memory':>6} {'txns':>5} {'review':>7} {'share':>6} {'silent err':>10} {'mem hits':>8} {'mem wrong':>9} {'rules':>5}")
        for c in combined:
            print(f"{c['month']:8} {c['months_of_memory']:>6} {c['transactions']:>5} {c['review_queue']:>7} "
                  f"{c['review_share']:>6.1%} {c['silent_error_rate']:>10.1%} {c['memory_hits']:>8} {c['memory_hit_wrong']:>9} {c['rules']:>5}")
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / a.out).write_text(json.dumps(result, indent=2) + "\n")


if __name__ == "__main__":
    main()

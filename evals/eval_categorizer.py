"""E1: score categorizer predictions against the hidden ground truth.

Reports overall accuracy, accuracy by difficulty, and the review-queue view that matters for the
product: how many transactions get auto-filed (high confidence), how accurate those are, and how
many errors the review queue catches.

    python -m evals.eval_categorizer runs/rules/predictions.csv runs/llm-v1-dev/predictions.csv
    python -m evals.eval_categorizer --data data/synthetic_test runs/rules-test/predictions.csv
"""

import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

from agent.common import DATA, ROOT, canonical, read_csv


def score(pred_path, data=DATA, golden=None):
    truth = {r["txn_id"]: {**r, "true_category": canonical(r["true_category"])}
             for r in read_csv(data / "ground_truth.csv")}
    if golden:   # my blind labels replace the generator's answer (difficulty tags are kept)
        for g in read_csv(golden):
            truth[g["txn_id"]]["true_category"] = canonical(g["golden_category"])
    preds = [{**p, "category": canonical(p["category"])} for p in read_csv(pred_path)]
    n = len(preds)
    correct = sum(p["category"] == truth[p["txn_id"]]["true_category"] for p in preds)

    by_diff = defaultdict(lambda: [0, 0])
    for p in preds:
        d = truth[p["txn_id"]]["difficulty"]
        by_diff[d][0] += p["category"] == truth[p["txn_id"]]["true_category"]
        by_diff[d][1] += 1

    auto = [p for p in preds if p["confidence"] == "high"]
    review = [p for p in preds if p["confidence"] != "high"]
    auto_ok = sum(p["category"] == truth[p["txn_id"]]["true_category"] for p in auto)
    review_wrong = sum(p["category"] != truth[p["txn_id"]]["true_category"] for p in review)
    total_wrong = n - correct
    errors = Counter((truth[p["txn_id"]]["true_category"], p["category"]) for p in preds
                     if p["category"] != truth[p["txn_id"]]["true_category"])

    return {
        "predictions": str(pred_path),
        "n": n,
        "accuracy": round(correct / n, 4),
        "by_difficulty": {d: {"accuracy": round(c / t, 4), "n": t} for d, (c, t) in sorted(by_diff.items())},
        "auto_filed": len(auto),
        "auto_filed_accuracy": round(auto_ok / len(auto), 4) if auto else None,
        "review_queue": len(review),
        "errors_caught_by_review": f"{review_wrong}/{total_wrong}",
        "errors_auto_filed_silently": total_wrong - review_wrong,
        "adversarial_sent_to_review": "{}/{}".format(
            sum(p["confidence"] != "high" for p in preds if truth[p["txn_id"]]["difficulty"] == "adversarial"),
            sum(truth[p["txn_id"]]["difficulty"] == "adversarial" for p in preds)),
        "top_errors (true -> predicted)": [f"{t} -> {p}: {k}" for (t, p), k in errors.most_common(8)],
    }


def main():
    args = sys.argv[1:]
    data, golden = DATA, None
    while args[:1] in (["--data"], ["--golden"]):
        if args[0] == "--data":
            data = ROOT / args[1]
        else:
            golden = ROOT / args[1]
        args = args[2:]
    results = [score(Path(p), data, golden) for p in args]
    for r in results:
        if golden:
            r["truth"] = f"my golden labels ({golden.name})"
        print(json.dumps(r, indent=2))
    out = Path(sys.argv[-1]).parent / ("eval_e1_golden.json" if golden else "eval_e1.json")
    out.write_text(json.dumps(results[-1], indent=2))


if __name__ == "__main__":
    main()

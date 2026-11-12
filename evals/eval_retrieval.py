"""E11: does retrieving my own similar past answers (RAG) help with stores the app has never seen?

Setting (the held-out synthetic test world, my blind golden labels as truth): statements arrive month by month
and I have answered everything before (the full-audit user of E2). Memory rules cover every store I already
answered, so the AI only matters for stores the app has never seen. For those transactions in months 2-6,
the same AI categorizes them twice:
  A. as today: no examples;
  B. with retrieval: my 3 most similar past answers (agent/retrieval.py), from all earlier months.
Each arm runs twice (run-to-run variation is ~0.4 points), on exactly the same transactions.
Measured against my golden labels: accuracy, errors filed silently (confident and wrong), and questions asked.
    .venv/bin/python -m evals.eval_retrieval        (about $0.02)
    .venv/bin/python -m evals.eval_retrieval --real (my own statements; private, writes only counts to data/private)

The synthetic world turned out too small for this question: it repeats the same stores every month, so only 19
transactions were new to the app. The real check is my own statements, where new stores appear every month:
truth there is what I decided myself (my answers and my memory rules; rows the AI filed unchecked are left out),
examples come from my decisions in earlier months only, and the AI calls are the same the app makes.
"""

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from agent.common import canonical, read_csv  # noqa: E402
from agent.llm_categorizer import BATCH, categorize_batch, client  # noqa: E402
from agent.retrieval import similar_answers  # noqa: E402
from review.app import suggest_pattern  # noqa: E402

DATA = ROOT / "data" / "synthetic_test"
OUT = ROOT / "evals" / "results" / "retrieval.json"
RUN_DIR = ROOT / "runs" / "retrieval-e11"
RUNS = int(next((a.split("=")[1] for a in sys.argv if a.startswith("--runs=")), 2))


def evaluate(targets, examples, golden, cli, label):
    spent = [0.0]
    results = {}
    for arm in ("without", "with"):
        for k in range(RUNS):
            ans = {}
            for b in range(0, len(targets), BATCH):
                good, c = categorize_batch(cli, targets[b:b + BATCH], f"e11-{label}-{arm}-{k}", RUN_DIR,
                                           examples=examples if arm == "with" else None)
                ans.update(good)
                spent[0] += c
            right = {t["txn_id"] for t in targets if canonical(ans[t["txn_id"]]["category"]) == golden[t["txn_id"]]}
            got_ex = [t for t in targets if t["txn_id"] in examples]
            results[f"{arm} #{k + 1}"] = {
                "accuracy": round(len(right) / len(targets), 3),
                "silent_errors": sum(1 for t in targets if ans[t["txn_id"]]["confidence"] == "high" and t["txn_id"] not in right),
                "questions": sum(1 for t in targets if ans[t["txn_id"]]["confidence"] != "high"),
                "accuracy_where_examples": round(sum(1 for t in got_ex if t["txn_id"] in right) / max(1, len(got_ex)), 3)}
            print(label, arm, k + 1, results[f"{arm} #{k + 1}"])
    return results, spent[0]


def real():
    from review.app import PRIVATE as P, Store
    local = Store(P / "bofa", P / "runs/llm-v1-bofa/predictions.csv", P / "memory.json", P / "decisions.json")
    rows = local.resolve()
    truth = {t["txn_id"]: t["category"] for t in rows if t["src"] in ("you", "memory") and t["category"]}
    kinds = {a["account_id"]: a["type"] for a in local.accounts.values()}
    txns = [{**t, "account_type": kinds.get(t["account_id"], "checking"), "currency": t.get("currency") or "USD"}
            for t in local.txns if t["txn_id"] in truth]
    months = sorted({t["date"][:7] for t in txns})
    cli = client()
    RUN_DIR.mkdir(parents=True, exist_ok=True)
    targets, examples, cost = [], {}, 0.0
    for m in months[1:]:
        past = [t for t in txns if t["date"][:7] < m]
        keys = [re.compile(suggest_pattern(t["description"]), re.I) for t in past]
        new = [t for t in txns if t["date"][:7] == m and not any(k.search(t["description"]) for k in keys)]
        ex, c = similar_answers(new, [(t, truth[t["txn_id"]]) for t in past], cli)
        targets += new
        examples.update(ex)
        cost += c
    print(f"my statements: {len(targets)} transactions from stores new that month ({months[1]}..{months[-1]}); "
          f"{len(examples)} got at least one similar past answer")
    results, spent = evaluate(targets, examples, truth, cli, "real")
    out = {"transactions": len(targets), "with_examples": len(examples), "months": [months[1], months[-1]],
           "runs": results, "cost_usd": round(cost + spent, 4)}
    (P / "runs" / "online_compare" / "retrieval_real.json").write_text(json.dumps(out, indent=1))
    print(f"cost ${cost + spent:.4f}")


def main():
    if "--real" in sys.argv:
        return real()
    txns = read_csv(DATA / "transactions.csv")
    kinds = {a["account_id"]: a["type"] for a in read_csv(DATA / "accounts.csv")}
    golden = {r["txn_id"]: canonical(r["golden_category"]) for r in read_csv(ROOT / "data/golden/golden_test.csv")}
    txns = [{**t, "account_type": kinds[t["account_id"]]} for t in txns if t["txn_id"] in golden]
    months = sorted({t["date"][:7] for t in txns})
    cli = client()
    RUN_DIR.mkdir(parents=True, exist_ok=True)

    targets, examples, cost = [], {}, 0.0
    for m in months[1:]:
        past = [t for t in txns if t["date"][:7] < m]
        keys = [re.compile(suggest_pattern(t["description"]), re.I) for t in past]
        new = [t for t in txns if t["date"][:7] == m and not any(k.search(t["description"]) for k in keys)]
        ex, c = similar_answers(new, [(t, golden[t["txn_id"]]) for t in past], cli)
        targets += new
        examples.update(ex)
        cost += c
    print(f"{len(targets)} transactions from stores the app hadn't seen (months 2-{len(months)}); "
          f"{len(examples)} got at least one similar past answer")

    def run(arm, k):
        answers = {}
        for b in range(0, len(targets), BATCH):
            good, c = categorize_batch(cli, targets[b:b + BATCH], f"e11-{arm}-{k}", RUN_DIR,
                                       examples=examples if arm == "with" else None)
            answers.update(good)
            nonlocal_cost[0] += c
        return answers

    nonlocal_cost = [cost]
    results = {}
    for arm in ("without", "with"):
        for k in range(RUNS):
            ans = run(arm, k)
            right = [t for t in targets if canonical(ans[t["txn_id"]]["category"]) == golden[t["txn_id"]]]
            silent = [t for t in targets if ans[t["txn_id"]]["confidence"] == "high"
                      and canonical(ans[t["txn_id"]]["category"]) != golden[t["txn_id"]]]
            asked = [t for t in targets if ans[t["txn_id"]]["confidence"] != "high"]
            got_ex = [t for t in targets if t["txn_id"] in examples]
            results[f"{arm} #{k + 1}"] = {
                "accuracy": round(len(right) / len(targets), 3), "silent_errors": len(silent), "questions": len(asked),
                "accuracy_where_examples": round(sum(1 for t in got_ex if t in right) / max(1, len(got_ex)), 3)}
            print(arm, k + 1, results[f"{arm} #{k + 1}"])
    out = {"transactions": len(targets), "with_examples": len(examples), "runs": results,
           "cost_usd": round(nonlocal_cost[0], 4)}
    OUT.write_text(json.dumps(out, indent=1))
    print(f"cost ${nonlocal_cost[0]:.4f}")


if __name__ == "__main__":
    main()

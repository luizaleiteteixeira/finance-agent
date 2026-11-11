"""E9: is the AI's confidence trustworthy, and is "file only high" the right cut? Plus the error analysis.

No model calls ($0). The AI gives each transaction high, medium or low confidence; only high is filed without
asking. For each level: how often is it right? For each cut: how many questions would I answer (effort) and how
many wrong answers would be filed without me seeing them (silent errors)?

Two sources:
- the held-out synthetic test world, against my blind golden labels (runs v1, v3, v4: same model, prompt changes);
- my own Aug-Oct statements (private): the online AI's fresh answers against categories I decided myself
  (my answers and my memory rules only; rows the local AI filed unchecked are left out, to avoid circularity).
  Only counts are written, to data/private.

Error analysis: every silent error of the latest run, sorted into types:
- convention: the AI agrees with the generator's "true" category; I label it differently (my convention);
- opaque: the description says too little for anyone (difficulty "opaque");
- model: everything else, a real mistake;
- caught by guardrail: a payment between people or an airline charge, which the app sends to review anyway.
    .venv/bin/python -m evals.eval_calibration
"""

import csv
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from agent.common import canonical  # noqa: E402
from agent.guardrails import needs_context  # noqa: E402

RUNS = {"v1": "llm-v1-test", "v3": "llm-v3b-test", "v4": "llm-v4-test"}
OUT = ROOT / "evals" / "results" / "calibration.json"
PRIVATE_OUT = ROOT / "data" / "private" / "runs" / "online_compare" / "calibration_real.json"
CUTS = {"file high only (today)": {"high"}, "file high + medium": {"high", "medium"}, "file nothing": set()}


def read(path):
    with open(path, newline="") as f:
        return list(csv.DictReader(f))


def score(pairs):
    """pairs: [(confidence, right, guarded)] -> per level and per cut. guarded: the guardrail sends it to review."""
    lv = defaultdict(lambda: [0, 0])
    for c, ok, _ in pairs:
        lv[c][0] += 1
        lv[c][1] += ok
    levels = {c: {"n": n, "right": r, "precision": round(r / n, 3) if n else None}
              for c, (n, r) in sorted(lv.items(), key=lambda x: ["high", "medium", "low"].index(x[0]))}
    cuts = {name: {"questions": sum(1 for c, _, _ in pairs if c not in filed),
                   "silent_errors": sum(1 for c, ok, _ in pairs if c in filed and not ok)} for name, filed in CUTS.items()}
    cuts["file high only + guardrail (the app)"] = {"questions": sum(1 for c, _, g in pairs if c != "high" or g),
                                                    "silent_errors": sum(1 for c, ok, g in pairs if c == "high" and not g and not ok)}
    return {"n": len(pairs), "levels": levels, "cuts": cuts}


def synthetic():
    golden = {r["txn_id"]: canonical(r["golden_category"]) for r in read(ROOT / "data/golden/golden_test.csv")}
    gen = {r["txn_id"]: (canonical(r["true_category"]), r["difficulty"]) for r in read(ROOT / "data/synthetic_test/ground_truth.csv")}
    txns = {r["txn_id"]: r for r in read(ROOT / "data/synthetic_test/transactions.csv")}
    out, errors = {}, []
    for name, run in RUNS.items():
        preds = read(ROOT / "runs" / run / "predictions.csv")
        pairs = [(p["confidence"], canonical(p["category"]) == golden[p["txn_id"]], bool(needs_context(txns[p["txn_id"]])))
                 for p in preds if p["txn_id"] in golden]
        out[name] = score(pairs)
        high_by_cat = defaultdict(lambda: [0, 0])
        for p in preds:
            if p["txn_id"] in golden and p["confidence"] == "high":
                c = high_by_cat[canonical(p["category"])]
                c[0] += 1
                c[1] += canonical(p["category"]) == golden[p["txn_id"]]
        out[name]["high_precision_by_ai_category"] = {k: f"{r}/{n}" for k, (n, r) in sorted(high_by_cat.items(), key=lambda x: x[1][1] / x[1][0]) if r < n}
        if name == "v4":
            for p in preds:
                t = p["txn_id"]
                if t in golden and p["confidence"] == "high" and canonical(p["category"]) != golden[t]:
                    true, diff = gen[t]
                    kind = "opaque" if diff == "opaque" else "convention" if canonical(p["category"]) == true else "model"
                    if needs_context(txns[t]):
                        kind = "caught by guardrail"
                    errors.append({"kind": kind, "description": txns[t]["description"], "memo": txns[t]["memo"],
                                   "ai": canonical(p["category"]), "mine": golden[t], "generator": true, "difficulty": diff})
    return out, errors


def real():
    from review.app import PRIVATE as P, Store
    f = P / "runs/online_compare/online_preds.txt"
    if not f.exists():
        return None
    local = Store(P / "bofa", P / "runs/llm-v1-bofa/predictions.csv", P / "memory.json", P / "decisions.json")
    final = {t["txn_id"]: t for t in local.resolve()}
    pairs, by_cat = [], defaultdict(lambda: [0, 0])
    for item in f.read_text().strip().split(";"):
        tid, cat, conf = item.split(",")
        t = final.get(tid)
        if not t or t["src"] in ("ai_high", "ai"):   # keep only what I decided (answer or my rule)
            continue
        ok = canonical(cat) == t["category"]
        pairs.append((conf, ok, bool(needs_context(t))))
        if conf == "high" and not needs_context(t):
            by_cat[canonical(cat)][0] += 1
            by_cat[canonical(cat)][1] += ok
    res = score(pairs)
    res["high_wrong_by_ai_category_after_guardrail"] = {k: f"{n - r} of {n}" for k, (n, r) in by_cat.items() if r < n}
    return res


def main():
    syn, errors = synthetic()
    kinds = Counter(e["kind"] for e in errors)
    groups = Counter((e["kind"], e["description"].split(" #")[0][:24], e["ai"], e["mine"]) for e in errors)
    result = {"synthetic_test_world": syn,
              "silent_errors_v4": {"total": len(errors), "by_kind": dict(kinds),
                                   "groups": [{"kind": k, "merchant": m, "ai": a, "mine": g, "count": n}
                                              for (k, m, a, g), n in groups.most_common()]}}
    OUT.write_text(json.dumps(result, indent=1))
    for v, r in syn.items():
        lv = ", ".join(f"{c} {x['right']}/{x['n']} ({x['precision']:.0%})" for c, x in r["levels"].items())
        cuts = "; ".join(f"{k}: {x['questions']} q, {x['silent_errors']} silent" for k, x in r["cuts"].items())
        print(f"synthetic {v}: {lv}\n   {cuts}\n   high, wrong most: {r['high_precision_by_ai_category']}")
    print(f"\nsilent errors v4: {len(errors)} {dict(kinds)}")
    for g in result["silent_errors_v4"]["groups"]:
        print(f"  {g['count']:>2} {g['kind']:<10} {g['merchant']:<26} AI {g['ai']:<14} mine {g['mine']}")
    r = real()
    if r:
        PRIVATE_OUT.write_text(json.dumps(r, indent=1))
        lv = ", ".join(f"{c} {x['right']}/{x['n']} ({x['precision']:.0%})" for c, x in r["levels"].items())
        cuts = "; ".join(f"{k}: {x['questions']} q, {x['silent_errors']} silent" for k, x in r["cuts"].items())
        print(f"\nmy real data (only rows I decided): {lv}\n   {cuts}\n   high, wrong after guardrail: {r['high_wrong_by_ai_category_after_guardrail']}")


if __name__ == "__main__":
    main()

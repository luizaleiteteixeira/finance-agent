"""Merchant memory: the user's own answers, stored as rules, applied before (and over) the LLM.

A rule matches a transaction when its `match` regex hits the description, or its optional
`memo_match` regex hits the memo; optional `amounts` (absolute value) and `date_from` /
`date_to` narrow it further. First matching rule wins. Memory answers are filed with high
confidence and never sent to review: the user already decided.

Usage (real data, everything stays in data/private/):
    python -m agent.memory --data data/private/bofa \
        --preds data/private/runs/llm-v1-bofa/predictions.csv \
        --memory data/private/memory.json --out data/private/runs/llm-v1-bofa/final.csv
"""

import argparse
import json
import re
from collections import Counter
from pathlib import Path

from agent.common import ROOT, canonical, category_ids, read_csv, write_csv


def load(path):
    mem = json.loads(Path(path).read_text())
    return compile_rules(mem["rules"], extra=[c["id"] for c in mem.get("custom_categories", [])])


def compile_rules(rules, extra=()):
    """Canonical categories and compiled regexes, for rules from a file or a database.
    extra: the person's own category ids (named from "Other"), which their rules may use."""
    rules = [dict(r) for r in rules]
    valid = set(category_ids()) | set(extra)
    for r in rules:
        r["category"] = canonical(r["category"])
        if r["category"] not in valid:
            raise SystemExit(f"memory rule {r['id']}: unknown category {r['category']!r}")
        r["_re"] = re.compile(r["match"], re.I)
        r["_memo"] = re.compile(r["memo_match"], re.I) if r.get("memo_match") else None
    return rules


def lookup(rules, txn):
    amt = abs(float(txn["amount"]))
    for r in rules:
        hit = r["_re"].search(txn["description"]) or (r["_memo"] and r["_memo"].search(txn["memo"] or ""))
        if not hit:
            continue
        if "amounts" in r and not any(abs(amt - a) < 0.005 for a in r["amounts"]):
            continue
        if r.get("date_from") and txn["date"] < r["date_from"]:
            continue
        if r.get("date_to") and txn["date"] > r["date_to"]:
            continue
        return r
    return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", type=Path, required=True)
    ap.add_argument("--preds", type=Path, required=True)
    ap.add_argument("--memory", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    args = ap.parse_args()

    rules = load(ROOT / args.memory)
    txns = {t["txn_id"]: t for t in read_csv(ROOT / args.data / "transactions.csv")}
    preds = [{**p, "category": canonical(p["category"])} for p in read_csv(ROOT / args.preds)]

    rows, per_rule = [], Counter()
    agree = Counter()   # how the LLM did on transactions where I gave the answer
    for p in preds:
        t = txns[p["txn_id"]]
        r = lookup(rules, t)
        if r:
            per_rule[r["id"]] += 1
            bucket = "auto" if p["confidence"] == "high" else "review"
            agree[(bucket, p["category"] == r["category"])] += 1
            rows.append({"txn_id": p["txn_id"], "category": r["category"], "confidence": "high",
                         "source": f"memory:{r['id']}", "llm_category": p["category"],
                         "llm_confidence": p["confidence"], "reason": r["note"]})
        else:
            rows.append({"txn_id": p["txn_id"], "category": p["category"], "confidence": p["confidence"],
                         "source": p["source"], "llm_category": p["category"],
                         "llm_confidence": p["confidence"], "reason": p["reason"]})
    write_csv(ROOT / args.out, rows)

    n = len(rows)
    before = sum(1 for p in preds if p["confidence"] != "high")
    after = sum(1 for r in rows if r["confidence"] != "high")
    covered = sum(per_rule.values())
    print(f"{n} transactions; memory answered {covered} with {len(rules)} rules")
    print(f"review queue: {before} -> {after}  ({before / n:.0%} -> {after / n:.0%} of all transactions)")
    for bucket in ("auto", "review"):
        ok, bad = agree[(bucket, True)], agree[(bucket, False)]
        if ok + bad:
            label = "LLM was confident (auto-filed)" if bucket == "auto" else "LLM sent to review"
            print(f"  {label}: LLM matched my answer {ok}/{ok + bad}")
    print("by rule:", ", ".join(f"{k}={v}" for k, v in per_rule.most_common()))
    # Safety check: a too-broad rule silently overrides correct answers, so list every case
    # where memory overrode a confident LLM answer for the user to confirm.
    over = [r for r in rows if r["source"].startswith("memory:") and r["llm_confidence"] == "high"
            and r["llm_category"] != r["category"]]
    if over:
        print(f"\nmemory overrode {len(over)} confident LLM answers; confirm each rule is not too broad:")
        for r in over:
            t = txns[r["txn_id"]]
            print(f"  {r['source'][7:]:14} {r['llm_category']:>13} -> {r['category']:<13} "
                  f"{t['amount']:>10}  {t['description'][:55]}")


if __name__ == "__main__":
    main()

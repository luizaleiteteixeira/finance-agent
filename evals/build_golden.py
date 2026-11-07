"""Turn my blind descriptor labels into per-transaction golden labels for the TEST world.

- My label is final wherever I gave one.
- "cant_tell" means the purpose is not visible in the text (processor codes, P2P without a note).
  In real life the user knows what they bought; here the generator's truth stands in for that
  memory, and the row is marked source=generator_memory so this is visible in every report.

Also reports how often my blind labels agree with the generator, overall and by difficulty.

    .venv/bin/python -m evals.build_golden
"""

import json
import sys
from collections import Counter, defaultdict

from agent.common import ROOT, canonical, read_csv, write_csv

DATA = ROOT / "data" / "synthetic_test"
LABELS = ROOT / "data" / "golden" / "labels_test.csv"
OUT = ROOT / "data" / "golden" / "golden_test.csv"


def main():
    if not LABELS.exists():
        sys.exit("No labels yet: run the review page first (python -m review.golden_review).")
    labels = {r["key"]: r["label"] for r in read_csv(LABELS)}
    truth = {r["txn_id"]: r for r in read_csv(DATA / "ground_truth.csv")}
    txns = read_csv(DATA / "transactions.csv")

    rows, missing = [], set()
    agree = defaultdict(lambda: [0, 0])
    disagreements = Counter()
    for t in txns:
        key = json.dumps([t["description"], t["memo"]])
        gen = {**truth[t["txn_id"]], "true_category": canonical(truth[t["txn_id"]]["true_category"])}
        if key not in labels:
            missing.add(t["description"])
            continue
        mine = labels[key]
        if mine == "cant_tell":
            golden, source = gen["true_category"], "generator_memory"
        else:
            golden, source = mine, "my_label"
            agree[gen["difficulty"]][0] += mine == gen["true_category"]
            agree[gen["difficulty"]][1] += 1
            if mine != gen["true_category"]:
                disagreements[(t["description"], gen["true_category"], mine)] += 1
        rows.append({"txn_id": t["txn_id"], "golden_category": golden, "source": source,
                     "difficulty": gen["difficulty"]})

    if missing:
        sys.exit(f"{len(missing)} descriptors still unlabeled, e.g. {sorted(missing)[:3]}")
    write_csv(OUT, rows)
    a_ok = sum(v[0] for v in agree.values())
    a_n = sum(v[1] for v in agree.values())
    print(f"golden labels for {len(rows)} transactions -> {OUT.relative_to(ROOT)}")
    print(f"sources: {dict(Counter(r['source'] for r in rows))}")
    print(f"my labels agree with the generator on {a_ok}/{a_n} transactions ({a_ok / max(a_n, 1):.1%})")
    for d, (ok, n) in sorted(agree.items()):
        print(f"  {d:12s} {ok}/{n}")
    for (desc, gen, mine), n in disagreements.most_common():
        print(f"  disagree x{n}: {desc!r} generator={gen} mine={mine}")


if __name__ == "__main__":
    main()

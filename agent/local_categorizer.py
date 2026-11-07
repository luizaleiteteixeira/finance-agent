"""E6 private mode: the same categorization prompt, run on a local model (Gemma via MLX), so no
transaction text leaves the computer. Compared with the cloud model on the held-out test world.

Runs with the MLX environment from my personal-wiki project (Python 3.12, mlx-vlm):
    HF_HUB_OFFLINE=1 ~/local-gemma/.venv/bin/python -m agent.local_categorizer \
        --data data/synthetic_test --run-id local-gemma-e4b-test
then score it like any other run:
    .venv/bin/python -m evals.eval_categorizer --data data/synthetic_test runs/local-gemma-e4b-test/predictions.csv

Each unique (account type, description, memo, direction) is asked once, in small batches,
and the answer is applied to every transaction that shares it.
"""

import argparse
import json
import os
import re
import sys
import time
import warnings
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from agent.common import category_ids, read_csv, write_csv  # noqa: E402
from agent.llm_categorizer import system_prompt  # noqa: E402

MODEL = os.environ.get("LOCAL_MODEL", "mlx-community/gemma-4-e4b-it-4bit")
BATCH = 8
FORMAT = """
Answer with JSON only, no prose, exactly in this shape:
{"items": [{"i": 0, "category": "<one id from the list>", "confidence": "high|medium|low"}, ...]}
One item per transaction, same i as in the input."""


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", type=Path, required=True)
    ap.add_argument("--run-id", required=True)
    ap.add_argument("--limit", type=int, default=0)
    args = ap.parse_args()

    warnings.filterwarnings("ignore")
    import mlx.core as mx
    from mlx_vlm import generate, load
    from mlx_vlm.prompt_utils import apply_chat_template

    data = ROOT / args.data
    acct = {a["account_id"]: a["type"] for a in read_csv(data / "accounts.csv")}
    txns = read_csv(data / "transactions.csv")
    key = lambda t: (acct[t["account_id"]], t["description"], t["memo"], float(t["amount"]) < 0)
    uniq = {}
    for t in txns:
        uniq.setdefault(key(t), t)
    items = list(uniq.items())[: args.limit or None]
    print(f"{len(txns)} transactions, {len(items)} unique to ask; model {MODEL}", flush=True)

    t0 = time.time()
    model, processor = load(MODEL)
    load_s = time.time() - t0
    valid = set(category_ids())
    answers, gen_s, out_tokens, bad = {}, 0.0, 0, 0
    sysmsg = system_prompt() + FORMAT
    for b in range(0, len(items), BATCH):
        batch = items[b:b + BATCH]
        lines = [{"i": i, "account_type": k[0], "description": k[1], "memo": k[2],
                  "amount": float(t["amount"]), "currency": t["currency"]} for i, (k, t) in enumerate(batch)]
        msgs = [{"role": "system", "content": sysmsg},
                {"role": "user", "content": "Transactions:\n" + "\n".join(json.dumps(x, ensure_ascii=False) for x in lines)}]
        prompt = apply_chat_template(processor, model.config, msgs)
        t1 = time.time()
        res = generate(model, processor, prompt, max_tokens=40 * len(batch) + 80, temperature=0.0, verbose=False)
        gen_s += time.time() - t1
        out_tokens += res.generation_tokens
        got = {}
        m = re.search(r"\{.*\}", res.text, re.S)
        try:
            for it in json.loads(m.group())["items"] if m else []:
                if isinstance(it.get("i"), int) and 0 <= it["i"] < len(batch) and it.get("category") in valid:
                    got[it["i"]] = it
        except (json.JSONDecodeError, KeyError, TypeError):
            pass
        for i, (k, _) in enumerate(batch):
            it = got.get(i)
            if it is None:
                bad += 1
                answers[k] = {"category": "", "confidence": "low", "reason": "local model gave no valid answer"}
            else:
                conf = it.get("confidence") if it.get("confidence") in ("high", "medium", "low") else "low"
                answers[k] = {"category": it["category"], "confidence": conf, "reason": ""}
        print(f"  {min(b + BATCH, len(items))}/{len(items)}  {gen_s:.0f}s generating", flush=True)

    rows = []
    for t in txns:
        a = answers.get(key(t), {"category": "", "confidence": "low", "reason": "not asked (--limit)"})
        rows.append({"txn_id": t["txn_id"], "category": a["category"], "confidence": a["confidence"],
                     "source": f"{MODEL.split('/')[-1]}/local", "reason": a["reason"]})
    out = ROOT / "runs" / args.run_id
    write_csv(out / "predictions.csv", rows)
    meta = {"model": MODEL, "unique_items": len(items), "transactions": len(txns), "batch": BATCH,
            "load_s": round(load_s, 1), "generate_s": round(gen_s, 1),
            "seconds_per_unique_item": round(gen_s / max(1, len(items)), 2),
            "output_tokens": out_tokens, "invalid_answers": bad,
            "peak_memory_gb": round(mx.get_peak_memory() / 1e9, 2), "cost_usd": 0.0,
            "offline": os.environ.get("HF_HUB_OFFLINE") == "1"}
    (out / "run_meta.json").write_text(json.dumps(meta, indent=2) + "\n")
    print(json.dumps(meta, indent=2))


if __name__ == "__main__":
    main()

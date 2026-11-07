"""One-off (2026-11-07): move my private files from order-based IDs (r00001...) to stable IDs.

Backs up data/private/{bofa,runs,decisions.json} first, re-imports the same statements with
stable IDs, maps old -> new by (account, date, description, memo, amount, occurrence), and
rewrites predictions, final.csv, raw.jsonl and decisions. Refuses to run twice.

    .venv/bin/python scripts/migrate_ids.py
"""

import json
import shutil
import subprocess
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from agent.common import read_csv, write_csv  # noqa: E402

P = ROOT / "data" / "private"
BACKUP = P / "backup_before_stable_ids"


def keyed(rows):
    seen, out = defaultdict(int), {}
    for r in rows:
        k = (r["account_id"], r["date"], r["description"], r["memo"], r["amount"])
        seen[k] += 1
        out[(*k, seen[k])] = r["txn_id"]
    return out


def main():
    old_tx = read_csv(P / "bofa" / "transactions.csv")
    if not old_tx[0]["txn_id"].startswith("r"):
        sys.exit("already migrated")
    if BACKUP.exists():
        sys.exit(f"{BACKUP} exists; refusing to overwrite a backup")
    BACKUP.mkdir()
    shutil.copytree(P / "bofa", BACKUP / "bofa")
    shutil.copytree(P / "runs", BACKUP / "runs")
    if (P / "decisions.json").exists():
        shutil.copy2(P / "decisions.json", BACKUP / "decisions.json")

    tmp = P / "bofa_new"
    subprocess.run([sys.executable, "-m", "agent.import_bofa", "--out", str(tmp)], cwd=ROOT, check=True,
                   capture_output=True)
    new_tx = read_csv(tmp / "transactions.csv")
    old_k, new_k = keyed(old_tx), keyed(new_tx)
    assert set(old_k) == set(new_k) and len(old_k) == len(old_tx) == len(new_tx), "re-import differs from the original"
    m = {old_k[k]: new_k[k] for k in old_k}

    run = P / "runs" / "llm-v1-bofa"
    for name in ("predictions.csv", "final.csv"):
        f = run / name
        if f.exists():
            rows = read_csv(f)
            write_csv(f, [{**r, "txn_id": m[r["txn_id"]]} for r in rows])
    raw = run / "raw.jsonl"
    if raw.exists():
        lines = [json.loads(l) for l in raw.read_text().splitlines() if l.strip()]
        raw.write_text("".join(json.dumps({**l, "txn_id": m[l["txn_id"]]}) + "\n" for l in lines))
    dec = P / "decisions.json"
    if dec.exists():
        d = json.loads(dec.read_text())
        dec.write_text(json.dumps({m[k]: v for k, v in d.items()}, indent=2, ensure_ascii=False) + "\n")
    for name in ("transactions.csv", "accounts.csv", "reconciliation.csv"):
        shutil.copy2(tmp / name, P / "bofa" / name)
    shutil.rmtree(tmp)
    print(f"migrated {len(m)} transactions; backup in {BACKUP.relative_to(ROOT)}")


if __name__ == "__main__":
    main()

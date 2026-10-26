"""Golden-label review: a small local web page where I label each unique transaction descriptor
in the TEST world, blind (no generator answer, no model answer shown).

Labels are saved after every click to data/golden/labels_test.csv, so I can stop and resume,
and any label can be re-opened and changed later.

    .venv/bin/python -m review.golden_review          # then open http://127.0.0.1:8765
"""

import csv
import json
import random
import sys
from collections import defaultdict
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from agent.common import categories, now, read_csv  # noqa: E402

DATA = ROOT / "data" / "synthetic_test"
OUT = ROOT / "data" / "golden" / "labels_test.csv"
FIELDS = ["key", "description", "memo", "label", "labeled_at"]
PAGE = Path(__file__).with_name("golden_review.html")
CANT_TELL = "cant_tell"


def items():
    """One item per unique (description, memo), with context but no answers."""
    accts = {a["account_id"]: a["type"] for a in read_csv(DATA / "accounts.csv")}
    groups = defaultdict(list)
    for t in read_csv(DATA / "transactions.csv"):
        groups[(t["description"], t["memo"])].append(t)
    out = []
    for (desc, memo), ts in groups.items():
        amounts = sorted(float(t["amount"]) for t in ts)
        out.append({
            "key": json.dumps([desc, memo]),
            "description": desc, "memo": memo, "count": len(ts),
            "amount_min": amounts[0], "amount_max": amounts[-1],
            "accounts": sorted({accts[t["account_id"]] for t in ts}),
            "first_date": min(t["date"] for t in ts), "last_date": max(t["date"] for t in ts),
        })
    random.Random(7).shuffle(out)   # fixed order, unrelated to category or difficulty
    return out


def load_labels():
    if not OUT.exists():
        return {}
    return {r["key"]: r for r in read_csv(OUT)}


def save_label(key, desc, memo, label):
    labels = load_labels()
    labels[key] = {"key": key, "description": desc, "memo": memo, "label": label, "labeled_at": now()}
    OUT.parent.mkdir(parents=True, exist_ok=True)
    tmp = OUT.with_suffix(".tmp")
    with tmp.open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS)
        w.writeheader()
        w.writerows(labels.values())
    tmp.replace(OUT)   # atomic: a crash never leaves a half-written file


class Handler(BaseHTTPRequestHandler):
    def _send(self, code, body, ctype="application/json"):
        data = body.encode() if isinstance(body, str) else body
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        if self.path == "/":
            self._send(200, PAGE.read_bytes(), "text/html; charset=utf-8")
        elif self.path == "/api/state":
            cats = [{"id": c["id"], "label": c["label"], "description": c["description"]} for c in categories()]
            labels = {k: v["label"] for k, v in load_labels().items()}
            self._send(200, json.dumps({"items": items(), "labels": labels, "categories": cats}))
        else:
            self._send(404, json.dumps({"error": "not found"}))

    def do_POST(self):
        if self.path != "/api/label":
            return self._send(404, json.dumps({"error": "not found"}))
        body = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))))
        valid = {c["id"] for c in categories()} | {CANT_TELL}
        known = {i["key"]: i for i in items()}
        if body.get("label") not in valid or body.get("key") not in known:
            return self._send(400, json.dumps({"error": "invalid key or label"}))
        it = known[body["key"]]
        save_label(it["key"], it["description"], it["memo"], body["label"])
        self._send(200, json.dumps({"ok": True}))

    def log_message(self, *args):
        pass


def main():
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 8765
    print(f"Golden review on http://127.0.0.1:{port}  (labels -> {OUT.relative_to(ROOT)})", flush=True)
    ThreadingHTTPServer(("127.0.0.1", port), Handler).serve_forever()


if __name__ == "__main__":
    main()

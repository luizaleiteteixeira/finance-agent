"""Smoke test: start the review app on a copy of the synthetic demo and call every endpoint.
No model calls (summary and ask are not POSTed). Writes go to a temporary copy."""

import json
import shutil
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path

from review.app import ROOT, Store, make_handler

PORT = 8797


class AppSmoke(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = Path(tempfile.mkdtemp())
        demo = cls.tmp / "demo"
        shutil.copytree(ROOT / "data" / "demo", demo)
        cfg = json.loads((demo / "demo.json").read_text())
        store = Store(demo, demo / "predictions.csv", demo / "memory.json", demo / "decisions.json", demo, cfg["today"])
        cls.srv = ThreadingHTTPServer(("127.0.0.1", PORT), make_handler(store, PORT))
        threading.Thread(target=cls.srv.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown()
        shutil.rmtree(cls.tmp)

    def call(self, path, body=None, host=f"127.0.0.1:{PORT}"):
        req = urllib.request.Request(f"http://127.0.0.1:{PORT}{path}", data=json.dumps(body).encode() if body is not None else None,
                                     headers={"Host": host, "Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req) as r:
                return r.status, json.loads(r.read() or b"{}") if path != "/" else r.read()
        except urllib.error.HTTPError as e:
            return e.code, json.loads(e.read())

    def test_gets(self):
        for p in ["/api/state", "/api/spending", "/api/spending?view=trip", "/api/goal", "/api/actions", "/api/summary"]:
            code, _ = self.call(p)
            self.assertEqual(code, 200, p)
        code, page = self.call("/")
        self.assertEqual(code, 200)

    def test_state_is_synthetic(self):
        _, s = self.call("/api/state")
        self.assertTrue(s["dataset_note"].startswith("Demo"))
        self.assertEqual(len(s["txns"]), 379)

    def test_decide_rule_trip_action_roundtrip(self):
        _, s = self.call("/api/state")
        t = s["txns"][0]
        code, d = self.call("/api/decide", {"txn_id": t["txn_id"], "category": "other"})
        self.assertEqual(code, 200)
        self.assertTrue(d["learned"]["rule"].startswith("auto_"))   # the answer became memory
        code, prev = self.call("/api/rule/preview", {"pattern": "^NETFLIX", "category": "subscriptions"})
        self.assertEqual(code, 200)
        self.assertEqual(self.call("/api/rule/save", {"pattern": "^NETFLIX", "category": "subscriptions"})[0], 200)
        _, s2 = self.call("/api/state")
        self.assertEqual(sorted(r["id"][:5] for r in s2["rules"]), ["auto_", "user_"])
        self.assertEqual(self.call("/api/undo", {"txn_id": t["txn_id"]})[0], 200)   # undo removes its rule
        _, s3 = self.call("/api/state")
        self.assertEqual([r["id"] for r in s3["rules"]], ["user_1"])
        self.assertEqual(self.call("/api/rule/delete", {"id": "user_1"})[0], 200)
        code, tr = self.call("/api/trip", {"cost": 1500, "month": "2026-12"})
        self.assertEqual(code, 200); self.assertIn("fits", tr)
        _, a = self.call("/api/actions")
        code, a2 = self.call("/api/action", {"id": a["top"][0]["id"], "status": "dismissed"})
        self.assertEqual(code, 200)
        self.assertNotIn(a["top"][0]["id"], [x["id"] for x in a2["top"]])

    def test_bad_inputs_rejected(self):
        self.assertEqual(self.call("/api/decide", {"txn_id": "nope", "category": "other"})[0], 400)
        self.assertEqual(self.call("/api/rule/preview", {"pattern": "(", "category": "other"})[0], 400)
        self.assertEqual(self.call("/api/trip", {"cost": -5, "month": "2026-12"})[0], 400)
        self.assertEqual(self.call("/api/trip", {"cost": 5, "month": "December"})[0], 400)
        self.assertEqual(self.call("/api/action", {"id": "x", "status": "maybe"})[0], 400)
        self.assertEqual(self.call("/api/ask", {"question": ""})[0], 400)
        self.assertEqual(self.call("/api/state", host="evil.example:80")[0], 403)


if __name__ == "__main__":
    unittest.main()

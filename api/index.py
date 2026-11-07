"""The online version of the app (Vercel Python function). Every path is routed here.

GET /           the page, with the public Supabase URL and publishable key injected
/api/*          the same JSON API as the local app (review.app.handle), for the signed-in user only

Each API request must carry the user's Supabase access token. It is checked with Supabase Auth, and
then every database read and write runs as that user, so Row Level Security keeps users apart.
There is no service key here. Data is the synthetic demo persona; no real bank data is deployed.
"""

import json
import os
import sys
from http.server import BaseHTTPRequestHandler
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
os.environ.setdefault("FINANCE_LEDGER", "/tmp/ledger.jsonl")

from cloud.store import ASKS_PER_DAY, AuthError, CloudStore, Supabase  # noqa: E402
from review.app import PAGE, handle  # noqa: E402

URL = os.environ.get("SUPABASE_URL", "")
KEY = os.environ.get("SUPABASE_PUBLISHABLE_KEY", "")
NOTE = ("Demo with synthetic data (a made-up analyst, ~$95k). Nothing here is real. "
        "Your approvals, rules and questions are saved to your account only.")
UMD = "https://cdn.jsdelivr.net/npm/@supabase/supabase-js@2.45.4/dist/umd/supabase.min.js"


def page():
    examples = [r["q"] for r in json.loads((ROOT / "evals" / "results" / "agent_eval.json").read_text())["results"]]
    cfg = {"url": URL, "key": KEY, "examples": examples, "live": bool(os.environ.get("OPENAI_API_KEY")),
           "perDay": ASKS_PER_DAY}
    blob = json.dumps(cfg, ensure_ascii=False).replace("</", "<\\/")
    html = PAGE.read_text()
    marker = "<script>\nconst TABS"
    assert marker in html
    return html.replace(marker, f'<script src="{UMD}"></script>\n<script>window.CLOUD = {blob};</script>\n{marker}', 1)


class handler(BaseHTTPRequestHandler):
    def _send(self, code, body, ctype="application/json"):
        data = body.encode() if isinstance(body, str) else body
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.end_headers()
        self.wfile.write(data)

    def _json(self, code, obj):
        self._send(code, json.dumps(obj, ensure_ascii=False))

    def _api(self, method):
        auth = self.headers.get("Authorization", "")
        if not auth.startswith("Bearer ") or len(auth) > 4096:
            return self._json(401, {"error": "Sign in to continue."})
        body = None
        if method == "POST":
            n = int(self.headers.get("Content-Length") or 0)
            if n > 20000:
                return self._json(413, {"error": "request too large"})
            try:
                body = json.loads(self.rfile.read(n) or b"{}")
            except json.JSONDecodeError:
                return self._json(400, {"error": "bad json"})
        try:
            store = CloudStore.for_user(Supabase(URL, KEY, auth[7:].strip()))
            self._json(*handle(store, method, self.path, body, NOTE))
        except AuthError as e:
            self._json(401, {"error": str(e)})
        except ValueError as e:
            self._json(400, {"error": str(e)})
        except Exception as e:  # never leak internals
            print(f"error on {method} {self.path}: {type(e).__name__}: {e}", flush=True)
            self._json(500, {"error": "Something went wrong. Please try again."})

    def do_GET(self):
        if self.path.startswith("/api/"):
            return self._api("GET")
        if self.path.split("?")[0] in ("/", "/index.html"):
            return self._send(200, page(), "text/html; charset=utf-8")
        self._json(404, {"error": "not found"})

    def do_POST(self):
        if self.path.startswith("/api/"):
            return self._api("POST")
        self._json(404, {"error": "not found"})

    def log_message(self, *args):
        pass

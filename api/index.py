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

from cloud.store import ASKS_PER_DAY, AuthError, CloudStore, GuestStore, Supabase  # noqa: E402
from cloud.upload import MAX_BYTES, UPLOADS_PER_DAY, delete_all, delete_import, statements, upload  # noqa: E402
from review.app import PAGE, handle  # noqa: E402

RECEIPTS_PAGE = ROOT / "review" / "receipts.html"

URL = os.environ.get("SUPABASE_URL", "")
KEY = os.environ.get("SUPABASE_PUBLISHABLE_KEY", "")
NOTES = {
    "guest": "Demo with synthetic data (a made-up analyst, ~$95k). Nothing here is real. "
             "Create a free account to save your reviews or analyze your own statements.",
    "demo": "Demo with synthetic data (a made-up analyst, ~$95k). Your approvals and rules are saved to your account only.",
    "mine": "Your own statements. Only you can see them: the database refuses everyone else (Row Level Security).",
}
UMD = "https://cdn.jsdelivr.net/npm/@supabase/supabase-js@2.45.4/dist/umd/supabase.min.js"
UMD_SRI = "sha384-GFr3yTh5lJznCbZfpTtXnwboFsxqtTQoeTZCRHhE0579KrRmlCzen5AA8ohaB5ug"
# Scripts only from this site and the pinned CDN file; data only to this site and Supabase; no framing.
CSP = ("default-src 'self'; script-src 'self' 'unsafe-inline' https://cdn.jsdelivr.net; "
       "style-src 'self' 'unsafe-inline'; img-src 'self' data: blob:; "
       "connect-src 'self' https://*.supabase.co; frame-ancestors 'none'; base-uri 'none'; form-action 'self'")


def keepalive():
    """One tiny database call (it returns only the time), so the free Supabase project is never idle 7 days."""
    import urllib.request
    try:
        req = urllib.request.Request(URL.rstrip("/") + "/rest/v1/rpc/keepalive", method="POST", data=b"{}",
                                     headers={"apikey": KEY, "Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=15) as r:
            return 200, {"ok": True, "database_time": json.loads(r.read() or b"null")}
    except Exception as e:   # never leak details
        print(f"keepalive failed: {type(e).__name__}", flush=True)
        return 503, {"ok": False}


def cloud_script(cfg):
    blob = json.dumps(cfg, ensure_ascii=False).replace("</", "<\\/")
    return f'<script src="{UMD}" integrity="{UMD_SRI}" crossorigin="anonymous"></script>\n<script>window.CLOUD = {blob};</script>\n'


def receipts_page():
    html = RECEIPTS_PAGE.read_text()
    marker = "<!--CLOUD-->"
    assert marker in html
    return html.replace(marker, cloud_script({"url": URL, "key": KEY, "live": bool(os.environ.get("OPENAI_API_KEY"))}), 1)


def page():
    examples = [r["q"] for r in json.loads((ROOT / "evals" / "results" / "agent_eval.json").read_text())["results"]]
    cfg = {"url": URL, "key": KEY, "examples": examples, "live": bool(os.environ.get("OPENAI_API_KEY")),
           "perDay": ASKS_PER_DAY, "uploadsPerDay": UPLOADS_PER_DAY}
    blob = json.dumps(cfg, ensure_ascii=False).replace("</", "<\\/")
    html = PAGE.read_text()
    marker = "<script>\nconst TABS"
    assert marker in html
    return html.replace(marker, f'<script src="{UMD}" integrity="{UMD_SRI}" crossorigin="anonymous"></script>\n<script>window.CLOUD = {blob};</script>\n{marker}', 1)


class handler(BaseHTTPRequestHandler):
    def _send(self, code, body, ctype="application/json"):
        data = body.encode() if isinstance(body, str) else body
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Content-Security-Policy", CSP)
        self.send_header("X-Frame-Options", "DENY")
        self.end_headers()
        self.wfile.write(data)

    def _json(self, code, obj):
        self._send(code, json.dumps(obj, ensure_ascii=False))

    def _api(self, method):
        auth = self.headers.get("Authorization", "")
        if len(auth) > 4096:
            return self._json(401, {"error": "Sign in to continue."})
        token = auth[7:].strip() if auth.startswith("Bearer ") else ""
        n = int(self.headers.get("Content-Length") or 0)
        if n > MAX_BYTES + 1024:
            return self._json(413, {"error": "Upload a file up to 4 MB."})
        raw = self.rfile.read(n) if n else b""
        path = self.path
        try:
            if path.startswith("/api/receipts"):   # notas fiscais: a page of their own (cloud/receipts.py)
                from cloud import receipts as rc
                if not token:
                    if path == "/api/receipts" and method == "GET":
                        return self._json(200, rc.demo())
                    raise AuthError("Create a free account (or sign in) to read your own receipts.")
                db = Supabase(URL, KEY, token)
                uid = db.user_id()
                if path == "/api/receipts" and method == "GET":
                    return self._json(200, rc.listing(db))
                if path == "/api/receipts/upload" and method == "POST":
                    return self._json(200, rc.add(db, uid, raw, self.headers.get("X-Image-Type", "")))
                if path == "/api/receipts/group" and method == "POST":
                    return self._json(200, rc.set_group(db, uid, json.loads(raw or b"{}") or {}))
                if path == "/api/receipts/update" and method == "POST":
                    return self._json(200, rc.update(db, uid, json.loads(raw or b"{}") or {}))
                if path == "/api/receipts/delete" and method == "POST":
                    rc.delete(db, str((json.loads(raw or b"{}") or {}).get("id", ""))[:40])
                    return self._json(200, {"ok": True})
                return self._json(404, {"error": "not found"})
            if not token:   # visitors: the synthetic persona, read-only
                if path.startswith("/api/my/"):
                    raise AuthError("Sign in to upload your statements.")
                body = json.loads(raw or b"{}") if method == "POST" else None
                return self._json(*handle(GuestStore.create(), method, path, body, NOTES["guest"]))
            db = Supabase(URL, KEY, token)
            dataset = self.headers.get("X-Dataset", "demo")
            if path == "/api/my/upload" and method == "POST":
                uid = db.user_id()
                from urllib.parse import unquote
                return self._json(200, upload(db, uid, raw, self.headers.get("X-Filename", "statement.pdf"),
                                              self.headers.get("X-Account-Type"),
                                              unquote(self.headers.get("X-Account-Name", ""))[:120],
                                              self.headers.get("X-Account-Currency", "USD")[:3]))
            if path == "/api/my/import/delete" and method == "POST":
                db.user_id()
                b = json.loads(raw or b"{}") or {}
                delete_import(db, str(b.get("account_id", ""))[:40], str(b.get("period", ""))[:40])
                return self._json(200, {"ok": True})
            if path == "/api/my/statements":
                db.user_id()
                from cloud.upload import accounts
                return self._json(200, {"statements": statements(db), "accounts": accounts(db)})
            if path == "/api/my/delete" and method == "POST":
                db.user_id()
                delete_all(db)
                return self._json(200, {"ok": True})
            if path == "/api/my/recategorize" and method == "POST":
                from cloud.upload import recategorize
                return self._json(200, recategorize(db, db.user_id()))
            if path == "/api/my/start-over" and method == "POST":
                from cloud.upload import recategorize
                r = recategorize(db, db.user_id(), examples=False)   # fresh AI answers, without my old answers as examples
                return self._json(200, {**r, **CloudStore.for_user(db, "mine").start_over()})
            if path == "/api/my/bring-back" and method == "POST":
                return self._json(200, CloudStore.for_user(db, "mine").bring_back())
            if path == "/api/my/rubric/suggest" and method == "POST":
                return self._json(200, {"suggestions": CloudStore.for_user(db, "mine").suggest_rules()})
            if path == "/api/my/rubric":
                from agent.rubric import questions
                mine = CloudStore.for_user(db, "mine")
                if method == "POST":
                    b = json.loads(raw or b"{}") or {}
                    custom = b.get("custom")
                    mine.save_rubric(b.get("answers", {k: v for k, v in mine.rubric().items() if k != "custom"}),
                                     custom if isinstance(custom, list) else None)
                r = mine.rubric()
                return self._json(200, {"questions": questions(), "answers": {k: v for k, v in r.items() if k != "custom"},
                                        "custom": r.get("custom", []),
                                        "set_aside_at": (mine.memory().get("set_aside") or {}).get("at")})
            store = CloudStore.for_user(db, dataset)
            body = json.loads(raw or b"{}") if method == "POST" else None
            if path == "/api/my/plan" and method == "POST":
                vals = [float(body.get(k)) for k in ("inflow", "checking_min", "savings_min")]
                if not all(0 <= v < 1e7 for v in vals) or dataset != "mine":
                    raise ValueError("Numbers between 0 and 10,000,000, for your own statements.")
                store.save_plan(*vals)
                return self._json(200, {"ok": True})
            if dataset == "mine" and not store.txns and path != "/api/state":
                return self._json(409, {"error": "Upload a statement first."})
            self._json(*handle(store, method, path, body, NOTES[dataset]))
        except AuthError as e:
            self._json(401, {"error": str(e)})
        except json.JSONDecodeError:
            self._json(400, {"error": "bad request"})
        except ValueError as e:   # our own messages for the user (limits, refused statements, bad input)
            self._json(400, {"error": str(e) or "bad request"})
        except Exception as e:  # never leak internals, and never log user data: type and route only
            print(f"error on {method} {path.split('?')[0]}: {type(e).__name__}", flush=True)
            self._json(500, {"error": "Something went wrong. Please try again."})

    def do_GET(self):
        if self.path.split("?")[0] == "/api/keepalive":   # daily Vercel cron: keeps the free database awake
            return self._json(*keepalive())
        if self.path.startswith("/api/"):
            return self._api("GET")
        if self.path.split("?")[0] in ("/", "/index.html"):
            return self._send(200, page(), "text/html; charset=utf-8")
        if self.path.split("?")[0] in ("/receipts", "/receipts/"):
            return self._send(200, receipts_page(), "text/html; charset=utf-8")
        # On Vercel, public/ is served statically; this is for running the function locally.
        rel = self.path.split("?")[0].lstrip("/")
        rel = "story/index.html" if rel in ("story", "story/") else rel
        f = (ROOT / "public" / rel).resolve()
        if rel.startswith(("story/", "samples/")) and f.is_file() and (ROOT / "public") in f.parents:
            ctype = {".jpg": "image/jpeg", ".png": "image/png", ".csv": "text/csv; charset=utf-8"}.get(f.suffix, "text/html; charset=utf-8")
            return self._send(200, f.read_bytes(), ctype)
        self._json(404, {"error": "not found"})

    def do_POST(self):
        if self.path.startswith("/api/"):
            return self._api("POST")
        self._json(404, {"error": "not found"})

    def log_message(self, *args):
        pass

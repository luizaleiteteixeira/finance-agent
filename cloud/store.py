"""The online version's per-user storage: Supabase Postgres, reached as the signed-in user.

Everyone starts from the same synthetic persona (data/demo, bundled read-only). What a person
does is theirs alone and is stored in Postgres with Row Level Security (cloud/schema.sql):
decisions, memory rules, next-action choices, and questions asked.

This module never holds a privileged key. Every request carries the user's own access token, which
is checked with Supabase Auth and then forwarded to the Data API (PostgREST), so Postgres applies
the RLS policies as that user.
"""

import copy
import json
import os
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone

from agent.common import ROOT, now
from agent.explain import numbers_in
from agent.memory import compile_rules
from review.app import Store

DEMO = ROOT / "data" / "demo"
ASKS_PER_DAY = 10


class AuthError(Exception):
    pass


class Supabase:
    """A tiny Supabase client bound to one user's access token."""

    def __init__(self, url, key, token):
        self.url, self.key, self.token = url.rstrip("/"), key, token

    def _call(self, method, path, body=None, headers=None):
        req = urllib.request.Request(
            self.url + path, method=method,
            data=None if body is None else json.dumps(body).encode(),
            headers={"apikey": self.key, "Authorization": f"Bearer {self.token}",
                     "Content-Type": "application/json", **(headers or {})})
        try:
            with urllib.request.urlopen(req, timeout=10) as r:
                raw = r.read()
        except urllib.error.HTTPError as e:
            if e.code in (401, 403):
                raise AuthError("Your session has expired. Please sign in again.") from None
            raise RuntimeError(f"database error {e.code}") from None
        return json.loads(raw) if raw else None

    def user_id(self):
        """Ask Supabase Auth who this token belongs to; it rejects expired or forged tokens."""
        u = self._call("GET", "/auth/v1/user")
        if not u or not u.get("id"):
            raise AuthError("Sign in to continue.")
        return u["id"]

    def select(self, table, query=""):
        return self._call("GET", f"/rest/v1/{table}?{query}")

    def upsert(self, table, row, on_conflict):
        self._call("POST", f"/rest/v1/{table}?on_conflict={on_conflict}", [row],
                   {"Prefer": "resolution=merge-duplicates,return=minimal"})

    def insert(self, table, row):
        self._call("POST", f"/rest/v1/{table}", [row], {"Prefer": "return=minimal"})

    def delete(self, table, query):
        self._call("DELETE", f"/rest/v1/{table}?{query}", headers={"Prefer": "return=minimal"})


_BASE = None


def base_store():
    """The shared synthetic persona, loaded once per server instance."""
    global _BASE
    if _BASE is None:
        cfg = json.loads((DEMO / "demo.json").read_text())
        _BASE = Store(DEMO, DEMO / "predictions.csv", DEMO / "memory.json", DEMO / "decisions.json", DEMO,
                      cfg["today"])
    return _BASE


class CloudStore(Store):
    """The same Store, with the user's own state read from and written to Postgres."""

    @classmethod
    def for_user(cls, db):
        st = copy.copy(base_store())
        st.__class__ = cls
        st.db, st.uid = db, db.user_id()
        rows = db.select("user_state", "select=memory,actions")
        if rows:
            st._memory, st._actions = rows[0]["memory"], rows[0]["actions"]
        else:   # first visit: start from the persona's starting memory
            st._memory, st._actions = json.loads((DEMO / "memory.json").read_text()), {}
        st._decisions = {d["txn_id"]: {"category": d["category"], "decided_at": d["decided_at"]}
                         for d in db.select("decisions", "select=txn_id,category,decided_at")}
        return st

    def _save_state(self):
        self.db.upsert("user_state", {"user_id": self.uid, "memory": self._memory, "actions": self._actions,
                                      "updated_at": now()}, "user_id")

    def memory(self):
        return copy.deepcopy(self._memory)

    def rules(self):
        return compile_rules(self._memory["rules"])

    def save_memory(self, mem):
        self._memory = mem
        self._save_state()

    def action_state(self):
        return dict(self._actions)

    def save_action_state(self, state):
        self._actions = state
        self._save_state()

    def decisions(self):
        return dict(self._decisions)

    def decide(self, txn_id, category):
        self.db.upsert("decisions", {"user_id": self.uid, "txn_id": txn_id, "category": category,
                                     "decided_at": now()}, "user_id,txn_id")
        self._decisions[txn_id] = {"category": category, "decided_at": now()}

    def undo(self, txn_id):
        self.db.delete("decisions", "txn_id=eq." + urllib.parse.quote(txn_id))
        self._decisions.pop(txn_id, None)

    def summary(self):
        # Regenerating the summary needs the model; the online demo shows the recorded one.
        return self.last_summary() or {}

    def ask(self, question):
        recorded = {r["q"].strip().lower(): r for r in
                    json.loads((ROOT / "evals" / "results" / "agent_eval.json").read_text())["results"]}
        r = recorded.get(question.strip().lower())
        live = r is None and bool(os.environ.get("OPENAI_API_KEY"))
        if r is None and not live:
            raise ValueError("Live questions are off in this online demo. Pick one of the recorded questions.")
        if live:
            since = (datetime.now(timezone.utc) - timedelta(days=1)).isoformat()
            used = self.db.select("ask_log", "select=id&live=is.true&asked_at=gte." + urllib.parse.quote(since))
            if len(used) >= ASKS_PER_DAY:
                raise ValueError(f"You have used your {ASKS_PER_DAY} live questions for today. "
                                 "The recorded questions still work.")
        self.db.insert("ask_log", {"user_id": self.uid, "question": question, "live": live})
        if not live:
            return {"question": r["q"], "answer": r["answer"], "recorded": True,
                    "tool_calls": [{"tool": t, "args": {}} for t in r["tools"]],
                    "check": {"ok": r["faithful"], "numbers": len(numbers_in(r["answer"])), "unverified": r["unverified"], "advice": r["advice_flags"]},
                    "steps": r["steps"], "cost_usd": r["cost_usd"]}
        from agent.agent import ask
        from agent.llm_categorizer import client
        return ask(question, self, client(), today=self.today(), run_id="agent-online")

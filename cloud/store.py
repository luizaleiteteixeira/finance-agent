"""The online version's storage: Supabase Postgres, always reached as the signed-in user.

Three ways to use the online app:
  - guest: anyone, no account. The shared synthetic persona (data/demo), read-only.
  - demo:  signed in, same persona; your approvals, rules and action choices are saved.
  - mine:  signed in, your own uploaded Bank of America statements.

Everything a signed-in person does lives in tables with Row Level Security (cloud/schema.sql,
cloud/schema_v2.sql). This module never holds a privileged key: each request carries the user's own
access token, Supabase Auth checks it, and every query runs as that user, so Postgres itself keeps
users apart.
"""

import copy
import json
import os
import urllib.error
import urllib.parse
import urllib.request
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal

from agent.common import ROOT, canonical, categories, now
from agent.explain import numbers_in
from agent.import_bofa import ACCOUNTS
from agent.memory import compile_rules
from agent.tools import coverage
from review.app import Store

DEMO = ROOT / "data" / "demo"
ASKS_PER_DAY = 10
DATASETS = ("demo", "mine")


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
            with urllib.request.urlopen(req, timeout=15) as r:
                raw = r.read()
        except urllib.error.HTTPError as e:
            if e.code in (401, 403):
                raise AuthError("Your session has expired. Please sign in again.") from None
            # The body can quote the rejected row (transaction text), so it is never logged.
            raise RuntimeError(f"database error {e.code} on {method} {path.split('?')[0]}") from None
        return json.loads(raw) if raw else None

    def user_id(self):
        """Ask Supabase Auth who this token belongs to; it rejects expired or forged tokens."""
        u = self._call("GET", "/auth/v1/user")
        if not u or not u.get("id"):
            raise AuthError("Sign in to continue.")
        return u["id"]

    def select(self, table, query=""):
        return self._call("GET", f"/rest/v1/{table}?{query}")

    def upsert(self, table, rows, on_conflict, ignore=False):
        rows = rows if isinstance(rows, list) else [rows]
        how = "ignore-duplicates" if ignore else "merge-duplicates"
        self._call("POST", f"/rest/v1/{table}?on_conflict={on_conflict}", rows,
                   {"Prefer": f"resolution={how},return=minimal"})

    def insert(self, table, rows):
        self._call("POST", f"/rest/v1/{table}", rows if isinstance(rows, list) else [rows],
                   {"Prefer": "return=minimal"})

    def delete(self, table, query):
        self._call("DELETE", f"/rest/v1/{table}?{query}", headers={"Prefer": "return=minimal"})

    def update(self, table, query, values):
        self._call("PATCH", f"/rest/v1/{table}?{query}", values, {"Prefer": "return=minimal"})

    def rpc(self, fn):
        return self._call("POST", f"/rest/v1/rpc/{fn}", {})


def q(v):
    return urllib.parse.quote(str(v), safe="")


_BASE = None


def base_store():
    """The shared synthetic persona, loaded once per server instance."""
    global _BASE
    if _BASE is None:
        cfg = json.loads((DEMO / "demo.json").read_text())
        _BASE = Store(DEMO, DEMO / "predictions.csv", DEMO / "memory.json", DEMO / "decisions.json", DEMO,
                      cfg["today"])
    return _BASE


def recorded_answers():
    return {r["q"].strip().lower(): r for r in
            json.loads((ROOT / "evals" / "results" / "agent_eval.json").read_text())["results"]}


def replay(r):
    return {"question": r["q"], "answer": r["answer"], "recorded": True,
            "tool_calls": [{"tool": t, "args": {}} for t in r["tools"]],
            "check": {"ok": r["faithful"], "numbers": len(numbers_in(r["answer"])),
                      "unverified": r["unverified"], "advice": r["advice_flags"]},
            "steps": r["steps"], "cost_usd": r["cost_usd"]}


class GuestStore(Store):
    """The demo persona for visitors without an account: everything can be viewed, nothing saved."""

    NEEDS_ACCOUNT = "Create a free account (top right) to save approvals and rules, or to upload your own statements."

    @classmethod
    def create(cls):
        from agent.explain import CURRENCY
        CURRENCY.set("$")
        st = copy.copy(base_store())
        st.__class__ = cls
        return st

    def decide(self, *a):
        raise AuthError(self.NEEDS_ACCOUNT)

    undo = save_memory = save_action_state = save_decision = save_decisions = remove_decision = decide

    def summary(self):
        return self.last_summary() or {}

    def ask(self, question):
        r = recorded_answers().get(question.strip().lower())
        if r is None:
            raise ValueError("Without an account, the Ask tab replays the recorded questions below.")
        return replay(r)

    def ask_chart(self, request):
        raise AuthError("Create a free account (top right) to ask for your own charts.")


class CloudStore(Store):
    """The same Store, with one signed-in user's state read from and written to Postgres."""

    @classmethod
    def for_user(cls, db, dataset="demo"):
        if dataset not in DATASETS:
            raise ValueError("unknown dataset")
        uid = db.user_id()
        if dataset == "demo":
            st = copy.copy(base_store())
            st.__class__ = cls
        else:
            st = cls.__new__(cls)
            st._load_mine(db)
        st.db, st.uid, st.dataset = db, uid, dataset
        rows = db.select("user_state", f"select=memory,actions,plan,rubric,currency&dataset=eq.{dataset}")
        st.currency = (rows[0].get("currency") if rows else None) or "USD" if dataset == "mine" else "USD"
        from agent.explain import CURRENCY
        from agent.fx import SYMBOL
        CURRENCY.set(SYMBOL.get(st.currency, "$"))
        if rows:
            st._memory, st._actions, st._plan = rows[0]["memory"], rows[0].get("actions") or {}, rows[0].get("plan")
            st._rubric = rows[0].get("rubric")
        else:   # first visit: the demo starts from the persona's memory, "mine" from nothing
            st._memory = json.loads((DEMO / "memory.json").read_text()) if dataset == "demo" else {"rules": []}
            st._actions, st._plan, st._rubric = {}, None, None
        st._decisions = {d["txn_id"]: {"category": d["category"], "decided_at": d["decided_at"]}
                         for d in db.select("decisions", f"select=txn_id,category,decided_at&dataset=eq.{dataset}")}
        return st

    def _load_mine(self, db):
        """Build the Store's inputs from this user's uploaded statements."""
        self.home, self._today, self.data = DEMO, None, None
        self.cat_ids = {c["id"] for c in categories()}
        self.accounts = {v[0]: {"account_id": v[0], "name": v[1], "type": v[2]} for v in ACCOUNTS.values()}
        for a in db.select("my_accounts", "select=account_id,name,type"):
            self.accounts[a["account_id"]] = {"account_id": a["account_id"], "name": a["name"], "type": a["type"]}
        money = lambda v: f"{Decimal(str(v)).quantize(Decimal('0.01'))}"
        rows = db.select("my_transactions", "select=*&order=date.asc,txn_id.asc&limit=20000")
        self.txns = [{"txn_id": r["txn_id"], "user": "me", "account_id": r["account_id"], "date": r["date"],
                      "description": r["description"], "memo": r["memo"], "amount": money(r["amount"]),
                      "currency": r.get("orig_currency") or "USD", "source": r["source"],
                      "orig": (r.get("orig_amount"), r.get("orig_currency"), r.get("fx_rate"))} for r in rows]
        for t in self.txns:
            t["memo"] = self._orig_note(t)
        self.preds = {r["txn_id"]: {"txn_id": r["txn_id"], "category": canonical(r["category"]) if r["category"] else "",
                                    "confidence": r["confidence"], "reason": r["reason"]} for r in rows}
        self._rec = [{"kind": s["kind"], "account": s.get("account_id") or s["kind"], "period": s["period"],
                      "begin": money(s["begin_amount"]), "end": money(s["end_amount"]), "sum": money(s["sum_amount"]),
                      "n": s["n"], "ok": "True", "source": s["source"],
                      "has_balance": s.get("format", "bofa_pdf") != "csv"}
                     for s in db.select("my_statements", "select=*&order=uploaded_at.asc")]
        self._rec.sort(key=lambda r: r["period"].replace("closing ", "").split("..")[-1])
        self.coverage = coverage(self._rec) if self._rec else (None, None)

    @staticmethod
    def _orig_note(t):
        """A converted transaction shows its original amount and the rate used, after its memo."""
        amount, cur, rate = t.pop("orig", (None, None, None))
        if not cur or amount is None:
            return t["memo"]
        from agent.fx import SYMBOL
        a = float(amount)
        orig = ("-" if a < 0 else "") + SYMBOL.get(cur, cur + " ") + f"{abs(a):,.2f}"
        note = f"{orig} at {float(rate):.4f} {'BRL per USD' if rate else ''}".strip()
        return f"{t['memo']} · {note}" if t["memo"] else note

    # --- storage hooks -------------------------------------------------------------------------
    def _save_state(self):
        self.db.upsert("user_state", {"user_id": self.uid, "dataset": self.dataset, "memory": self._memory,
                                      "actions": self._actions, "plan": self._plan, "rubric": self._rubric,
                                      "updated_at": now()},
                       "user_id,dataset")

    def reconciliation(self):
        return self._rec if self.dataset == "mine" else super().reconciliation()

    def plan(self):
        if self.dataset == "demo":
            return super().plan()
        if self._plan:
            return self._plan
        return {"floors": {"bofa_checking": 0, "bofa_savings": 0}, "monthly_inflow_estimate": self._avg_income(),
                "inflow_note": "average income in your statements (set your own in My statements)"}

    def _avg_income(self):
        start, end = self.coverage
        if not start:
            return 0
        months = {t["date"][:7] for t in self.txns if start.isoformat() <= t["date"] <= end.isoformat()}
        inc = sum(float(t["amount"]) for t in self.resolve() if t["category"] == "income"
                  and start.isoformat() <= t["date"] <= end.isoformat())
        return round(inc / max(1, len(months)), 2)

    def rubric(self):
        return self._rubric or {}

    def save_rubric(self, answers, custom=None):
        from agent.rubric import clean, clean_custom
        keep = (self._rubric or {}).get("custom", [])
        self._rubric = {**clean(answers), "custom": clean_custom(keep if custom is None else custom)}
        if self._rubric.get("marketplace") == "own":
            self.custom_category("Marketplace")   # the category the answer asks for
        self._save_state()
        return self._rubric

    def suggest_rules(self):
        """AI-proposed rules of thumb from my overrides, each checked by code against my decisions."""
        if not os.environ.get("OPENAI_API_KEY"):
            raise ValueError("AI suggestions are not switched on.")
        check_budget(self.db)
        from agent.llm_categorizer import client
        from agent.rubric import suggest
        props, cost = suggest(self.resolve(), self._rubric or {}, client())
        self.db.insert("usage", {"user_id": self.uid, "kind": "ask", "cost_usd": round(cost, 6)})
        return props

    def save_plan(self, inflow, checking_min, savings_min):
        self._plan = {"floors": {"bofa_checking": checking_min, "bofa_savings": savings_min},
                      "monthly_inflow_estimate": inflow, "inflow_note": "set by you"}
        self._save_state()

    def extra_balances(self):
        return super().extra_balances() if self.dataset == "demo" else []

    def today(self):
        return super().today() if self.dataset == "demo" else date.today().isoformat()

    def memory(self):
        return copy.deepcopy(self._memory)

    def rules(self):
        return compile_rules(self._memory["rules"], extra=[c["id"] for c in self._memory.get("custom_categories", [])])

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

    def save_decision(self, txn_id, category):
        self.db.upsert("decisions", {"user_id": self.uid, "dataset": self.dataset, "txn_id": txn_id,
                                     "category": category, "decided_at": now()}, "user_id,dataset,txn_id")
        self._decisions[txn_id] = {"category": category, "decided_at": now()}

    def save_decisions(self, txn_ids, category):
        if not txn_ids:
            return
        at = now()
        self.db.upsert("decisions", [{"user_id": self.uid, "dataset": self.dataset, "txn_id": t, "category": category,
                                      "decided_at": at} for t in txn_ids], "user_id,dataset,txn_id")
        for t in txn_ids:
            self._decisions[t] = {"category": category, "decided_at": at}

    def remove_decision(self, txn_id):
        self.db.delete("decisions", f"dataset=eq.{self.dataset}&txn_id=eq.{q(txn_id)}")
        self._decisions.pop(txn_id, None)

    def remove_decisions(self, txn_ids):
        ids = sorted(txn_ids)
        for i in range(0, len(ids), 100):   # one request per 100 answers
            self.db.delete("decisions", f"dataset=eq.{self.dataset}&txn_id=in.({','.join(q(t) for t in ids[i:i + 100])})")
        for t in ids:
            self._decisions.pop(t, None)

    # --- Start my review over --------------------------------------------------------------------
    # After a period of testing, a person wants to keep their statements but review them again with what
    # they know now. Their answers, learned rules and trust are set aside (not deleted) and can be brought back.
    def start_over(self):
        mem = self.memory()
        mem["set_aside"] = {"at": now(), "decisions": self.decisions(), "rules": mem.get("rules", []),
                            "trust": mem.get("trust", {})}
        mem["rules"], mem["trust"] = [], {}
        self.save_memory(mem)
        self.db.delete("decisions", f"dataset=eq.{self.dataset}&txn_id=not.is.null")
        n = len(self._decisions)
        self._decisions = {}
        return {"set_aside": n}

    def bring_back(self):
        mem = self.memory()
        old = mem.pop("set_aside", None)
        if not old:
            raise ValueError("Nothing was set aside.")
        mem["rules"] = old["rules"] + [r for r in mem.get("rules", []) if r["id"] not in {x["id"] for x in old["rules"]}]
        mem["trust"] = {**old.get("trust", {}), **mem.get("trust", {})}
        self.save_memory(mem)
        mine = self.decisions()   # answers given since starting over win over the old ones
        back = {k: v for k, v in old["decisions"].items() if k not in mine}
        for cat in {v["category"] for v in back.values()}:
            self.save_decisions([k for k, v in back.items() if v["category"] == cat], cat)
        return {"brought_back": len(back)}

    # --- AI features ---------------------------------------------------------------------------
    CHARTS_PER_DAY = 20

    def chart_allowed(self):
        since = (datetime.now(timezone.utc) - timedelta(days=1)).isoformat()
        if len(self.db.select("usage", "select=id&kind=eq.ask&at=gte." + q(since))) >= self.CHARTS_PER_DAY:
            raise ValueError("You have reached today's limit of AI requests; please try again tomorrow.")
        check_budget(self.db)

    def model_cost(self, cost):
        self.db.insert("usage", {"user_id": self.uid, "kind": "ask", "cost_usd": round(cost, 6)})
    def last_summary(self):
        return super().last_summary() if self.dataset == "demo" else None

    def summary(self):
        if self.dataset == "demo" or not os.environ.get("OPENAI_API_KEY"):
            return self.last_summary() or {}
        check_budget(self.db)
        from agent.explain import summarize
        from agent.llm_categorizer import client
        facts = self.facts()
        r = summarize(facts, client(), run_id="explain-online")
        self.db.insert("usage", {"user_id": self.uid, "kind": "ask", "cost_usd": round(r.get("cost_usd", 0), 6)})
        r["facts"], r["created_at"] = facts, now()
        return r

    def ask(self, question):
        r = recorded_answers().get(question.strip().lower()) if self.dataset == "demo" else None
        live = r is None and bool(os.environ.get("OPENAI_API_KEY"))
        if r is None and not live:
            raise ValueError("Live questions are not switched on in this online version yet."
                             + (" Pick one of the recorded questions." if self.dataset == "demo" else ""))
        if live:
            since = (datetime.now(timezone.utc) - timedelta(days=1)).isoformat()
            used = self.db.select("ask_log", "select=id&live=is.true&asked_at=gte." + q(since))
            if len(used) >= ASKS_PER_DAY:
                raise ValueError(f"You have used your {ASKS_PER_DAY} live questions for today.")
            check_budget(self.db)
        self.db.insert("ask_log", {"user_id": self.uid, "question": question, "live": live})
        if not live:
            return replay(r)
        from agent.agent import ask
        from agent.llm_categorizer import client
        out = ask(question, self, client(), today=self.today(), run_id="agent-online")
        self.db.insert("usage", {"user_id": self.uid, "kind": "ask", "cost_usd": round(out.get("cost_usd", 0), 6)})
        return out


DAILY_APP_CAP_USD = float(os.environ.get("DAILY_APP_CAP_USD", "1.00"))


def check_budget(db):
    """The whole app stops calling the model for the day once it has spent the cap."""
    if float(db.rpc("app_spend_today") or 0) >= DAILY_APP_CAP_USD:
        raise ValueError("The app has reached today's AI budget. Please try again tomorrow.")

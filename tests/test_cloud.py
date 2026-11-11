"""The online store: each user's decisions, rules and action choices are their own.

The real separation is enforced by Postgres RLS (cloud/schema.sql, proven by cloud/rls_proof.sql).
Here a fake database that filters by the token's user checks that the app code keeps state per
user, never mixes the shared persona, and rejects requests without a valid session."""

import unittest

from cloud.store import AuthError, CloudStore
from review.app import handle


class FakeDb:
    tables = {}

    def __init__(self, token):
        self.token = token

    def user_id(self):
        if not self.token.startswith("user-"):
            raise AuthError("Sign in to continue.")
        return self.token

    def _rows(self, table):
        return [r for r in self.tables.setdefault(table, []) if r["user_id"] == self.token]   # like RLS

    def select(self, table, query=""):
        return [dict(r) for r in self._rows(table)]

    def upsert(self, table, row, on_conflict, ignore=False):
        if isinstance(row, list):
            for r in row:
                self.upsert(table, r, on_conflict)
            return
        keys = on_conflict.split(",")
        rows = self.tables.setdefault(table, [])
        rows[:] = [r for r in rows if any(r[k] != row[k] for k in keys)]
        rows.append(dict(row))

    def insert(self, table, row):
        self.tables.setdefault(table, []).append(dict(row))

    def delete(self, table, query):
        import urllib.parse
        if "txn_id=in.(" in query:
            ids = {urllib.parse.unquote(x) for x in query.split("txn_id=in.(")[1].split(")")[0].split(",")}
        else:
            ids = {urllib.parse.unquote(query.split("txn_id=eq.")[1].split("&")[0])}
        self.tables[table] = [r for r in self.tables.get(table, []) if not (r["user_id"] == self.token and r["txn_id"] in ids)]


def store(user):
    return CloudStore.for_user(FakeDb(user))


class TestCloudStore(unittest.TestCase):
    def setUp(self):
        FakeDb.tables = {}

    def test_decision_is_private_to_its_user(self):
        a = store("user-a")
        t = a.resolve()[0]
        new = "social" if t["category"] != "social" else "groceries"
        self.assertEqual(handle(a, "POST", "/api/decide", {"txn_id": t["txn_id"], "category": new})[0], 200)
        mine = {r["txn_id"]: r for r in store("user-a").resolve()}[t["txn_id"]]
        theirs = {r["txn_id"]: r for r in store("user-b").resolve()}[t["txn_id"]]
        self.assertEqual((mine["category"], mine["src"]), (new, "you"))
        self.assertEqual(theirs["category"], t["category"])
        handle(store("user-a"), "POST", "/api/undo", {"txn_id": t["txn_id"]})
        self.assertEqual({r["txn_id"]: r for r in store("user-a").resolve()}[t["txn_id"]]["category"], t["category"])

    def test_rules_and_actions_are_per_user(self):
        code, r = handle(store("user-a"), "POST", "/api/rule/save", {"pattern": "^ZZZ", "category": "social"})
        self.assertEqual(code, 200)
        self.assertIn(r["id"], [x["id"] for x in handle(store("user-a"), "GET", "/api/state", None)[1]["rules"]])
        self.assertEqual(handle(store("user-b"), "GET", "/api/state", None)[1]["rules"], [])
        top = handle(store("user-a"), "GET", "/api/actions", None)[1]["top"]
        if top:
            handle(store("user-a"), "POST", "/api/action", {"id": top[0]["id"], "status": "dismissed"})
            self.assertNotIn(top[0]["id"], [x["id"] for x in handle(store("user-a"), "GET", "/api/actions", None)[1]["top"]])
            self.assertIn(top[0]["id"], [x["id"] for x in handle(store("user-b"), "GET", "/api/actions", None)[1]["top"]])

    def test_shared_persona_is_not_mutated(self):
        a = store("user-a")
        handle(a, "POST", "/api/rule/save", {"pattern": "^ZZZ", "category": "social"})
        self.assertEqual(store("user-c").memory()["rules"], [])

    def test_no_session_is_rejected(self):
        with self.assertRaises(AuthError):
            store("forged-token")

    def test_recorded_question_works_without_a_model(self):
        import json
        from agent.common import ROOT
        q = json.loads((ROOT / "evals" / "results" / "agent_eval.json").read_text())["results"][0]["q"]
        code, r = handle(store("user-a"), "POST", "/api/ask", {"question": q})
        self.assertEqual(code, 200)
        self.assertTrue(r["recorded"])
        self.assertEqual(len(FakeDb.tables["ask_log"]), 1)
        with self.assertRaises(ValueError):   # live questions need a server key; none in tests
            import os
            os.environ.pop("OPENAI_API_KEY", None)
            store("user-a").ask("Something nobody recorded?")


if __name__ == "__main__":
    unittest.main()

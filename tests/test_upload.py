"""Upload path for the online version: refuses what it should, saves only reconciled statements,
and the user's own dataset feeds the same Store as the local app.

Uses a synthetic BofA-shaped statement text (no real data) and a fake database filtered by user."""

import unittest
from unittest import mock

from agent import import_bofa
from cloud import upload as up
from cloud.store import CloudStore
from review.app import handle
from tests.test_cloud import FakeDb

STATEMENT = """Adv Plus Banking
Your Adv Plus Banking for September 1, 2026 to September 30, 2026
Beginning balance on September 1, 2026                 $1,000.00
Ending balance on September 30, 2026                   $3,350.00
09/02/26      TRADER JOE S #123 BERKELEY CA                       -50.00
09/15/26      ACME CORP DES:PAYROLL ID:X                        2,500.00
09/20/26      PG&E DES:WEB ONLINE                                -100.00
"""


class Db(FakeDb):
    def select(self, table, query=""):
        rows = super().select(table, query)
        if table == "usage" and "kind=eq.upload" in query:
            rows = [r for r in rows if r.get("kind") == "upload"]
        if table == "my_statements" and "period=eq." in query:
            rows = [r for r in rows if r["period"] in query.replace("%20", " ").replace("%2E", ".")]
        if table == "user_state":
            ds = query.split("dataset=eq.")[1] if "dataset=eq." in query else "demo"
            rows = [r for r in rows if r.get("dataset", "demo") == ds]
        if table == "decisions" and "dataset=eq." in query:
            rows = [r for r in rows if r.get("dataset", "demo") == query.split("dataset=eq.")[1]]
        return rows

    def upsert(self, table, rows, on_conflict, ignore=False):
        for r in rows if isinstance(rows, list) else [rows]:
            super().upsert(table, r, on_conflict)

    def insert(self, table, rows):
        for r in rows if isinstance(rows, list) else [rows]:
            super().insert(table, r)

    def delete(self, table, query):
        self.tables[table] = [r for r in self.tables.get(table, []) if r["user_id"] != self.token
                              or ("dataset=eq.mine" in query and r.get("dataset") != "mine")]

    def rpc(self, fn):
        return 0

    def update(self, table, query, values):
        ds = query.split("dataset=eq.")[1] if "dataset=eq." in query else None
        for r in self.tables.get(table, []):
            if r["user_id"] == self.token and (ds is None or r.get("dataset", "demo") == ds):
                r.update(values)


PDF = b"%PDF-1.4 fake"


class TestUpload(unittest.TestCase):
    def setUp(self):
        FakeDb.tables = {}
        self.env = mock.patch.dict("os.environ", {}, clear=False)
        self.env.start()
        import os
        os.environ.pop("OPENAI_API_KEY", None)
        self.pdf = mock.patch.object(up, "pdf_text_bytes", return_value=STATEMENT)
        self.pdf.start()

    def tearDown(self):
        self.pdf.stop()
        self.env.stop()

    def test_parser_reads_the_sample(self):
        kind, rows, check = import_bofa.parse_statement(STATEMENT, "s.pdf")
        self.assertEqual((kind, len(rows), check["ok"]), ("checking", 3, True))

    def test_upload_saves_and_feeds_the_store(self):
        r = up.upload(Db("user-a"), "user-a", PDF, "sept.pdf")
        self.assertEqual((r["kind"], r["new"], r["categorized_by"], r["reconciled"]), ("BofA Adv Plus Checking", 3, "rules", True))
        self.assertEqual(r["needs_review"], 3)          # rules are never trusted without review
        st = CloudStore.for_user(Db("user-a"), "mine")
        self.assertEqual(len(st.txns), 3)
        code, state = handle(st, "GET", "/api/state", None)
        self.assertEqual(code, 200)
        self.assertTrue(all(t["src"] == "ai_low" for t in state["txns"]))
        code, sp = handle(st, "GET", "/api/spending", None)
        self.assertEqual(code, 200)

    def test_every_screen_works_before_a_full_month(self):
        """One statement covers no complete month, so there are no averages yet; nothing may crash."""
        partial = (STATEMENT.replace("September 1, 2026 to September 30, 2026", "September 29, 2026 to October 28, 2026")
                   .replace("on September 1, 2026", "on September 29, 2026").replace("on September 30, 2026", "on October 28, 2026")
                   .replace("09/02/26", "09/30/26").replace("09/15/26", "10/15/26").replace("09/20/26", "10/20/26"))
        with mock.patch.object(up, "pdf_text_bytes", return_value=partial):
            up.upload(Db("user-a"), "user-a", PDF, "oct.pdf")
        st = CloudStore.for_user(Db("user-a"), "mine")
        for method, path, body in [("GET", "/api/spending?view=paid", None), ("GET", "/api/spending?view=trip", None),
                                   ("GET", "/api/goal", None), ("GET", "/api/actions", None),
                                   ("GET", "/api/summary", None), ("POST", "/api/trip", {"cost": 500, "month": "2026-12"})]:
            code, out = handle(st, method, path, body)
            self.assertEqual(code, 200, (path, out))
        st.facts()

    def test_other_user_sees_nothing(self):
        up.upload(Db("user-a"), "user-a", PDF, "sept.pdf")
        self.assertEqual(CloudStore.for_user(Db("user-b"), "mine").txns, [])

    def test_refusals(self):
        with self.assertRaises(ValueError):
            up.upload(Db("user-a"), "user-a", b"not a pdf", "x.pdf")
        up.upload(Db("user-a"), "user-a", PDF, "sept.pdf")
        with self.assertRaisesRegex(ValueError, "already uploaded"):
            up.upload(Db("user-a"), "user-a", PDF, "sept-again.pdf")
        with mock.patch.object(up, "pdf_text_bytes", return_value=STATEMENT.replace("$3,350.00", "$3,351.00")):
            with self.assertRaisesRegex(ValueError, "reconcile"):
                up.upload(Db("user-c"), "user-c", PDF, "bad.pdf")
        with mock.patch.object(up, "pdf_text_bytes", return_value="Some other bank"):
            with self.assertRaisesRegex(ValueError, "Bank of America"):
                up.upload(Db("user-c"), "user-c", PDF, "other.pdf")

    def test_mine_decisions_do_not_touch_demo(self):
        up.upload(Db("user-a"), "user-a", PDF, "sept.pdf")
        mine = CloudStore.for_user(Db("user-a"), "mine")
        tid = mine.txns[0]["txn_id"]
        handle(mine, "POST", "/api/decide", {"txn_id": tid, "category": "groceries"})
        self.assertEqual(CloudStore.for_user(Db("user-a"), "mine").decisions()[tid]["category"], "groceries")
        self.assertEqual(CloudStore.for_user(Db("user-a"), "demo").decisions(), {})

    def test_delete_all(self):
        up.upload(Db("user-a"), "user-a", PDF, "sept.pdf")
        up.upload(Db("user-b"), "user-b", PDF, "sept.pdf")
        up.delete_all(Db("user-a"))
        self.assertEqual(CloudStore.for_user(Db("user-a"), "mine").txns, [])
        self.assertEqual(len(CloudStore.for_user(Db("user-b"), "mine").txns), 3)


if __name__ == "__main__":
    unittest.main()

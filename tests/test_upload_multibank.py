"""Uploading CSV and OFX exports from other banks, end to end with the fake per-user database."""

import os
import unittest
from unittest import mock

from cloud import upload as up
from cloud.store import CloudStore
from review.app import handle
from tests.test_importers import CHASE_CHECKING, OFX_SGML_CHECKING, OFX_XML_CARD, AMEX_CARD
from tests.test_upload import Db


class Db2(Db):
    def select(self, table, query=""):
        rows = super().select(table, query)
        if table == "my_statements" and "account_id=eq." in query:
            acc = query.split("account_id=eq.")[1].split("&")[0]
            rows = [r for r in rows if r.get("account_id") == acc]
        return rows

    def delete(self, table, query):
        if table in ("my_transactions", "my_statements") and "account_id=eq." in query:
            from urllib.parse import unquote
            acc = unquote(query.split("account_id=eq.")[1].split("&")[0])
            self.tables[table] = [r for r in self.tables.get(table, [])
                                  if not (r["user_id"] == self.token and r.get("account_id") == acc)]
            return
        super().delete(table, query)


class TestMultiBank(unittest.TestCase):
    def setUp(self):
        Db.tables = {}
        os.environ.pop("OPENAI_API_KEY", None)

    def test_csv_needs_a_name_and_type(self):
        with self.assertRaises(ValueError):
            up.upload(Db2("user-a"), "user-a", CHASE_CHECKING, "chase.csv", "checking", "")
        with self.assertRaises(ValueError):
            up.upload(Db2("user-a"), "user-a", CHASE_CHECKING, "chase.csv", None, "Chase")

    def test_csv_import_creates_the_account_and_no_balance(self):
        r = up.upload(Db2("user-a"), "user-a", CHASE_CHECKING, "chase.csv", "checking", "Chase checking")
        self.assertEqual((r["kind"], r["new"], r["format"], r["reconciled"]), ("Chase checking", 3, "csv", False))
        st = CloudStore.for_user(Db2("user-a"), "mine")
        self.assertEqual({a["name"] for a in st.accounts.values()} >= {"Chase checking"}, True)
        rows = handle(st, "GET", "/api/state", None)[1]["txns"]
        self.assertEqual({t["account_name"] for t in rows}, {"Chase checking"})
        self.assertTrue(st.balances()["checking"].get("missing"))     # a CSV states no balance

    def test_ofx_import_brings_the_balance(self):
        r = up.upload(Db2("user-a"), "user-a", OFX_SGML_CHECKING, "wf.qfx")
        self.assertEqual((r["format"], r["reconciled"], r["new"]), ("ofx", True, 2))
        b = CloudStore.for_user(Db2("user-a"), "mine").balances()
        self.assertEqual(b["checking"]["balance"], "2310.55")

    def test_ofx_card_balance_is_what_I_owe(self):
        up.upload(Db2("user-a"), "user-a", OFX_XML_CARD, "chase.ofx")
        b = CloudStore.for_user(Db2("user-a"), "mine").balances()
        self.assertEqual(b["card"]["balance"], "1250.00")

    def test_two_banks_together_and_delete_one(self):
        up.upload(Db2("user-a"), "user-a", CHASE_CHECKING, "chase.csv", "checking", "Chase checking")
        up.upload(Db2("user-a"), "user-a", AMEX_CARD, "amex.csv", "credit_card", "Amex Gold")
        st = CloudStore.for_user(Db2("user-a"), "mine")
        self.assertEqual(len(st.txns), 7)
        amex = [s for s in up.statements(Db2("user-a")) if s["account"] == "Amex Gold"][0]
        up.delete_import(Db2("user-a"), amex["account_id"], amex["period"])
        self.assertEqual(len(CloudStore.for_user(Db2("user-a"), "mine").txns), 3)
        with self.assertRaises(ValueError):
            up.upload(Db2("user-a"), "user-a", CHASE_CHECKING, "chase-again.csv", "checking", "Chase checking")

    def test_other_users_see_nothing(self):
        up.upload(Db2("user-a"), "user-a", OFX_SGML_CHECKING, "wf.qfx")
        self.assertEqual(CloudStore.for_user(Db2("user-b"), "mine").txns, [])

    def test_non_usd_refused(self):
        with self.assertRaises(ValueError):
            up.upload(Db2("user-a"), "user-a", OFX_SGML_CHECKING.replace(b"<CURDEF>USD", b"<CURDEF>BRL"), "x.ofx")


if __name__ == "__main__":
    unittest.main()

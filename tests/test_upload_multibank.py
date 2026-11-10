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
            up.upload(Db2("user-a"), "user-a", OFX_SGML_CHECKING.replace(b"<CURDEF>USD", b"<CURDEF>EUR"), "x.ofx")


NUBANK_CONTA = """Data,Valor,Identificador,Descrição
02/10/2026,-120.50,a1,Compra no débito - Mercado Zona Sul
05/10/2026,3000.00,a2,Transferência recebida pelo Pix - FULANO
""".encode()

NUBANK_CARTAO = b"""date,title,amount
2026-10-03,Padaria Sao Jose,25.90
2026-10-04,Uber *Trip,18.40
2026-10-10,Pagamento recebido,-44.30
"""

ITAU_CSV = """data;lançamento;valor
05/10/2026;SUPERMERCADO PAO DE ACUCAR;-1.234,56
06/10/2026;PIX RECEBIDO JOAO;500,00
""".encode("cp1252")


def fake_ptax(start, end, opener=None):
    from decimal import Decimal
    return {"2026-09-25": Decimal("5.00"), "2026-10-02": Decimal("5.20"), "2026-10-05": Decimal("5.00"),
            "2026-10-06": Decimal("4.97")}


class TestBrazil(unittest.TestCase):
    def setUp(self):
        Db.tables = {}
        os.environ.pop("OPENAI_API_KEY", None)
        self.p = mock.patch("agent.fx.fetch_ptax", fake_ptax)
        self.p.start()

    def tearDown(self):
        self.p.stop()

    def test_brazilian_csv_layouts(self):
        from decimal import Decimal as D
        from agent.importers import parse_csv
        self.assertEqual([r["amount"] for r in parse_csv(NUBANK_CONTA, "checking", "BRL")], [D("-120.50"), D("3000.00")])
        self.assertEqual([r["date"] for r in parse_csv(NUBANK_CONTA, "checking", "BRL")], ["2026-10-02", "2026-10-05"])
        self.assertEqual([r["amount"] for r in parse_csv(NUBANK_CARTAO, "credit_card", "BRL")],
                         [D("-25.90"), D("-18.40"), D("44.30")])
        rows = parse_csv(ITAU_CSV, "checking", "BRL")
        self.assertEqual([(r["amount"], r["description"]) for r in rows],
                         [(D("-1234.56"), "SUPERMERCADO PAO DE ACUCAR"), (D("500.00"), "PIX RECEBIDO JOAO")])

    def test_first_account_sets_the_currency_others_are_converted(self):
        r = up.upload(Db2("user-b"), "user-b", NUBANK_CONTA, "nu.csv", "checking", "Nubank", "BRL")
        self.assertEqual((r["currency"], r["converted"]), ("BRL", 0))
        r = up.upload(Db2("user-b"), "user-b", OFX_SGML_CHECKING, "ms.qfx")       # a USD account, converted to reais
        self.assertEqual((r["currency"], r["converted"]), ("BRL", 2))
        tx = {t["description"]: t for t in Db.tables["my_transactions"] if t["user_id"] == "user-b"}
        joe = tx["TRADER JOE S"]                                                   # 2026-10-05: 5.00 BRL per USD
        self.assertEqual((joe["amount"], joe["orig_amount"], joe["orig_currency"], joe["fx_rate"]),
                         ("-225.50", "-45.10", "USD", "5.000000"))

    def test_reais_into_a_dollar_view_use_the_rate_of_each_day(self):
        up.upload(Db2("user-a"), "user-a", CHASE_CHECKING, "chase.csv", "checking", "Chase checking")
        r = up.upload(Db2("user-a"), "user-a", NUBANK_CONTA, "nu.csv", "checking", "Nubank", "BRL")
        self.assertEqual((r["currency"], r["converted"]), ("USD", 2))
        tx = {t["description"]: t for t in Db.tables["my_transactions"] if t["user_id"] == "user-a"}
        m = tx["Compra no débito - Mercado Zona Sul"]                              # 2026-10-02: 5.20
        self.assertEqual((m["amount"], m["orig_amount"]), ("-23.17", "-120.50"))
        st = CloudStore.for_user(Db2("user-a"), "mine")
        self.assertEqual(st.currency, "USD")

    def test_weekend_uses_the_last_business_day(self):
        from decimal import Decimal as D
        from agent.fx import daily
        rates = daily(fake_ptax(None, None), "2026-10-03", "2026-10-05")   # Sat, Sun, Mon
        self.assertEqual([rates[d] for d in ("2026-10-03", "2026-10-04", "2026-10-05")], [D("5.20"), D("5.20"), D("5.00")])

    def test_no_rate_no_import(self):
        from agent.fx import FxError

        def broken(*a, **k):
            raise FxError("Could not get the exchange rate")
        with mock.patch("agent.fx.fetch_ptax", broken):
            up.upload(Db2("user-a"), "user-a", CHASE_CHECKING, "chase.csv", "checking", "Chase checking")
            with self.assertRaises(ValueError):
                up.upload(Db2("user-a"), "user-a", NUBANK_CONTA, "nu.csv", "checking", "Nubank", "BRL")
        self.assertEqual(sum(1 for t in Db.tables["my_transactions"] if t["user_id"] == "user-a"), 3)


if __name__ == "__main__":
    unittest.main()

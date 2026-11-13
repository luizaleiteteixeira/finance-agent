"""Receipts: the code checks what the AI read, scrubs personal identifiers, and keeps receipts private."""

import json
import os
import unittest
from unittest import mock

from agent.receipts import breakdown, check

READ = {"readable": True, "problem": "", "store": "PAES E DOCES", "date": "2025-12-14", "currency": "BRL",
        "items": [{"name": "PAO FRANCES KG", "quantity": 1, "total": "9,85"},
                  {"name": "CAFE COM LEITE", "quantity": 2, "total": "13.00"}],
        "discount": None, "tax": None, "total": "22.85"}


class TestCheck(unittest.TestCase):
    def test_adds_up(self):
        r = check(READ)
        self.assertTrue(r["checked"])
        self.assertEqual([i["total"] for i in r["items"]], ["9.85", "13.00"])   # Brazilian decimal comma read

    def test_a_misread_is_kept_but_marked(self):
        r = check({**READ, "total": "30.00"})
        self.assertFalse(r["checked"])
        self.assertIn("22.85", r["note"])

    def test_discount_and_tax(self):
        self.assertTrue(check({**READ, "discount": "2.85", "total": "20.00"})["checked"])
        self.assertTrue(check({**READ, "tax": "1.15", "total": "24.00"})["checked"])

    def test_personal_identifiers_never_survive(self):
        r = check({**READ, "store": "LOJA CPF 123.456.789-09",
                   "items": [{"name": "ITEM 4111 1111 1111 1111", "quantity": 1, "total": "22.85"}]})
        text = json.dumps(r)
        self.assertNotIn("123.456.789", text)
        self.assertNotIn("4111 1111", text)

    def test_weights_and_price_per_kilo(self):
        r = check({**READ, "items": [{"name": "BANANA PRATA KG", "quantity": 1.534, "unit": "kg", "unit_price": "5,49", "total": "8.42"},
                                     {"name": "QUEIJO", "quantity": 358, "unit": "g", "unit_price": None, "total": "16.43"},
                                     {"name": "PAO FRANCES KG", "quantity": 0.512, "total": "10.19"}], "total": "35.04"})
        banana, queijo, pao = r["items"]
        self.assertEqual((banana["unit"], banana["unit_price"]), ("kg", "5.49"))
        self.assertEqual((queijo["unit"], queijo["quantity"], queijo["unit_price"]), ("kg", 0.358, "45.89"))   # grams -> kilos, price worked out
        self.assertEqual(pao["unit"], "kg")                                                                     # an old receipt: inferred
        self.assertTrue(r["checked"])

    def test_same_store_however_it_is_written(self):
        b = breakdown([{**check(READ), "store": "Supermercado Boa Escolha"}, {**check(READ), "store": "SUPERMERCADO BOA ESCOLHA"}])
        self.assertEqual(len(b["stores"]), 1)

    def test_breakdown_by_store_product_and_month(self):
        b = breakdown([{**check(READ), "store": "PAES E DOCES"}, {**check(READ), "store": "PAES E DOCES"}])
        self.assertEqual(b["stores"][0], {"currency": "BRL", "store": "PAES E DOCES", "total": "45.70", "receipts": 2})
        cafe = next(p for p in b["products"] if p["name"] == "CAFE COM LEITE")
        self.assertEqual((cafe["total"], cafe["quantity"], cafe["times"]), ("26.00", 4.0, 2))
        self.assertEqual(b["months"], [{"currency": "BRL", "month": "2025-12", "total": "45.70"}])


class TestFormats(unittest.TestCase):
    def test_iphone_heic_becomes_jpeg(self):
        from pathlib import Path
        from agent.receipts import to_jpeg
        heic = (Path(__file__).resolve().parent.parent / "data/demo/receipts/br_padaria.heic").read_bytes()
        self.assertTrue(to_jpeg(heic).startswith(b"\xff\xd8"))          # a JPEG
        with self.assertRaises(ValueError):
            to_jpeg(b"not a photo")

    def test_unknown_or_fake_files_are_refused_before_any_ai_call(self):
        from agent.receipts import read
        client = mock.MagicMock()
        for data, mime in ((b"x", "text/html"), (b"<html>", "application/pdf"), (b"", "image/jpeg")):
            with self.assertRaises(ValueError):
                read(data, mime, client)
        client.responses.create.assert_not_called()


class TestOnline(unittest.TestCase):
    def call(self, path, method="GET", body=b"", token=None, headers=None):
        from api.index import handler
        h = handler.__new__(handler)
        h.path, h.headers = path, {"Content-Length": str(len(body)), **({"Authorization": "Bearer " + token} if token else {}), **(headers or {})}
        h.rfile = type("R", (), {"read": lambda _s, n: body})()
        out = {}
        h._json = lambda code, obj: out.update(code=code, body=obj)
        h._api(method)
        return out

    def test_visitors_see_made_up_receipts_and_cannot_upload(self):
        out = self.call("/api/receipts")
        self.assertEqual(out["code"], 200)
        self.assertTrue(out["body"]["demo"])
        self.assertEqual(len(out["body"]["receipts"]), 4)
        self.assertEqual(self.call("/api/receipts/upload", "POST", b"x")["code"], 401)

    def test_a_signed_in_upload_is_read_checked_and_saved(self):
        fake = mock.MagicMock()
        fake.user_id.return_value = "user-a"
        fake.select.return_value = []
        fake.rpc.return_value = 0
        with mock.patch("api.index.Supabase", return_value=fake), \
                mock.patch("agent.receipts.read", return_value=(check(READ), 0.0003)), \
                mock.patch("cloud.receipts.read", return_value=(check(READ), 0.0003)), \
                mock.patch.dict(os.environ, {"OPENAI_API_KEY": "test"}), \
                mock.patch("agent.llm_categorizer.client"):
            out = self.call("/api/receipts/upload", "POST", b"\xff\xd8jpeg", token="tok", headers={"X-Image-Type": "image/jpeg"})
        self.assertEqual(out["code"], 200)
        self.assertTrue(out["body"]["checked"])
        tables = [c.args[0] for c in fake.insert.call_args_list]
        self.assertEqual(tables, ["usage", "receipts"])
        saved = fake.insert.call_args_list[1].args[1]
        self.assertNotIn("image", saved)                      # the photo itself is never stored

    def test_delete_refuses_anything_but_an_id(self):
        fake = mock.MagicMock()
        fake.user_id.return_value = "user-a"
        with mock.patch("api.index.Supabase", return_value=fake):
            out = self.call("/api/receipts/delete", "POST", json.dumps({"id": "x&user_id=neq.0"}).encode(), token="tok")
        self.assertEqual(out["code"], 400)
        fake.delete.assert_not_called()



class ReceiptsDb:
    """An in-memory stand-in for the few PostgREST queries cloud/receipts.py makes (one user)."""
    def __init__(self):
        self.t = {"receipts": [], "receipt_store_names": [], "receipt_item_names": [], "receipt_product_groups": [], "usage": []}

    def _filter(self, table, query):
        import urllib.parse
        rows = self.t[table]
        for part in query.split("&"):
            if "=eq." in part:
                k, v = part.split("=eq.", 1)
                rows = [r for r in rows if str(r.get(k)) == urllib.parse.unquote(v)]
        return rows

    def select(self, table, query=""):
        return [json.loads(json.dumps(r)) for r in self._filter(table, query)]

    def insert(self, table, row):
        import uuid
        self.t[table].append({"id": str(uuid.uuid4()), **row})

    def update(self, table, query, values):
        for r in self._filter(table, query):
            r.update(json.loads(json.dumps(values)))

    def upsert(self, table, rows, on_conflict):
        for row in rows if isinstance(rows, list) else [rows]:
            keys = on_conflict.split(",")
            self.t[table] = [r for r in self.t[table] if any(r.get(k) != row.get(k) for k in keys)] + [row]

    def rpc(self, fn):
        return 0

    def delete(self, table, query):
        gone = self._filter(table, query)
        self.t[table] = [r for r in self.t[table] if r not in gone]


class TestEditAndLearn(unittest.TestCase):
    def setUp(self):
        from cloud import receipts as rc
        self.rc, self.db = rc, ReceiptsDb()
        self.env = mock.patch.dict(os.environ, {"OPENAI_API_KEY": "test"}); self.env.start()

    def tearDown(self):
        self.env.stop()

    def add(self, store="SUPERMERCADO BOA ESCOLHA LTDA"):
        with mock.patch("cloud.receipts.read", return_value=(check({**READ, "store": store}), 0.0003)), \
                mock.patch("agent.llm_categorizer.client"):
            self.rc.add(self.db, "user-a", b"jpg", "image/jpeg")
        return self.db.t["receipts"][-1]

    def test_correcting_store_and_products_is_remembered_for_the_next_receipts(self):
        first, second = self.add(), self.add()
        items = [{**i, "name": "Pão francês" if i["name"] == "PAO FRANCES KG" else i["name"]} for i in first["items"]]
        out = self.rc.update(self.db, "user-a", {"id": first["id"], "store": "Boa Escolha", "items": items, "all_from_store": True})
        self.assertEqual((out["renamed"], out["products_learned"], out["other_receipts_updated"]), (2, 1, 1))
        self.assertEqual({r["store"] for r in self.db.t["receipts"]}, {"Boa Escolha"})
        third = self.add()                                              # the next receipt comes in corrected
        self.assertEqual(third["store"], "Boa Escolha")
        self.assertIn("Pão francês", [i["name"] for i in third["items"]])

    def test_an_edit_is_checked_again(self):
        r = self.add()
        out = self.rc.update(self.db, "user-a", {"id": r["id"], "total": "99.00"})
        self.assertFalse(out["checked"])
        out = self.rc.update(self.db, "user-a", {"id": r["id"], "total": "22.85"})
        self.assertTrue(out["checked"])
        with self.assertRaises(ValueError):
            self.rc.update(self.db, "user-a", {"id": r["id"], "date": "12/12/2025"})


class TestRetrieval(unittest.TestCase):
    def test_similar_past_answers_reach_the_prompt_and_unrelated_ones_dont(self):
        from agent.retrieval import similar_answers
        from agent.llm_categorizer import system_prompt, user_prompt
        vec = {"PADARIA SAO JORGE": [1, 0, 0], "PAES E DOCES": [0.9, 0.1, 0], "SHELL OIL": [0, 0, 1]}
        cli = mock.MagicMock()
        cli.embeddings.create.side_effect = lambda model, input: type("R", (), {
            "data": [type("D", (), {"embedding": vec[x]})() for x in input],
            "usage": type("U", (), {"total_tokens": 10})()})()
        new = [{"txn_id": "n1", "description": "PADARIA SAO JORGE", "memo": ""}]
        past = [({"txn_id": "p1", "description": "PAES E DOCES", "memo": ""}, "groceries"),
                ({"txn_id": "p2", "description": "SHELL OIL", "memo": ""}, "transport")]
        ex, cost = similar_answers(new, past, cli)
        self.assertEqual([e["category"] for e in ex["n1"]], ["groceries"])        # the gas station is too different
        prompt = user_prompt([{**new[0], "account_type": "credit_card", "date": "2026-11-01", "amount": "-12", "currency": "BRL"}], ex)
        self.assertIn("my_similar_answers", prompt)
        self.assertIn("SIMILAR PAST ANSWERS", system_prompt(None, True))
        self.assertNotIn("SIMILAR PAST ANSWERS", system_prompt(None, False))


class TestGroups(unittest.TestCase):
    setUp, tearDown, add = TestEditAndLearn.setUp, TestEditAndLearn.tearDown, TestEditAndLearn.add

    def test_products_count_as_a_group_in_every_receipt_and_can_be_undone(self):
        self.add()
        out = self.rc.set_group(self.db, "user-a", {"products": ["Pão Francês KG", "CAFE COM LEITE"], "group": " Padaria "})
        self.assertEqual((out["products"], out["group"]), (2, "Padaria"))
        groups = self.rc.listing(self.db)["groups"]
        self.assertEqual(groups, {"PAO FRANCES KG": "Padaria", "CAFE COM LEITE": "Padaria"})   # however it was written
        self.rc.set_group(self.db, "user-a", {"products": ["PAO FRANCES KG"], "group": ""})
        self.assertEqual(self.rc.listing(self.db)["groups"], {"CAFE COM LEITE": "Padaria"})
        with self.assertRaises(ValueError):
            self.rc.set_group(self.db, "user-a", {"products": [], "group": "x"})


if __name__ == "__main__":
    unittest.main()

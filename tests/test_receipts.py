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
        self.assertEqual(len(out["body"]["receipts"]), 3)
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


if __name__ == "__main__":
    unittest.main()

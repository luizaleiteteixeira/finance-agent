"""Hardening of the online version: rule patterns that could hang the server, and what errors reveal."""

import time
import unittest

from review.app import handle, suggest_pattern, unsafe_pattern
from cloud.store import GuestStore


class TestPatterns(unittest.TestCase):
    def test_suggested_patterns_always_pass(self):
        for d in ['Zelle payment from A FRIEND for "ski"; Conf# x', "WHOLEFDS BRK 10006 BERKELEY CA",
                  "SQ *LAUNCH PAD San FranciscoCA", "COPA AIR 2300068739831COPAAIR.COM FL", "(weird) [name] {x}"]:
            self.assertIsNone(unsafe_pattern(suggest_pattern(d)), d)

    def test_catastrophic_patterns_refused(self):
        for p in ["(a+)+$", "(a|aa)*b", "(.*a){12}", "(x+x+)+y", "a**", r"(a)\1", "", "x" * 201]:
            self.assertIsNotNone(unsafe_pattern(p), p)

    def test_ordinary_patterns_allowed(self):
        for p in ["^TRADER JOE", r"^AMZN MKTP\b", "UBER|LYFT", "^SQ \\*BLUE BOTTLE", "CAFE.*BERKELEY"]:
            self.assertIsNone(unsafe_pattern(p), p)

    def test_guest_cannot_hang_the_server(self):
        st = GuestStore.create()
        t0 = time.time()
        code, out = handle(st, "POST", "/api/rule/preview", {"pattern": "(a+)+$", "category": "other"})
        self.assertEqual(code, 400)
        self.assertLess(time.time() - t0, 1)

    def test_guest_cannot_save(self):
        from cloud.store import AuthError
        with self.assertRaises(AuthError):
            handle(GuestStore.create(), "POST", "/api/rule/save", {"pattern": "^TRADER JOE", "category": "groceries"})


class TestHostileStatement(unittest.TestCase):
    def test_huge_padded_lines_do_not_hang_the_parser(self):
        from agent.import_bofa import parse_statement
        evil = ("Visa Signature\nStatement Closing Date 10/17/2026\nPrevious Balance $0.00\nNew Balance Total $0.00\n"
                + "  01/02  01/03 " + " " * 50000 + "1" * 5000 + "\n") * 20
        t0 = time.time()
        try:
            parse_statement(evil, "evil.pdf")
        except Exception:
            pass
        self.assertLess(time.time() - t0, 2)

    def test_real_padding_still_parses(self):
        from agent.import_bofa import parse_statement
        text = ("Adv Plus Banking\nYour Adv Plus Banking for September 1, 2026 to September 30, 2026\n"
                "Beginning balance on September 1, 2026                 $1,000.00\n"
                "Ending balance on September 30, 2026                   $950.00\n"
                "09/02/26" + " " * 3000 + "TRADER JOE S #123 BERKELEY CA" + " " * 4000 + "-50.00\n")
        kind, rows, check = parse_statement(text, "padded.pdf")
        self.assertEqual((kind, len(rows), check["ok"]), ("checking", 1, True))


class TestErrors(unittest.TestCase):
    def test_database_errors_do_not_carry_row_data(self):
        import io
        import urllib.error
        from unittest import mock
        from cloud.store import Supabase
        body = io.BytesIO(b'{"message":"new row violates check constraint","details":"Failing row contains (secret txn text)"}')
        err = urllib.error.HTTPError("https://x/rest/v1/my_transactions", 400, "Bad Request", {}, body)
        with mock.patch("urllib.request.urlopen", side_effect=err):
            with self.assertRaises(RuntimeError) as ctx:
                Supabase("https://x", "k", "t").insert("my_transactions", {"a": 1})
        self.assertNotIn("secret", str(ctx.exception))


if __name__ == "__main__":
    unittest.main()

"""Rules of thumb: per-user conventions that the categorizer must follow."""

import unittest
from unittest import mock

from agent import rubric
from agent.llm_categorizer import system_prompt
from cloud import upload as up
from cloud.store import CloudStore
from tests.test_upload import PDF, STATEMENT, Db


class TestRubric(unittest.TestCase):
    def test_clean_drops_unknown(self):
        self.assertEqual(rubric.clean({"group_meal_paid": "social", "nope": "x", "gifts": "bogus"}),
                         {"group_meal_paid": "social"})

    def test_instructions_use_answer_or_default(self):
        mine = rubric.instructions({"group_meal_paid": "social"})
        default = rubric.instructions({})
        self.assertIn("are both 'social'", mine)
        self.assertIn("is 'dining'; friends' P2P paybacks", default)
        self.assertEqual(len(mine.splitlines()), len(rubric.questions()))

    def test_prompt_puts_conventions_last(self):
        p = system_prompt(rubric.instructions({}))
        self.assertIn("THE USER'S OWN CONVENTIONS", p)
        self.assertNotIn("THE USER'S OWN CONVENTIONS", system_prompt())

    def test_saved_per_user_and_used_by_upload(self):
        Db.tables = {}
        CloudStore.for_user(Db("user-a"), "mine").save_rubric({"group_meal_paid": "social"})
        self.assertEqual(CloudStore.for_user(Db("user-a"), "mine").rubric(), {"group_meal_paid": "social", "custom": []})
        self.assertEqual(CloudStore.for_user(Db("user-b"), "mine").rubric(), {})
        seen = {}

        def fake(rows, use_llm, conventions=None, accounts=None, past=None):
            seen["conv"] = conventions
            return {r["txn_id"]: {"category": "other", "confidence": "low", "reason": "x"} for r in rows}, 0.0
        with mock.patch.object(up, "pdf_text_bytes", return_value=STATEMENT), mock.patch.object(up, "categorize", fake):
            up.upload(Db("user-a"), "user-a", PDF, "sept.pdf")
        self.assertIn("are both 'social'", seen["conv"])


class FakeResp:
    def __init__(self, text):
        self.output_text = text
        self.usage = type("U", (), {"input_tokens": 100, "output_tokens": 50, "input_tokens_details": None})()


class FakeClient:
    def __init__(self, text):
        self.responses = type("R", (), {"create": lambda _self, **kw: FakeResp(text)})()


class TestSuggestions(unittest.TestCase):
    ROWS = ([{"txn_id": f"m{i}", "src": "you", "ai_category": "social", "category": "dining",
              "description": f"Zelle payment to A FRIEND {i}", "memo": "", "amount": "-30.00"} for i in range(5)]
            + [{"txn_id": f"u{i}", "src": "memory", "ai_category": "reimbursable", "category": "income",
                "description": "UNIVERSITY OF CA DES:PAYMENT", "memo": "", "amount": "100.00"} for i in range(3)]
            + [{"txn_id": "x", "src": "ai_high", "ai_category": "dining", "category": "dining",
                "description": "CAFE", "memo": "", "amount": "-5.00"}])

    def run_with(self, rules):
        import json
        return rubric.suggest(self.ROWS, {}, FakeClient(json.dumps({"rules": rules})))[0]

    def test_supported_rule_is_kept_with_counted_evidence(self):
        out = self.run_with([{"rule": "Sending a friend my share of a dinner is 'dining'.", "category": "dining",
                              "examples": [1, 2, 3], "replaces": "group_meal_share"}])
        self.assertEqual(len(out), 1)
        self.assertEqual((out[0]["evidence"], out[0]["replaces"], out[0]["ai_said"]), (5, "group_meal_share", "social"))

    def test_code_rejects_bad_evidence(self):
        bad = [
            {"rule": "one example only", "category": "dining", "examples": [1], "replaces": None},
            {"rule": "examples from two groups", "category": "dining", "examples": [1, 7], "replaces": None},
            {"rule": "category does not match what I chose", "category": "social", "examples": [1, 2], "replaces": None},
            {"rule": "made-up example numbers", "category": "dining", "examples": [40, 41], "replaces": None},
            {"rule": "unknown category", "category": "luxury", "examples": [1, 2], "replaces": None},
        ]
        self.assertEqual(self.run_with(bad), [])

    def test_unknown_replaces_is_dropped(self):
        out = self.run_with([{"rule": "University deposits are income 'income'.", "category": "income",
                              "examples": [6, 7], "replaces": "made_up_rule"}])
        self.assertEqual((len(out), out[0]["replaces"]), (1, None))

    def test_replaces_must_fit_and_example_refs_are_stripped(self):
        out = self.run_with([{"rule": "Group trip Zelles are 'dining' (examples 1-3).", "category": "dining",
                              "examples": [1, 2], "replaces": "family_money"}])
        self.assertEqual((out[0]["replaces"], out[0]["rule"]), (None, "Group trip Zelles are 'dining'."))

    def test_custom_rules_reach_the_prompt(self):
        text = rubric.instructions_all({"custom": ["  Parking at school is 'education'.  ", ""]})
        self.assertIn("- Parking at school is 'education'.", text)


if __name__ == "__main__":
    unittest.main()

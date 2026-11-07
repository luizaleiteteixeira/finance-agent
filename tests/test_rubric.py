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
        self.assertEqual(CloudStore.for_user(Db("user-a"), "mine").rubric(), {"group_meal_paid": "social"})
        self.assertEqual(CloudStore.for_user(Db("user-b"), "mine").rubric(), {})
        seen = {}

        def fake(rows, use_llm, conventions=None):
            seen["conv"] = conventions
            return {r["txn_id"]: {"category": "other", "confidence": "low", "reason": "x"} for r in rows}, 0.0
        with mock.patch.object(up, "pdf_text_bytes", return_value=STATEMENT), mock.patch.object(up, "categorize", fake):
            up.upload(Db("user-a"), "user-a", PDF, "sept.pdf")
        self.assertIn("are both 'social'", seen["conv"])


if __name__ == "__main__":
    unittest.main()

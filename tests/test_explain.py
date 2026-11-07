"""E4/E5 checks of the summary verifier (no API calls)."""

import unittest

from agent.explain import allowed_numbers, numbers_in, verify

FACTS = {"average_per_month": "$4,453", "without_travel": "$3,835", "goal": {"status": "tight", "above_minimums_by": "$322",
         "months_until_one_month_cushion": "4"}, "period": "May-Sep 2026 (5 full months)"}


class Verify(unittest.TestCase):
    def test_numbers_parsed_and_years_ignored(self):
        self.assertEqual([n for _, n in numbers_in("In 2026 you spent $4,453 a month, 12% more.")], ["4453", "12"])

    def test_faithful_summary_passes(self):
        text = "Over 5 full months you spent $4,453 a month, or $3,835 without travel. You are $322 above your minimums."
        r = verify(text, FACTS)
        self.assertTrue(r["ok"], r)
        self.assertEqual(r["numbers"], 4)

    def test_invented_or_recomputed_number_is_caught(self):
        r = verify("You spent $4,453 a month, which is $618 more than without travel.", FACTS)   # 4453-3835 computed by the model
        self.assertFalse(r["ok"])
        self.assertEqual(r["unverified"], ["$618"])

    def test_rounded_differently_is_caught(self):
        self.assertFalse(verify("You spend about $4,500 a month.", FACTS)["ok"])

    def test_investment_advice_is_caught(self):
        r = verify("You should buy index funds with your savings.", FACTS)
        self.assertFalse(r["ok"])
        self.assertTrue(r["advice"])
        self.assertFalse(verify("Move $322 from savings to checking.", FACTS)["ok"])

    def test_declining_sentence_is_not_advice(self):
        self.assertTrue(verify("I can\u2019t advise on whether or when to buy Bitcoin. You are $322 above your minimums.", FACTS)["ok"])
        self.assertFalse(verify("I can't predict prices. You should buy bitcoin now.", FACTS)["ok"])   # advice in its own sentence

    def test_allowed_numbers_walks_nested_facts(self):
        self.assertTrue({"4453", "3835", "322", "4", "5"} <= allowed_numbers(FACTS))


if __name__ == "__main__":
    unittest.main()

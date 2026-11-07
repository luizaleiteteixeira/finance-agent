"""E3: the deterministic tools against answers worked out by hand.

    .venv/bin/python -m unittest discover tests
"""

import unittest
from datetime import date
from decimal import Decimal as D

from agent.tools import apply_splits, complete_months, counts_for_month, coverage, spending_by_month


class Coverage(unittest.TestCase):
    def test_overlap_of_bank_and_card_statements(self):
        rec = [
            {"kind": "checking", "period": "2026-04-22..2026-05-19"},
            {"kind": "checking", "period": "2026-05-20..2026-06-18"},
            {"kind": "card", "period": "closing 2026-05-17"},   # covers 2026-04-18..05-17
            {"kind": "card", "period": "closing 2026-06-17"},
        ]
        self.assertEqual(coverage(rec), (date(2026, 4, 22), date(2026, 6, 17)))

    def test_card_closing_in_january_and_on_the_31st(self):
        self.assertEqual(coverage([{"kind": "card", "period": "closing 2026-01-31"}])[0], date(2025, 12, 29))

    def test_complete_months(self):
        self.assertEqual(complete_months(date(2026, 4, 29), date(2026, 10, 17)),
                         ["2026-05", "2026-06", "2026-07", "2026-08", "2026-09"])
        self.assertEqual(complete_months(date(2026, 5, 1), date(2026, 5, 31)), ["2026-05"])
        self.assertEqual(complete_months(date(2026, 5, 2), date(2026, 5, 31)), [])


class Spending(unittest.TestCase):
    rows = [
        # May: rent 4,500 out, roommate pays 2,250 back -> housing net 2,250
        {"date": "2026-05-01", "amount": "-2000.00", "category": "housing"},
        {"date": "2026-05-01", "amount": "-2500.00", "category": "housing"},
        {"date": "2026-05-03", "amount": "2250.00", "category": "housing"},
        {"date": "2026-05-10", "amount": "-12.34", "category": "dining"},
        {"date": "2026-05-11", "amount": "-0.66", "category": "dining"},
        # Not spending: salary, card payment, an event paid and reimbursed
        {"date": "2026-05-15", "amount": "3000.00", "category": "income"},
        {"date": "2026-05-20", "amount": "-500.00", "category": "transfer"},
        {"date": "2026-05-21", "amount": "-4145.00", "category": "reimbursable"},
        # June: friends pay back a trip I paid in May -> travel net negative in June
        {"date": "2026-05-25", "amount": "-928.00", "category": "travel"},
        {"date": "2026-06-02", "amount": "464.00", "category": "travel"},
        {"date": "2026-06-05", "amount": "-100.00", "category": "dining"},
        # Partial month
        {"date": "2026-07-01", "amount": "-999.00", "category": "dining"},
    ]

    def setUp(self):
        self.r = spending_by_month(self.rows, date(2026, 5, 1), date(2026, 7, 10))
        self.m = {x["month"]: x for x in self.r["months"]}

    def test_net_gross_and_paidback(self):
        may = self.m["2026-05"]
        self.assertEqual(may["gross"]["housing"], D("4500.00"))
        self.assertEqual(may["paidback"]["housing"], D("2250.00"))
        self.assertEqual(may["net"]["housing"], D("2250.00"))
        self.assertEqual(may["net"]["dining"], D("13.00"))          # cents add up exactly
        self.assertEqual(may["total_net"], D("3191.00"))            # 2250 + 13 + 928

    def test_not_spending_is_excluded(self):
        for c in ("income", "transfer", "reimbursable"):
            self.assertNotIn(c, self.r["categories"])

    def test_late_payback_makes_a_negative_month(self):
        self.assertEqual(self.m["2026-06"]["net"]["travel"], D("-464.00"))

    def test_partial_month_excluded_from_average(self):
        self.assertTrue(self.m["2026-07"]["partial"])
        self.assertEqual(self.r["complete_months"], ["2026-05", "2026-06"])
        # dining: May 13.00, June 100.00 -> 56.50 (July's 999 ignored)
        self.assertEqual(self.r["avg_net"]["dining"], D("56.50"))
        # total: May 3191.00, June -364.00 -> 1413.50
        self.assertEqual(self.r["avg_total_net"], D("1413.50"))

    def test_order_is_by_average_cost(self):
        self.assertEqual(self.r["categories"][0], "housing")


class MonthRule(unittest.TestCase):
    def test_rent_paid_at_month_end_counts_for_next_month(self):
        self.assertEqual(counts_for_month("2026-04-29", "next_if_day>=25"), "2026-05")
        self.assertEqual(counts_for_month("2026-12-30", "next_if_day>=25"), "2027-01")
        self.assertEqual(counts_for_month("2026-06-01", "next_if_day>=25"), "2026-06")
        self.assertEqual(counts_for_month("2026-04-29"), "2026-04")

    def test_month_field_overrides_date(self):
        r = spending_by_month([{"date": "2026-04-29", "month": "2026-05", "amount": "-10", "category": "housing"}])
        self.assertEqual(r["months"][0]["month"], "2026-05")


class Split(unittest.TestCase):
    def test_cap_per_month_then_rest(self):
        rules = [{"id": "v", "split": {"cap_per_month": 2250, "rest": "transfer", "estimate": True}}]
        rows = [
            {"date": "2026-06-04", "amount": "2273.29", "category": "housing", "rule": "v"},
            {"date": "2026-06-16", "amount": "2500.00", "category": "housing", "rule": "v"},
            {"date": "2026-07-02", "amount": "1000.00", "category": "housing", "rule": "v"},
            {"date": "2026-07-03", "amount": "-5.00", "category": "dining", "rule": ""},
        ]
        out, est = apply_splits(rows, rules)
        got = sorted((r["date"], r["category"], r["amount"]) for r in out)
        self.assertEqual(got, [
            ("2026-06-04", "housing", "2250.00"), ("2026-06-04", "transfer", "23.29"),
            ("2026-06-16", "transfer", "2500.00"),
            ("2026-07-02", "housing", "1000.00"), ("2026-07-03", "dining", "-5.00")])
        self.assertEqual(est, {"2026-06", "2026-07"})
        total_in = sum(float(r["amount"]) for r in rows); total_out = sum(float(r["amount"]) for r in out)
        self.assertAlmostEqual(total_in, total_out)   # splitting never creates or loses money


if __name__ == "__main__":
    unittest.main()

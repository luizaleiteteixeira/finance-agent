"""month_detail, worked out by hand."""

import unittest
from decimal import Decimal as D

from agent.tools import month_detail

ROWS = [
    {"date": "2026-09-03", "amount": "-100.00", "category": "groceries", "pattern": "^TRADER\\ JOE", "description": "TRADER JOE S"},
    {"date": "2026-09-10", "amount": "-50.00", "category": "groceries", "pattern": "^TRADER\\ JOE", "description": "TRADER JOE S"},
    {"date": "2026-09-10", "amount": "-80.00", "category": "dining", "pattern": "^CAFE", "description": "CAFE"},
    {"date": "2026-09-12", "amount": "30.00", "category": "dining", "pattern": "^Zelle\\ payment\\ from\\ A", "description": "Zelle from A"},
    {"date": "2026-09-15", "amount": "3000.00", "category": "income", "pattern": "^PAYROLL", "description": "PAYROLL"},
    {"date": "2026-08-28", "amount": "-2000.00", "category": "housing", "month": "2026-09", "pattern": "^RENT", "description": "RENT"},
    {"date": "2026-08-05", "amount": "-200.00", "category": "groceries", "pattern": "^TRADER\\ JOE", "description": "TRADER JOE S"},
    {"date": "2026-08-20", "amount": "-100.00", "category": "dining", "pattern": "^CAFE", "description": "CAFE"},
]


class TestMonthDetail(unittest.TestCase):
    def setUp(self):
        self.d = month_detail(ROWS, "2026-09", ["2026-08"], {"groceries": D("200"), "dining": D("100")}, D("300"))

    def test_categories_net_with_average(self):
        self.assertEqual([(c["category"], c["net"], c["avg"]) for c in self.d["categories"]],
                         [("housing", D("2000.00"), None), ("groceries", D("150.00"), D("200")), ("dining", D("50.00"), D("100"))])
        self.assertEqual(self.d["total"], D("2200.00"))   # income is not spending

    def test_rent_paid_early_counts_on_day_one(self):
        pace = self.d["pace"]["this"]
        self.assertEqual(pace[0], D("2000.00"))           # day 1: rent from Aug 28
        self.assertEqual(pace[2], D("2100.00"))           # day 3: + groceries
        self.assertEqual(pace[9], D("2230.00"))           # day 10: + 50 + 80
        self.assertEqual(pace[11], D("2200.00"))          # day 12: friend paid back 30
        self.assertEqual(pace[30], D("2200.00"))

    def test_typical_month_from_full_months(self):
        typ = self.d["pace"]["typical"]
        self.assertEqual((typ[3], typ[4], typ[19], typ[30]), (D("0.00"), D("200.00"), D("300.00"), D("300.00")))

    def test_merchants_and_biggest(self):
        self.assertEqual([(m["merchant"], m["net"], m["n"]) for m in self.d["merchants"]],
                         [("RENT", D("2000.00"), 1), ("TRADER JOE", D("150.00"), 2), ("CAFE", D("80.00"), 1)])
        self.assertEqual([b["amount"] for b in self.d["biggest"]], [D("-2000.00"), D("-100.00"), D("-80.00"), D("-50.00")])


if __name__ == "__main__":
    unittest.main()

"""Venmo statements: their own CSV shape; payments paid from a bank or card are not counted twice."""

import unittest
from decimal import Decimal

from agent.importers import is_venmo, parse_venmo

# The shape of Venmo's monthly statement CSV; names and amounts are made up.
SAMPLE = """Account Statement - (@Test-User) ,,,,,,,,,,,,,,,,,,,,,
Account Activity,,,,,,,,,,,,,,,,,,,,,
,ID,Datetime,Type,Status,Note,From,To,Amount (total),Amount (tip),Amount (tax),Amount (fee),Tax Rate,Tax Exempt,Funding Source,Destination,Beginning Balance,Ending Balance,Statement Period Venmo Fees,Terminal Location,Year to Date Venmo Fees,Disclaimer
,,,,,,,,,,,,,,,,$0.00,,,,,
,4001,2026-05-03T18:22:10,Payment,Complete,rent may,Alex R,Test User,+ $1150.00,,0,,0,,,Venmo balance,,,,Venmo,,
,4002,2026-05-04T10:00:00,Standard Transfer,Issued,,,,- $1150.00,,,- $0.00,,,,BANK OF AMERICA *1234,,,,,,
,4003,2026-05-10T20:15:00,Payment,Complete,pizza 🍕,Test User,Sam P,- $18.50,,0,,0,,Venmo balance,,,,,Venmo,,
,4004,2026-05-12T09:00:00,Payment,Complete,concert tickets,Test User,Jo K,- $60.00,,0,,0,,BANK OF AMERICA *1234,,,,,Venmo,,
,4005,2026-05-20T09:00:00,Payment,Failed,,Test User,Jo K,- $5.00,,0,,0,,Venmo balance,,,,,Venmo,,
,,,,,,,,,,,,,,,,,$0.00,,,,
"""


class TestVenmo(unittest.TestCase):
    def test_reads_venmo_statement(self):
        self.assertTrue(is_venmo(SAMPLE))
        rows, skipped = parse_venmo(SAMPLE.encode())
        self.assertEqual(skipped, 1)                                # paid from the bank: already on that statement
        self.assertEqual([(r["date"], r["amount"]) for r in rows],
                         [("2026-05-03", Decimal("1150.00")), ("2026-05-04", Decimal("-1150.00")), ("2026-05-10", Decimal("-18.50"))])
        self.assertEqual(rows[0]["description"], "VENMO PAYMENT FROM Alex R")
        self.assertEqual(rows[0]["memo"], "rent may")
        self.assertIn("TRANSFER TO BANK OF AMERICA", rows[1]["description"])
        self.assertEqual(rows[2]["memo"], "pizza 🍕")

    def test_a_bank_csv_is_not_taken_for_venmo(self):
        self.assertFalse(is_venmo("Date,Description,Amount\n08/03/2026,TRADER JOES,-68.68\n"))


if __name__ == "__main__":
    unittest.main()

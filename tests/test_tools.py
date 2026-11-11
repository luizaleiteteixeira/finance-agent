"""E3: the deterministic tools against answers worked out by hand.

    .venv/bin/python -m unittest discover tests
"""

import unittest
from datetime import date
from decimal import Decimal as D

from agent.tools import apply_splits, complete_months, counts_for_month, coverage, spending_by_month, travel_breakdown, trip_fit, by_trip_month, goal_status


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



class TripFit(unittest.TestCase):
    base = dict(checking="2515.19", savings="13379.25", investments="55000", card_owed="3072.71",
                floors={"bofa_checking": 2500, "bofa_savings": 10000},
                monthly_inflow=5000, monthly_spending="3835.00", start_month="2026-11", horizon=2)

    def test_fits_by_hand(self):
        # cash now = 2515.19 + 13379.25 - 3072.71 = 12821.73; surplus 1165/month
        # Nov +1165 = 13986.73; Dec +1165 - 2000 = 13151.73; Jan 14316.73; Feb 15481.73
        r = trip_fit(**self.base, cost=2000, trip_month="2026-12")
        self.assertEqual(r["cash_now"], D("12821.73"))
        self.assertEqual(r["cash_after_trip"], D("13151.73"))
        self.assertEqual(r["margin_after_trip"], D("651.73"))
        self.assertEqual(r["lowest"]["cash"], D("13151.73"))
        self.assertTrue(r["fits"])
        self.assertEqual(r["investments"], D("55000"))     # never touched

    def test_does_not_fit_and_when_it_would(self):
        # $5,000 in Dec: 13986.73 + 1165 - 5000 = 10151.73 < 12500 -> shortfall 2348.27
        r = trip_fit(**self.base, cost=5000, trip_month="2026-12")
        self.assertFalse(r["fits"])
        self.assertEqual(r["shortfall"], D("2348.27"))
        # needs 12821.73 + 1165*n - 5000 >= 12500 -> n >= 4.02 -> 5 months counted from Nov = March
        self.assertEqual(r["wait_until"], "2027-03")

    def test_trip_in_the_past_never_fits(self):
        self.assertFalse(trip_fit(**self.base, cost=1, trip_month="2026-10")["fits"])



class Travel(unittest.TestCase):
    rows = [
        {"date": "2026-09-27", "amount": "-1499.03", "category": "travel", "description": "COPA AIR 2300068739831COPAAIR.COM FL",
         "memo": "LUIZA LEITETEIXEIRA 12/05 SFO/PTY ONEWAY"},
        {"date": "2026-06-06", "amount": "-768.80", "category": "travel", "description": "AMERICAN AIR0012349065882FORT WORTH TX",
         "memo": "TEIXEIRA/LUI 06/19 SFO/ORD RNDTRP ORD/SFO"},
        {"date": "2026-12-20", "amount": "-300.00", "category": "travel", "description": "COPA AIR X", "memo": "LUIZA 01/03 PTY/SFO ONEWAY"},
        {"date": "2026-08-23", "amount": "-6957.81", "category": "travel", "description": "AIRBNB * HMARZDSH9F AIRBNB.COM CA", "memo": ""},
        {"date": "2026-08-26", "amount": "464.00", "category": "travel", "description": "Zelle payment from X", "memo": ""},
        {"date": "2026-05-18", "amount": "-64.95", "category": "travel", "description": "ALFIE RESTAURANT 11000", "memo": "232,273.00 MNT"},
        {"date": "2026-05-18", "amount": "-10.00", "category": "dining", "description": "COPA AIR lounge", "memo": ""},
    ]

    def test_kinds_and_prepaid(self):
        r = travel_breakdown(self.rows, today="2026-11-06")
        m = {x["month"]: x for x in r["months"]}
        self.assertEqual(m["2026-08"]["lodging"], D("6957.81"))
        self.assertEqual(m["2026-08"]["paidback"], D("-464.00"))
        self.assertEqual(m["2026-08"]["net"], D("6493.81"))
        self.assertEqual(m["2026-05"]["on_trip"], D("64.95"))          # dining row ignored
        f = {x["route"]: x for x in r["flights"]}
        self.assertEqual(f["SFO/PTY"]["travel_date"], "2026-12-05")
        self.assertTrue(f["SFO/PTY"]["upcoming"])
        self.assertFalse(f["SFO/ORD"]["upcoming"])
        self.assertEqual(f["PTY/SFO"]["travel_date"], "2027-01-03")    # flight dated before purchase -> next year
        self.assertEqual(r["prepaid_upcoming"], D("1799.03"))



class TripMonth(unittest.TestCase):
    def test_flights_and_hotels_move_to_trip_month(self):
        rows = [
            {"date": "2026-09-27", "amount": "-1499.03", "category": "travel", "description": "COPA AIR 23",
             "memo": "LUIZA LEITETEIXEIRA 12/05 SFO/PTY ONEWAY"},
            {"date": "2026-08-01", "amount": "-240.07", "category": "travel", "description": "COURTYARD SEDONA",
             "memo": "ARRIVAL DATE 07/31/26"},
            {"date": "2026-08-23", "amount": "-6957.81", "category": "travel", "description": "AIRBNB * H", "memo": ""},
            {"date": "2026-09-27", "amount": "-20.00", "category": "dining", "description": "COPA AIR", "memo": "LUIZA 12/05 SFO/PTY"},
        ]
        got = [r.get("month") for r in by_trip_month(rows)]
        self.assertEqual(got, ["2026-12", "2026-07", "2026-08", None])
        r = spending_by_month(by_trip_month(rows))
        self.assertEqual({m["month"] for m in r["months"]}, {"2026-07", "2026-08", "2026-09", "2026-12"})



class Spread(unittest.TestCase):
    def test_house_and_paybacks_spread_over_trip_months_to_the_cent(self):
        rules = [{"id": "house", "trip_months": ["2027-01", "2027-02"]}]
        rows = [{"date": "2026-08-23", "amount": "-6957.81", "category": "travel", "rule": "house", "description": "AIRBNB", "memo": ""},
                {"date": "2026-08-26", "amount": "464.00", "category": "travel", "rule": "house", "description": "Zelle", "memo": ""}]
        out = by_trip_month(rows, rules)
        self.assertEqual([(r["month"], r["amount"]) for r in out],
                         [("2027-01", "-3478.91"), ("2027-02", "-3478.90"), ("2027-01", "232.00"), ("2027-02", "232.00")])
        self.assertEqual(sum(D(r["amount"]) for r in out), D("-6493.81"))   # nothing created or lost



class Goal(unittest.TestCase):
    base = dict(floors={"bofa_checking": 2500, "bofa_savings": 10000}, monthly_inflow=5000, monthly_spending="3835.30")

    def test_tight_and_months_to_cushion(self):
        # cash 12821.73, margin 321.73 < 3835.30 -> tight; need 3513.57 / surplus 1164.70 = 3.02 -> 4 months
        r = goal_status(checking="2515.19", savings="13379.25", card_owed="3072.71", **self.base)
        self.assertEqual(r["status"], "tight")
        self.assertEqual(r["margin"], D("321.73"))
        self.assertEqual(r["months_to_cushion"], 4)
        self.assertTrue(r["per_account"]["savings"]["ok"])
        self.assertTrue(r["per_account"]["checking"]["ok"])

    def test_behind_and_on_track(self):
        self.assertEqual(goal_status(checking=2000, savings=9000, card_owed=0, **self.base)["status"], "behind")
        self.assertEqual(goal_status(checking=5000, savings=12000, card_owed=0, **self.base)["status"], "on_track")

    def test_no_surplus_never_reaches_cushion(self):
        r = goal_status(checking=2600, savings=10000, card_owed=0, floors=self.base["floors"],
                        monthly_inflow=3000, monthly_spending=3500)
        self.assertIsNone(r["months_to_cushion"])



class MerchantKey(unittest.TestCase):
    def test_processor_prefix_is_never_a_whole_key(self):
        import re
        from review.app import suggest_pattern
        k = suggest_pattern("PAYPAL *8HJ2KD")
        self.assertTrue(re.search(k, "PAYPAL *8HJ2KD"))
        self.assertFalse(re.search(k, "PAYPAL *JMSTUDIO"))      # a different PayPal merchant
        k = suggest_pattern("AMAZON MKTPL*BY9FK5B10 Amzn.com/billWA")   # a marketplace: the brand is the key
        self.assertTrue(re.search(k, "AMZN Mktp US*R83LM2", re.I) and re.search(k, "AMAZON.COM*2K4X9", re.I))
        self.assertFalse(re.search(k, "AMAZON PRIME*1A2B3", re.I))
        self.assertFalse(re.search(suggest_pattern("SQ *ARTIS COFFEE"), "SQ *1951 COFFEE COMPA"))


if __name__ == "__main__":
    unittest.main()

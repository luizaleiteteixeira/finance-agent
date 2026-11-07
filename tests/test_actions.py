"""Ranked next actions: rules and ranking against hand-built inputs."""

import unittest

from agent.actions import candidates, rank

GOAL_TIGHT = {"status": "tight", "margin": "321.73", "floor": "12500.00", "usual_spending": "3835.30"}
SPEND = {"months": [{"month": "2026-08", "partial": False, "net": {"shopping": "233", "dining": "250"}},
                    {"month": "2026-09", "partial": False, "net": {"shopping": "1910", "dining": "260"}},
                    {"month": "2026-10", "partial": True, "net": {"shopping": "5000", "dining": "10"}}],
         "avg_net": {"shopping": "618.02", "dining": "254.92"}}


def build(**kw):
    args = dict(goal=GOAL_TIGHT, spending=SPEND, pending_refunds=[{"id": "copa", "amount": "1245.03", "what": "Copa ticket"}],
                unchecked_ai=221, estimated_months=["2026-05"], statements_end="2026-10-17", today="2026-11-07",
                labels={"shopping": "Shopping"})
    args.update(kw)
    return candidates(**args)


class Actions(unittest.TestCase):
    def test_rules_fire_with_numbers_from_inputs(self):
        ids = {a["id"] for a in build()}
        self.assertEqual(ids, {"refund:copa", "goal:tight", "spike:2026-09:shopping", "review:unchecked",
                               "data:estimate", "data:stale:2026-10-17"})
        spike = next(a for a in build() if a["id"].startswith("spike"))
        self.assertEqual(spike["title"], "Look at Shopping in Sep 2026")        # partial October ignored
        self.assertIn("$1,910", spike["reason"]); self.assertIn("$618", spike["reason"])

    def test_ranking_top3_money_first(self):
        top, live = rank(build(), {}, "2026-11-07")
        self.assertEqual([a["id"] for a in top], ["refund:copa", "goal:tight", "spike:2026-09:shopping"])
        self.assertEqual(live, 6)

    def test_done_dismissed_snoozed(self):
        state = {"refund:copa": {"status": "done"}, "goal:tight": {"status": "snoozed", "until": "2026-11-14"},
                 "spike:2026-09:shopping": {"status": "dismissed"}}
        top, _ = rank(build(), state, "2026-11-07")
        self.assertEqual(top[0]["id"], "data:stale:2026-10-17")
        top, _ = rank(build(), state, "2026-11-15")                       # snooze over
        self.assertEqual(top[0]["id"], "goal:tight")

    def test_on_track_and_fresh_data_quiet(self):
        acts = build(goal={"status": "on_track", "margin": "9000", "floor": "12500", "usual_spending": "3835"},
                     pending_refunds=[], unchecked_ai=0, estimated_months=[], statements_end="2026-11-01")
        self.assertEqual([a["id"] for a in acts], ["spike:2026-09:shopping"])


if __name__ == "__main__":
    unittest.main()

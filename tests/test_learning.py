"""Learning from each review answer, the context guardrail, and approve-all-similar."""

import copy
import unittest

from agent.guardrails import needs_context
from cloud.store import CloudStore
from review.app import handle
from tests.test_cloud import FakeDb


def store(user="user-a"):
    return CloudStore.for_user(FakeDb(user), "demo")


class TestGuardrail(unittest.TestCase):
    def test_detects_context_dependent(self):
        self.assertEqual(needs_context({"description": 'Zelle payment from A FRIEND for "ski"', "memo": ""}), "p2p")
        self.assertEqual(needs_context({"description": "COPA AIR 2300068739831COPAAIR.COM FL", "memo": ""}), "airline")
        self.assertEqual(needs_context({"description": "SOUTHWES 5262409891061800-435-9792 TX", "memo": ""}), "airline")
        self.assertIsNone(needs_context({"description": "AIRBNB * HM123 SAN FRANCISCO", "memo": ""}))
        self.assertIsNone(needs_context({"description": "TRADER JOE S #123 BERKELEY CA", "memo": ""}))

    def test_confident_ai_on_p2p_goes_to_review(self):
        st = store()
        t = copy.deepcopy(st.txns[0])
        t.update(txn_id="zz1", description='Zelle payment from A FRIEND for "ski"', memo="")
        st.txns = st.txns + [t]
        st.preds = {**st.preds, "zz1": {"txn_id": "zz1", "category": "travel", "confidence": "high", "reason": "ski"}}
        row = next(r for r in st.resolve() if r["txn_id"] == "zz1")
        self.assertEqual(row["src"], "ai_medium")


class TestLearning(unittest.TestCase):
    def setUp(self):
        FakeDb.tables = {}

    def _review_rows(self, st):
        return [t for t in st.resolve() if t["src"] in ("ai_medium", "ai_low")]

    def test_answer_becomes_memory_and_files_similar(self):
        st = store()
        rows = self._review_rows(st)
        # a merchant that appears more than once in the queue and is not context-dependent
        by_key = {}
        for t in rows:
            if not needs_context(t):
                by_key.setdefault(t["pattern"], []).append(t)
        group = next((g for g in by_key.values() if len(g) >= 2), None)
        if group is None:
            self.skipTest("no repeated merchant in the demo review queue")
        t, cat = group[0], group[0]["category"] or "shopping"
        code, out = handle(st, "POST", "/api/decide", {"txn_id": t["txn_id"], "category": cat})
        self.assertEqual(code, 200)
        L = out["learned"]
        self.assertTrue(L["rule"].startswith("auto_"))
        after = {r["txn_id"]: r for r in store().resolve()}
        for other in group[1:]:
            self.assertEqual(after[other["txn_id"]]["category"], cat)
            self.assertIn(after[other["txn_id"]]["src"], ("memory", "ai_medium"))

    def test_soft_rule_hardens_after_two_confirmations_and_undo_removes_it(self):
        st = store()
        t = copy.deepcopy(st.txns[0])
        extra = []
        for i in range(4):
            x = copy.deepcopy(t)
            x.update(txn_id=f"zp{i}", description=f'Zelle payment from SAME PERSON for "rent {i}"', memo="")
            extra.append(x)
        base_txns, base_preds = st.txns, st.preds
        preds = {x["txn_id"]: {"txn_id": x["txn_id"], "category": "transfer", "confidence": "low", "reason": "p2p"} for x in extra}

        def fresh():
            s = store()
            s.txns, s.preds = base_txns + extra, {**base_preds, **preds}
            return s
        L = fresh().decide("zp0", "housing")
        self.assertTrue(L["soft"])                                   # p2p: suggest only
        self.assertEqual(sorted(L["to_approve"]), ["zp1", "zp2", "zp3"])
        row = {r["txn_id"]: r for r in fresh().resolve()}["zp1"]
        self.assertEqual((row["category"], row["src"]), ("housing", "ai_medium"))
        fresh().decide("zp1", "housing")                              # confirmation 1
        fresh().decide("zp2", "housing")                              # confirmation 2: now files
        self.assertEqual({r["txn_id"]: r for r in fresh().resolve()}["zp3"]["src"], "memory")
        fresh().undo("zp0")                                           # confirmed rules survive an undo
        self.assertTrue(any(r["id"] == L["rule"] for r in fresh().memory()["rules"]))

    def test_undo_removes_unconfirmed_learned_rule(self):
        st = store()
        t = next(t for t in st.resolve() if not needs_context(t))
        L = st.decide(t["txn_id"], "other")
        self.assertTrue(any(r["id"] == L["rule"] for r in store().memory()["rules"]))
        store().undo(t["txn_id"])
        self.assertFalse(any(r["id"] == L["rule"] for r in store().memory()["rules"]))

    def test_only_this_one_does_not_learn(self):
        st = store()
        t = st.resolve()[0]
        code, out = handle(st, "POST", "/api/decide", {"txn_id": t["txn_id"], "category": "other", "learn": False})
        self.assertEqual((code, out["learned"]), (200, None))
        self.assertEqual(store().memory()["rules"], [])

    def test_keep_mine_is_remembered_in_state(self):
        st = store()
        t = st.resolve()[0]
        handle(st, "POST", "/api/action", {"id": f"keep:{t['txn_id']}:dining", "status": "dismissed"})
        self.assertIn(f"keep:{t['txn_id']}:dining", handle(store(), "GET", "/api/state", None)[1]["kept"])

    def test_audit_groups_by_merchant_and_checks_in_one_go(self):
        st = store()
        groups = handle(st, "GET", "/api/audit", None)[1]["groups"]
        self.assertTrue(groups)
        total = sum(g["n"] for g in groups)
        self.assertEqual(total, sum(1 for t in st.resolve() if t["src"] == "ai_high" and not t["marketplace"]))
        self.assertEqual([g["n"] for g in groups], sorted((g["n"] for g in groups), reverse=True))
        g = groups[0]
        code, out = handle(st, "POST", "/api/decide-many", {"txn_ids": g["txn_ids"], "category": "other", "learn": "once"})
        self.assertEqual((code, out["approved"]), (200, g["n"]))
        after = {t["txn_id"]: t for t in store().resolve()}
        self.assertTrue(all(after[x]["src"] == "you" and after[x]["category"] == "other" for x in g["txn_ids"]))
        rules = [r for r in store().memory()["rules"] if r.get("auto")]
        self.assertEqual(len(rules), 1)          # one rule for the merchant, not one per transaction
        left = handle(store(), "GET", "/api/audit", None)[1]["groups"]
        self.assertEqual(sum(x["n"] for x in left), total - g["n"])

    def test_decide_many_validates(self):
        st = store()
        self.assertEqual(handle(st, "POST", "/api/decide-many", {"txn_ids": ["nope"], "category": "other"})[0], 400)
        ids = [t["txn_id"] for t in st.resolve()[:3]]
        code, out = handle(st, "POST", "/api/decide-many", {"txn_ids": ids, "category": "other"})
        self.assertEqual((code, out["approved"]), (200, 3))



class TestMarketplacesAndConventions(unittest.TestCase):
    """Second user test (my father): marketplaces learned as many merchants, and learned answers that kept
    waiting for a ✓ in every new month."""

    def setUp(self):
        FakeDb.tables = {}

    def add(self, st, rows):
        """rows: (txn_id, description, AI category, AI confidence)."""
        base = st.txns[0]
        st.txns = st.txns + [{**copy.deepcopy(base), "txn_id": i, "description": d, "memo": ""} for i, d, _, _ in rows]
        st.preds = {**st.preds, **{i: {"txn_id": i, "category": c, "confidence": conf, "reason": "test"} for i, _, c, conf in rows}}
        return st

    def row(self, st, txn_id):
        return next(r for r in st.resolve() if r["txn_id"] == txn_id)

    def test_marketplace_is_shopping_and_one_answer_changes_only_that_purchase(self):
        st = self.add(store(), [("m1", "MERCADOLIVRE*3PRODUTOS", "home_supplies", "medium"),
                                ("m2", "MERCADO LIVRE*MERCADOLIV", "other", "low"),
                                ("m3", "PAG*MERCADOLIVRE", "shopping", "high")])
        for i in ("m1", "m2", "m3"):
            r = self.row(st, i)
            self.assertEqual((r["category"], r["src"], r["marketplace"]), ("shopping", "ai_high", "Mercado Livre"))
        n_rules = len(st.memory()["rules"])
        code, out = handle(st, "POST", "/api/decide", {"txn_id": "m1", "category": "home_supplies"})
        self.assertEqual((code, out["learned"]["marketplace"]), (200, "Mercado Livre"))
        self.assertEqual(len(st.memory()["rules"]), n_rules)                        # nothing learned
        self.assertEqual(self.row(st, "m2")["category"], "shopping")
        # the explicit choice: a default for every Mercado Livre purchase; m1 keeps my own answer
        code, _ = handle(st, "POST", "/api/rule/save", {"pattern": out["learned"]["pattern"], "category": "home_supplies"})
        self.assertEqual(code, 200)
        self.assertEqual([self.row(st, i)["category"] for i in ("m1", "m2", "m3")], ["home_supplies"] * 3)
        self.assertEqual(self.row(st, "m1")["src"], "you")

    def test_marketplaces_are_not_in_the_one_time_check(self):
        st = self.add(store(), [("m1", "AMAZON.COM*2K4X91ZB2", "shopping", "high")])
        groups = handle(st, "GET", "/api/audit", None)[1]["groups"]
        self.assertNotIn("m1", [i for g in groups for i in g["txn_ids"]])

    def test_overriding_the_ais_one_category_is_learned_for_good(self):
        st = self.add(store(), [(f"u{i}", f"UNIQLO USA 012{i}", "shopping", "high") for i in range(3)])
        out = handle(st, "POST", "/api/decide", {"txn_id": "u0", "category": "home_supplies"})[1]["learned"]
        self.assertFalse(out["soft"])
        self.assertEqual({self.row(st, f"u{i}")["src"] for i in (1, 2)}, {"memory"})

    def test_mixed_merchant_stays_a_suggestion_until_confirmed_once(self):
        st = self.add(store(), [("x0", "CORNER STORE #771", "groceries", "high"),
                                ("x1", "CORNER STORE #772", "shopping", "high"),
                                ("x2", "CORNER STORE #773", "groceries", "high")])
        out = handle(st, "POST", "/api/decide", {"txn_id": "x0", "category": "home_supplies"})[1]["learned"]
        self.assertEqual((out["soft"], out["why_soft"]), (True, "mixed"))
        self.assertEqual(self.row(st, "x1")["src"], "ai_medium")                    # suggested, pre-filled
        out = handle(st, "POST", "/api/decide", {"txn_id": "x1", "category": "home_supplies"})[1]["learned"]
        self.assertEqual((out["confirmed"], out["soft"]), (True, False))           # one ✓ is enough
        self.assertEqual(self.row(st, "x2")["src"], "memory")

    def test_marketplace_rule_of_thumb_own_category_or_ask(self):
        st = self.add(store(), [("m1", "AMAZON.COM*2K4X91ZB2", "home_supplies", "medium")])
        st.save_rubric({"marketplace": "own"})
        r = self.row(st, "m1")
        label = next(c["label"] for c in st.all_categories() if c["id"] == r["category"])
        self.assertEqual((label, r["src"]), ("Marketplace", "ai_high"))
        st.save_rubric({"marketplace": "ask"})
        r = self.row(st, "m1")
        self.assertEqual((r["category"], r["src"]), ("home_supplies", "ai_medium"))   # asked, AI's guess pre-filled
        st.save_rubric({"marketplace": "shopping"})
        self.assertEqual(self.row(st, "m1")["category"], "shopping")


if __name__ == "__main__":
    unittest.main()


class TestStartOver(unittest.TestCase):
    def test_start_over_sets_aside_and_brings_back(self):
        from tests.test_upload import Db
        Db.tables = {}
        st = CloudStore.for_user(Db("user-a"), "demo")
        q = [t for t in st.resolve() if t["src"] in ("ai_medium", "ai_low")][:3]
        for t in q:
            handle(st, "POST", "/api/decide", {"txn_id": t["txn_id"], "category": "shopping"})
        rules = len(st.memory()["rules"])
        self.assertEqual(st.start_over()["set_aside"], 3)
        st = CloudStore.for_user(Db("user-a"), "demo")
        self.assertEqual((st.decisions(), st.memory()["rules"]), ({}, []))
        handle(st, "POST", "/api/decide", {"txn_id": q[0]["txn_id"], "category": "home_supplies"})   # a new answer
        self.assertEqual(st.bring_back()["brought_back"], 2)
        st = CloudStore.for_user(Db("user-a"), "demo")
        self.assertEqual(st.decisions()[q[0]["txn_id"]]["category"], "home_supplies")   # the newer answer wins
        self.assertEqual(st.decisions()[q[1]["txn_id"]]["category"], "shopping")
        self.assertGreaterEqual(len(st.memory()["rules"]), rules)
        with self.assertRaises(ValueError):
            st.bring_back()


class TestUndoMany(unittest.TestCase):
    def test_undo_many_takes_back_answers_and_what_they_taught(self):
        FakeDb.tables = {}
        st = store()
        q = [t for t in st.resolve() if t["src"] in ("ai_medium", "ai_low") and not needs_context(t)][:4]
        for t in q:
            handle(st, "POST", "/api/decide", {"txn_id": t["txn_id"], "category": "home_supplies"})
        st = store()
        mine = [t for t in st.resolve() if t["src"] == "you"]
        self.assertEqual(len(mine), 4)
        self.assertTrue(all(t["decided_at"] for t in mine))
        code, out = handle(st, "POST", "/api/undo-many", {"txn_ids": [t["txn_id"] for t in q]})
        self.assertEqual((code, out["undone"]), (200, 4))
        st = store()
        self.assertEqual([t for t in st.resolve() if t["src"] == "you"], [])
        self.assertFalse([r for r in st.memory()["rules"] if r.get("from_txn") in {t["txn_id"] for t in q}])
        self.assertEqual(handle(st, "POST", "/api/undo-many", {"txn_ids": ["nope"]})[0], 400)


class TestApproveSelected(unittest.TestCase):
    def test_batch_saves_each_answer_with_its_own_category(self):
        FakeDb.tables = {}
        st = store()
        q = [t for t in st.resolve() if t["src"] in ("ai_medium", "ai_low") and t["category"]][:6]
        items = [{"txn_id": t["txn_id"], "category": t["category"]} for t in q]
        items[0]["category"] = "home_supplies"
        code, out = handle(st, "POST", "/api/decide-batch", {"items": items})
        self.assertEqual((code, out["approved"]), (200, 6))
        d = store().decisions()
        self.assertEqual({i["txn_id"]: d[i["txn_id"]]["category"] for i in items}, {i["txn_id"]: i["category"] for i in items})
        self.assertEqual(handle(st, "POST", "/api/decide-batch", {"items": [{"txn_id": q[0]["txn_id"], "category": "made_up"}]})[0], 400)


class TestTripMonth(unittest.TestCase):
    def test_chosen_trip_month_moves_travel_in_the_trip_view_only(self):
        FakeDb.tables = {}
        st = store()
        t = next(r for r in st.resolve() if r["category"] == "travel")
        self.assertIn("trip_month", t)
        target = "2027-03" if t["trip_month"] != "2027-03" else "2027-04"
        code, _ = handle(st, "POST", "/api/trip-month", {"txn_id": t["txn_id"], "month": target})
        self.assertEqual(code, 200)
        st = store()
        row = next(r for r in st.resolve() if r["txn_id"] == t["txn_id"])
        self.assertEqual((row["trip_month"], row["trip_month_chosen"]), (target, True))
        trip = handle(st, "GET", "/api/spending?view=trip", None)[1]
        paid = handle(st, "GET", "/api/spending?view=paid", None)[1]
        self.assertIn(target, [m["month"] for m in trip["travel"]["months"]] + [m["month"] for m in trip["months"]])
        self.assertNotIn(target, [m["month"] for m in paid["months"]])
        handle(st, "POST", "/api/trip-month", {"txn_id": t["txn_id"], "month": ""})          # back to the app's guess
        self.assertFalse(next(r for r in store().resolve() if r["txn_id"] == t["txn_id"])["trip_month_chosen"])
        self.assertEqual(handle(st, "POST", "/api/trip-month", {"txn_id": t["txn_id"], "month": "2026-13"})[0], 400)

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
        self.assertEqual(total, sum(1 for t in st.resolve() if t["src"] == "ai_high"))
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


if __name__ == "__main__":
    unittest.main()

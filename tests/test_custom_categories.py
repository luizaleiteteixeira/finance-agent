"""Naming "Other": a person's own categories, learned for next time, private to them."""

import copy
import unittest

from cloud.store import CloudStore
from review.app import handle
from tests.test_cloud import FakeDb


def store(user="user-a", extra=()):
    st = CloudStore.for_user(FakeDb(user), "demo")
    if extra:
        st.txns = st.txns + list(extra)
        st.preds = {**st.preds, **{t["txn_id"]: {"txn_id": t["txn_id"], "category": "other", "confidence": "low",
                                                   "reason": "unclear"} for t in extra}}
    return st


def vet_txns(base):
    out = []
    for i in range(3):
        t = copy.deepcopy(base)
        t.update(txn_id=f"vet{i}", description=f"BANFIELD PET HOSPITAL #{100 + i} OAKLAND CA", memo="", amount="-80.00")
        out.append(t)
    return out


class TestNameOther(unittest.TestCase):
    def setUp(self):
        FakeDb.tables = {}
        self.extra = vet_txns(store().txns[0])

    def test_naming_creates_a_category_files_it_and_learns(self):
        st = store(extra=self.extra)
        code, out = handle(st, "POST", "/api/category/name", {"txn_id": "vet0", "label": "Pets"})
        self.assertEqual((code, out["category"], out["label"]), (200, "c_pets", "Pets"))
        st2 = store(extra=self.extra)
        rows = {t["txn_id"]: t for t in st2.resolve()}
        self.assertEqual(rows["vet0"]["category"], "c_pets")
        self.assertEqual(rows["vet1"]["category"], "c_pets")            # next time: not Other
        self.assertEqual(rows["vet1"]["src"], "memory")
        cats = handle(st2, "GET", "/api/state", None)[1]["categories"]
        self.assertIn({"id": "c_pets", "label": "Pets", "description": "Your own category"}, cats)
        sp = handle(st2, "GET", "/api/spending", None)[1]
        self.assertTrue(any("c_pets" in m["net"] for m in sp["months"]))   # counts as spending

    def test_same_name_reuses_and_standard_names_map_to_standard(self):
        st = store(extra=self.extra)
        handle(st, "POST", "/api/category/name", {"txn_id": "vet0", "label": "Pets"})
        out = handle(store(extra=self.extra), "POST", "/api/category/name", {"txn_id": "vet2", "label": "  pets "})[1]
        self.assertEqual(out["category"], "c_pets")
        out = handle(store(extra=self.extra), "POST", "/api/category/name", {"txn_id": "vet2", "label": "Shopping"})[1]
        self.assertEqual(out["category"], "shopping")
        self.assertEqual(len(store().custom_categories()), 1)

    def test_lists_are_alphabetical_with_other_last_including_new_ones(self):
        handle(store(extra=self.extra), "POST", "/api/category/name", {"txn_id": "vet0", "label": "Pets"})
        labels = [c["label"] for c in handle(store(extra=self.extra), "GET", "/api/state", None)[1]["categories"]]
        self.assertEqual(labels[-1], "Other")
        self.assertEqual(labels[:-1], sorted(labels[:-1], key=str.lower))
        self.assertIn("Pets", labels)

    def test_private_to_the_person(self):
        handle(store(extra=self.extra), "POST", "/api/category/name", {"txn_id": "vet0", "label": "Pets"})
        self.assertEqual(store("user-b").custom_categories(), [])
        self.assertNotIn("c_pets", [c["id"] for c in handle(store("user-b"), "GET", "/api/state", None)[1]["categories"]])

    def test_refusals(self):
        st = store(extra=self.extra)
        self.assertEqual(handle(st, "POST", "/api/category/name", {"txn_id": "nope", "label": "Pets"})[0], 400)
        with self.assertRaises(ValueError):
            st.name_other("vet0", "x")
        code, out = handle(store(extra=self.extra), "POST", "/api/decide", {"txn_id": "vet0", "category": "c_unknown"})
        self.assertEqual(code, 400)


if __name__ == "__main__":
    unittest.main()

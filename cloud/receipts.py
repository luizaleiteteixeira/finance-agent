"""Receipts online: read a photo (agent/receipts.py), keep only what was read, in the person's account.

Every call runs with the person's own token, so RLS keeps receipts private (cloud/schema_v6.sql).
Visitors without an account see three made-up receipts (data/demo/receipts) to try the page.
"""

import json
import os
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path

from agent.receipts import breakdown, check, read, same
from cloud.store import check_budget, q

RECEIPTS_PER_DAY = 30
FIELDS = "id,store,store_read,date,currency,total,discount,tax,items,checked,note,created_at"
DEMO = Path(__file__).resolve().parent.parent / "data" / "demo" / "receipts"


def add(db, uid, image, mime):
    if not os.environ.get("OPENAI_API_KEY"):
        raise ValueError("Reading receipts needs the AI, which is not switched on.")
    since = (datetime.now(timezone.utc) - timedelta(days=1)).isoformat()
    if len(db.select("usage", "select=id&kind=eq.receipt&at=gte." + q(since))) >= RECEIPTS_PER_DAY:
        raise ValueError(f"You can read up to {RECEIPTS_PER_DAY} receipts a day; please continue tomorrow.")
    check_budget(db)
    from agent.llm_categorizer import client
    r, cost = read(image, mime, client())
    db.insert("usage", {"user_id": uid, "kind": "receipt", "cost_usd": round(cost, 6)})
    read_name = same(r["store"])[:60]   # learned names match however the AI capitalized the store
    known = db.select("receipt_store_names", "select=name&read_name=eq." + q(read_name))
    if known:   # a name the person gave this store before
        r["store"] = known[0]["name"]
    names = {x["read_name"]: x["name"] for x in db.select("receipt_item_names", "select=read_name,name&limit=5000")}
    for it in r["items"]:   # product names the person corrected before
        it["read"] = same(it["name"])[:80]
        it["name"] = names.get(it["read"], it["name"])
    db.insert("receipts", {"user_id": uid, "store": r["store"], "store_read": read_name, "date": r["date"], "currency": r["currency"],
                           "total": r["total"], "discount": r["discount"], "tax": r["tax"], "items": r["items"],
                           "checked": r["checked"], "note": r["note"]})
    return r


def listing(db):
    rows = db.select("receipts", f"select={FIELDS}&order=date.desc.nullslast,created_at.desc&limit=500")
    for r in rows:
        r["total"] = f"{float(r['total']):.2f}" if r.get("total") is not None else None
    groups = {g["product"]: g["grp"] for g in db.select("receipt_product_groups", "select=product,grp&limit=5000")}
    return {"receipts": rows, "breakdown": breakdown(rows), "groups": groups, "demo": False}


def demo():
    rows = []
    for f in sorted(DEMO.glob("*.json")):
        r = json.loads(f.read_text())
        rows.append({"id": f.stem, "store": r["store"], "date": r["date"], "currency": r["currency"], "total": r["total"],
                     "discount": "0.00", "tax": "0.00", "items": [{**i, "quantity": float(i["quantity"])} for i in r["items"]],
                     "checked": True, "note": None})
    return {"receipts": rows, "breakdown": breakdown(rows), "groups": {}, "demo": True}


def set_group(db, uid, body):
    """What some products count as ("Presunto"), for every receipt now and later; an empty group undoes it."""
    products = body.get("products")
    if not isinstance(products, list) or not 0 < len(products) <= 200:
        raise ValueError("Choose the products to group.")
    keys = sorted({same(p)[:80] for p in products if same(p)})
    group = " ".join(str(body.get("group") or "").split())[:60]
    if group:
        db.upsert("receipt_product_groups", [{"user_id": uid, "product": k, "grp": group} for k in keys], "user_id,product")
    else:
        for k in keys:
            db.delete("receipt_product_groups", "product=eq." + q(k))
    return {"ok": True, "products": len(keys), "group": group or None}


def _id(receipt_id):
    if not re.fullmatch(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}", str(receipt_id)):
        raise ValueError("Unknown receipt.")
    return receipt_id


def delete(db, receipt_id):
    db.delete("receipts", "id=eq." + _id(receipt_id))


def update(db, uid, body):
    """A person's corrections to a receipt. The arithmetic is checked again; a new store name can be
    applied to every receipt read with the same name, and remembered for the next ones."""
    rid = _id(body.get("id"))
    rows = db.select("receipts", f"select={FIELDS}&id=eq.{rid}")
    if not rows:
        raise ValueError("Unknown receipt.")
    old = rows[0]
    items = body.get("items", old["items"])
    if not isinstance(items, list) or len(items) > 200:
        raise ValueError("Products must be a list.")
    date = body.get("date", old["date"])
    if date and not re.fullmatch(r"20\d\d-\d\d-\d\d", str(date)):
        raise ValueError("Date must be YYYY-MM-DD.")
    fixed = check({"store": body.get("store", old["store"]), "date": date, "currency": old["currency"],
                   "items": [{"name": i.get("name"), "quantity": i.get("quantity", 1), "total": i.get("total"),
                              "unit": i.get("unit"), "unit_price": i.get("unit_price"), "read": i.get("read")}
                             for i in items if isinstance(i, dict)],
                   "discount": body.get("discount", old["discount"]), "tax": body.get("tax", old["tax"]),
                   "total": body.get("total", old["total"])})
    if fixed["store"] == "(store not read)":
        raise ValueError("Give the store a name.")
    values = {k: fixed[k] for k in ("store", "date", "items", "discount", "tax", "total", "checked", "note")}
    db.update("receipts", f"id=eq.{rid}", values)
    renamed = 0
    read_name = old.get("store_read") or old["store"]
    if fixed["store"] != old["store"] and body.get("all_from_store"):
        db.update("receipts", "store_read=eq." + q(read_name), {"store": fixed["store"]})
        db.upsert("receipt_store_names", {"user_id": uid, "read_name": read_name, "name": fixed["store"]},
                  "user_id,read_name")
        renamed = len(db.select("receipts", "select=id&store_read=eq." + q(read_name)))
    # Products renamed: remember each (read text -> my name) and apply it to my other receipts too.
    learned = {same(i["read"]): i["name"] for i in fixed["items"] if i.get("read") and same(i["name"]) != same(i["read"])}
    others = 0
    if learned:
        db.upsert("receipt_item_names", [{"user_id": uid, "read_name": k[:80], "name": v[:80]} for k, v in learned.items()],
                  "user_id,read_name")
        for row in db.select("receipts", "select=id,items&limit=500"):
            if row["id"] == rid:
                continue
            new = [{**i, "name": learned[same(i["read"])]} if i.get("read") and same(i["read"]) in learned
                   and i["name"] != learned[same(i["read"])] else i for i in row["items"]]
            if new != row["items"]:
                db.update("receipts", "id=eq." + row["id"], {"items": new})
                others += 1
    return {"ok": True, "checked": fixed["checked"], "note": fixed["note"], "renamed": renamed,
            "products_learned": len(learned), "other_receipts_updated": others}

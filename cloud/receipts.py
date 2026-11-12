"""Receipts online: read a photo (agent/receipts.py), keep only what was read, in the person's account.

Every call runs with the person's own token, so RLS keeps receipts private (cloud/schema_v6.sql).
Visitors without an account see three made-up receipts (data/demo/receipts) to try the page.
"""

import json
import os
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path

from agent.receipts import breakdown, read
from cloud.store import check_budget, q

RECEIPTS_PER_DAY = 30
FIELDS = "id,store,date,currency,total,discount,tax,items,checked,note,created_at"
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
    db.insert("receipts", {"user_id": uid, "store": r["store"], "date": r["date"], "currency": r["currency"],
                           "total": r["total"], "discount": r["discount"], "tax": r["tax"], "items": r["items"],
                           "checked": r["checked"], "note": r["note"]})
    return r


def listing(db):
    rows = db.select("receipts", f"select={FIELDS}&order=date.desc.nullslast,created_at.desc&limit=500")
    for r in rows:
        r["total"] = f"{float(r['total']):.2f}" if r.get("total") is not None else None
    return {"receipts": rows, "breakdown": breakdown(rows), "demo": False}


def demo():
    rows = []
    for f in sorted(DEMO.glob("*.json")):
        r = json.loads(f.read_text())
        rows.append({"id": f.stem, "store": r["store"], "date": r["date"], "currency": r["currency"], "total": r["total"],
                     "discount": "0.00", "tax": "0.00", "items": [{**i, "quantity": float(i["quantity"])} for i in r["items"]],
                     "checked": True, "note": None})
    return {"receipts": rows, "breakdown": breakdown(rows), "demo": True}


def delete(db, receipt_id):
    if not re.fullmatch(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}", str(receipt_id)):
        raise ValueError("Unknown receipt.")
    db.delete("receipts", "id=eq." + receipt_id)

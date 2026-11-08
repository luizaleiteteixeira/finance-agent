"""Upload one Bank of America PDF statement into the signed-in user's own dataset.

1. Read the PDF in memory (pypdf; the file itself is never stored).
2. Parse it with the same parser as the local app; refuse it unless it reconciles to the cent.
3. Categorize the new transactions with the LLM (strict schema, confidence) when the server has a
   key and today's budget allows; otherwise with the simple rules, marked low confidence so every
   row goes to review.
4. Save the statement totals and the transactions as this user (RLS).
"""

import os
import urllib.parse
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from pathlib import Path

from agent.import_bofa import ACCOUNTS, parse_statement, pdf_text_bytes, to_rows
from cloud.store import check_budget, q

UPLOADS_PER_DAY = 20
MAX_BYTES = 4 * 1024 * 1024
RUN_DIR = Path("/tmp/finance-agent-runs")


def safe_name(name):
    name = os.path.basename(urllib.parse.unquote(name or "statement.pdf"))
    return "".join(c for c in name if c.isalnum() or c in "._- ")[:120] or "statement.pdf"


def categorize(rows, use_llm, conventions=None):
    """{txn_id: {category, confidence, reason}}, cost."""
    if not use_llm:
        from agent.rules import categorize as rule
        return {r["txn_id"]: {"category": rule(r), "confidence": "low",
                              "reason": "Simple keyword rule (AI categorization is off); please check."}
                for r in rows}, 0.0
    from agent.llm_categorizer import BATCH, categorize_batch, client
    RUN_DIR.mkdir(parents=True, exist_ok=True)
    kinds = {v[0]: v[2] for v in ACCOUNTS.values()}
    batch_in = [{**r, "account_type": kinds[r["account_id"]]} for r in rows]
    batches = [batch_in[k:k + BATCH] for k in range(0, len(batch_in), BATCH)]
    cli = client()
    out, cost = {}, 0.0
    with ThreadPoolExecutor(max_workers=4) as pool:
        for good, c in pool.map(lambda b: categorize_batch(cli, b, "upload-online", RUN_DIR, conventions), batches):
            out.update(good)
            cost += c
    return out, cost


def upload(db, uid, data, filename):
    if not data or len(data) > MAX_BYTES:
        raise ValueError("Upload a PDF statement up to 4 MB.")
    if not data.startswith(b"%PDF"):
        raise ValueError("That file is not a PDF. Download the statement PDF from Bank of America and upload it.")
    since = (datetime.now(timezone.utc) - timedelta(days=1)).isoformat()
    if len(db.select("usage", "select=id&kind=eq.upload&at=gte." + q(since))) >= UPLOADS_PER_DAY:
        raise ValueError(f"You have uploaded {UPLOADS_PER_DAY} statements today; please continue tomorrow.")
    name = safe_name(filename)
    try:
        text = pdf_text_bytes(data)
    except ValueError:
        raise
    except Exception:
        raise ValueError("Could not read that PDF.") from None
    try:
        kind, parsed, check = parse_statement(text, name)
    except Exception:   # a recognized header but an unexpected layout
        raise ValueError("Could not read the transactions in this statement; nothing was saved.") from None
    if kind is None:
        raise ValueError("This doesn't look like a Bank of America checking, savings or Visa statement. "
                         "Only BofA PDF statements are supported for now.")
    if not check["ok"]:
        raise ValueError(f"The statement didn't reconcile (beginning balance + transactions ≠ ending balance), "
                         f"so nothing was saved. This can happen with an unusual layout.")
    if db.select("my_statements", f"select=kind&kind=eq.{kind}&period=eq.{q(check['period'])}"):
        raise ValueError(f"You already uploaded this {kind} statement ({check['period']}).")
    rows = to_rows(parsed)
    have = {r["txn_id"] for r in db.select("my_transactions", "select=txn_id&limit=20000")}
    new = [r for r in rows if r["txn_id"] not in have]

    use_llm = bool(os.environ.get("OPENAI_API_KEY")) and bool(new)
    if use_llm:
        try:
            check_budget(db)
        except ValueError:
            use_llm = False
    conventions = my_conventions(db)
    try:
        answers, cost = categorize(new, use_llm, conventions)
    except Exception as e:   # the AI is a convenience: never lose an upload because of it
        print(f"categorization failed, using rules: {type(e).__name__}: {e}", flush=True)
        use_llm = False
        answers, cost = categorize(new, False)

    db.insert("my_statements", {"user_id": uid, "kind": kind, "period": check["period"], "source": name,
                                "begin_amount": f"{check['begin']:.2f}", "end_amount": f"{check['end']:.2f}",
                                "sum_amount": f"{check['sum']:.2f}", "n": check["n"]})
    if new:
        db.upsert("my_transactions", [{
            "user_id": uid, "txn_id": r["txn_id"], "account_id": r["account_id"], "date": r["date"],
            "description": r["description"][:500], "memo": r["memo"][:500], "amount": r["amount"], "source": name,
            "category": answers[r["txn_id"]]["category"], "confidence": answers[r["txn_id"]]["confidence"],
            "reason": answers[r["txn_id"]]["reason"][:1000]} for r in new], "user_id,txn_id", ignore=True)
    db.insert("usage", {"user_id": uid, "kind": "upload", "cost_usd": round(cost, 6)})
    from agent.guardrails import needs_context
    unsure = sum(1 for r in new if answers[r["txn_id"]]["confidence"] != "high" or needs_context(r))
    return {"kind": kind, "period": check["period"], "transactions": len(rows), "new": len(new),
            "categorized_by": "ai" if use_llm else "rules", "needs_review": unsure, "cost_usd": round(cost, 5)}


def my_conventions(db):
    """The user's rules of thumb as categorizer instructions (defaults where unanswered)."""
    from agent.rubric import instructions_all
    rows = db.select("user_state", "select=rubric&dataset=eq.mine")
    return instructions_all((rows[0].get("rubric") if rows else None) or {})


def recategorize(db, uid):
    """Re-file the AI layer of all my uploaded transactions with my current rules of thumb.
    My decisions and memory rules are untouched (they still win)."""
    if not os.environ.get("OPENAI_API_KEY"):
        raise ValueError("AI categorization is not switched on.")
    check_budget(db)
    since = (datetime.now(timezone.utc) - timedelta(days=1)).isoformat()
    if len(db.select("usage", "select=id&kind=eq.upload&at=gte." + q(since))) >= UPLOADS_PER_DAY:
        raise ValueError("You have reached today's limit of AI runs; please continue tomorrow.")
    rows = db.select("my_transactions", "select=*&limit=20000")
    if not rows:
        raise ValueError("Upload a statement first.")
    txns = [{"txn_id": r["txn_id"], "account_id": r["account_id"], "date": r["date"], "description": r["description"],
             "memo": r["memo"], "amount": f"{float(r['amount']):.2f}", "currency": "USD"} for r in rows]
    answers, cost = categorize(txns, True, my_conventions(db))
    db.upsert("my_transactions", [{**{k: r[k] for k in ("user_id", "txn_id", "account_id", "date", "description",
                                                          "memo", "amount", "source")},
                                   "category": answers[r["txn_id"]]["category"],
                                   "confidence": answers[r["txn_id"]]["confidence"],
                                   "reason": answers[r["txn_id"]]["reason"][:1000]} for r in rows], "user_id,txn_id")
    db.insert("usage", {"user_id": uid, "kind": "upload", "cost_usd": round(cost, 6)})
    return {"recategorized": len(rows), "cost_usd": round(cost, 5)}


def statements(db):
    return db.select("my_statements", "select=kind,period,source,n,uploaded_at&order=uploaded_at.desc")


def delete_all(db):
    """Everything the user uploaded or decided on their own data. The demo practice stays."""
    db.delete("my_transactions", "txn_id=not.is.null")
    db.delete("my_statements", "kind=not.is.null")
    db.delete("decisions", "dataset=eq.mine")
    db.delete("user_state", "dataset=eq.mine")

"""Upload one bank file into the signed-in user's own dataset.

Formats: Bank of America PDF statements (refused unless they reconcile to the cent), OFX/QFX exports
from any bank (the closing balance comes with the file), and CSV exports from any bank (the person
names the account and its type; there is no balance to check against). See agent/importers.py.

1. Read the file in memory (the file itself is never stored).
2. Parse it; a BofA PDF must reconcile to the cent.
3. Categorize the new transactions with the LLM (strict schema, confidence) when the server has a
   key and today's budget allows; otherwise with the simple rules, marked low confidence so every
   row goes to review.
4. Save the statement totals and the transactions as this user (RLS).
"""

import os
import urllib.parse
from decimal import Decimal
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from pathlib import Path

from agent.import_bofa import ACCOUNTS, parse_statement, pdf_text_bytes, to_rows
from agent.fx import SUPPORTED, FxError  # noqa: F401  (FxError is a ValueError: shown to the user)
from cloud.store import check_budget, q

UPLOADS_PER_DAY = 20
MAX_BYTES = 4 * 1024 * 1024
RUN_DIR = Path("/tmp/finance-agent-runs")


def safe_name(name):
    name = os.path.basename(urllib.parse.unquote(name or "statement.pdf"))
    return "".join(c for c in name if c.isalnum() or c in "._- ")[:120] or "statement.pdf"


def my_past_answers(db):
    """[(transaction, category I chose)] for my own data: what retrieval (agent/retrieval.py) shows the AI."""
    chosen = {d["txn_id"]: d["category"] for d in db.select("decisions", "select=txn_id,category&dataset=eq.mine&limit=20000")}
    if not chosen:
        return []
    rows = db.select("my_transactions", "select=txn_id,description,memo&limit=20000")
    return [(r, chosen[r["txn_id"]]) for r in rows if r["txn_id"] in chosen]


def categorize(rows, use_llm, conventions=None, accounts=None, past=None):
    """{txn_id: {category, confidence, reason}}, cost.
    past: my earlier answers; the AI sees my most similar ones as examples (E11: +9 points on new stores)."""
    if not use_llm:
        from agent.rules import categorize as rule
        return {r["txn_id"]: {"category": rule(r), "confidence": "low",
                              "reason": "Simple keyword rule (AI categorization is off); please check."}
                for r in rows}, 0.0
    from agent.llm_categorizer import BATCH, categorize_batch, client
    RUN_DIR.mkdir(parents=True, exist_ok=True)
    kinds = {**{v[0]: v[2] for v in ACCOUNTS.values()}, **(accounts or {})}
    batch_in = [{**r, "account_type": kinds.get(r["account_id"], "checking")} for r in rows]
    batches = [batch_in[k:k + BATCH] for k in range(0, len(batch_in), BATCH)]
    cli = client()
    out, cost, examples = {}, 0.0, None
    if past:
        try:
            from agent.retrieval import similar_answers
            ids = {r["txn_id"] for r in rows}
            examples, cost = similar_answers(rows, [(t, c) for t, c in past if t["txn_id"] not in ids], cli)
        except Exception as e:   # examples help; they are never required
            print(f"retrieval failed, categorizing without examples: {type(e).__name__}", flush=True)
            examples = None
    with ThreadPoolExecutor(max_workers=4) as pool:
        for good, c in pool.map(lambda b: categorize_batch(cli, b, "upload-online", RUN_DIR, conventions, examples), batches):
            out.update(good)
            cost += c
    return out, cost


TYPE_LABEL = {"checking": "Checking", "savings": "Savings", "credit_card": "Credit card"}
KIND = {"checking": "checking", "savings": "savings", "credit_card": "card"}


def _bofa_import(data, name):
    """One reconciled Bank of America PDF statement."""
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
        raise ValueError("This PDF isn't a Bank of America statement. For other banks, download the account "
                         "activity as CSV or OFX/QFX (Quicken) from your bank's website and upload that.")
    if not check["ok"]:
        raise ValueError("The statement didn't reconcile (beginning balance + transactions ≠ ending balance), "
                         "so nothing was saved. This can happen with an unusual layout.")
    acc_id, acc_name, acc_type = ACCOUNTS[kind]
    return {"account_id": acc_id, "name": acc_name, "type": acc_type, "institution": "Bank of America", "currency": "USD",
            "period": check["period"], "rows": parsed, "begin": check["begin"], "end": check["end"],
            "sum": check["sum"], "n": check["n"], "reconciled": True, "format": "bofa_pdf"}


def _ofx_imports(data, name):
    from agent.importers import parse_ofx, slug
    out = []
    for st in parse_ofx(data):
        if st["currency"] not in SUPPORTED:
            raise ValueError(f"This account is in {st['currency']}; only US dollars and Brazilian reais are supported.")
        if not st["rows"]:
            continue
        inst = st["institution"] or "Bank"
        acc_id = f"{st['type'][:2]}_{slug(inst, 20)}_{st['acct'] or 'x'}"[:40]
        rows = [{**r, "account_id": acc_id, "source": name} for r in st["rows"]]
        total = sum((r["amount"] for r in rows), Decimal(0))
        card = st["type"] == "credit_card"
        flow = -total if card else total            # card statements count charges as positive, like BofA's
        end = None if st["balance"] is None else (-st["balance"] if card else st["balance"])
        out.append({"account_id": acc_id, "name": f"{inst} {TYPE_LABEL[st['type']].lower()} …{st['acct']}".strip()[:80],
                    "type": st["type"], "institution": inst[:80], "period": f"{st['start']}..{st['end']}",
                    "currency": st["currency"],
                    "rows": rows, "begin": (end - flow) if end is not None else Decimal(0),
                    "end": end if end is not None else flow, "sum": flow, "n": len(rows),
                    "reconciled": end is not None, "format": "ofx"})
    if not out:
        raise ValueError("No transactions found in this OFX/QFX file.")
    return out


def _csv_import(data, name, account_type, account_name, currency="USD"):
    from agent.importers import decode, is_venmo, parse_csv, parse_venmo, slug
    if currency not in SUPPORTED:
        raise ValueError("Choose US dollars or Brazilian reais for a CSV file.")
    account_name = " ".join((account_name or "").split())[:80]
    skipped = 0
    if is_venmo(decode(data[:4000])):   # a Venmo statement: its own format, a balance account in dollars
        rows, skipped = parse_venmo(data)
        account_type, currency, account_name = "checking", "USD", account_name or "Venmo"
    elif not account_name:
        raise ValueError("Give this account a name (for example “Chase checking”) when uploading a CSV.")
    else:
        rows = parse_csv(data, account_type, currency)
    if not rows:
        raise ValueError(f"All {skipped} payments in this Venmo file were paid from a bank or card, so they are "
                         "already on those statements. Nothing new to add.")
    acc_id = f"{account_type[:2]}_{slug(account_name, 34)}"[:40]
    rows = [{**r, "account_id": acc_id, "source": name} for r in rows]
    dates = sorted(r["date"] for r in rows)
    total = sum((r["amount"] for r in rows), Decimal(0))
    flow = -total if account_type == "credit_card" else total
    return {"account_id": acc_id, "name": account_name, "type": account_type, "institution": "", "currency": currency,
            "period": f"{dates[0]}..{dates[-1]}", "rows": rows, "begin": Decimal(0), "end": flow, "sum": flow,
            "n": len(rows), "reconciled": False, "format": "csv", "skipped_paid_elsewhere": skipped}


def home_currency(db, uid, first=None):
    """The one currency this person sees: set by their first account and kept from then on."""
    rows = db.select("user_state", "select=currency&dataset=eq.mine")
    if rows and rows[0].get("currency"):
        return rows[0]["currency"]
    if first is None:
        return "USD"
    if rows:
        db.update("user_state", "dataset=eq.mine", {"currency": first})
    else:
        db.insert("user_state", {"user_id": uid, "dataset": "mine", "memory": {"rules": []}, "actions": {},
                                 "currency": first})
    return first


def convert_rows(rows, home):
    """Rows in another currency are converted at the PTAX rate of their own date; originals kept."""
    from agent.fx import convert, daily, fetch_ptax
    foreign = [r for r in rows if r["currency"] != home]
    if not foreign:
        return 0
    dates = sorted(r["date"] for r in foreign)
    rate = daily(fetch_ptax(dates[0], dates[-1]), dates[0], dates[-1])
    for r in foreign:
        r["orig_amount"], r["orig_currency"], r["fx_rate"] = r["amount"], r["currency"], rate[r["date"]]
        r["amount"] = f"{convert(r['amount'], r['currency'], home, rate[r['date']]):.2f}"
    return len(foreign)


def upload(db, uid, data, filename, account_type=None, account_name=None, account_currency="USD"):
    """Import one file: a Bank of America PDF statement, an OFX/QFX export (any bank), or a CSV export
    (any bank; the person names the account and its type)."""
    from agent.importers import ImportError_, detect
    if not data or len(data) > MAX_BYTES:
        raise ValueError("Upload a file up to 4 MB.")
    since = (datetime.now(timezone.utc) - timedelta(days=1)).isoformat()
    if len(db.select("usage", "select=id&kind=eq.upload&at=gte." + q(since))) >= UPLOADS_PER_DAY:
        raise ValueError(f"You have uploaded {UPLOADS_PER_DAY} files today; please continue tomorrow.")
    name = safe_name(filename)
    fmt = detect(data, name)
    try:
        imports = ([_bofa_import(data, name)] if fmt == "pdf" else _ofx_imports(data, name) if fmt == "ofx"
                   else [_csv_import(data, name, account_type, account_name, account_currency or "USD")])
    except ImportError_ as e:
        raise ValueError(str(e)) from None
    for imp in imports:
        if db.select("my_statements", f"select=kind&account_id=eq.{q(imp['account_id'])}&period=eq.{q(imp['period'])}"):
            raise ValueError(f"You already uploaded {imp['name']} for {imp['period']}.")

    home = home_currency(db, uid, imports[0]["currency"])
    accounts = {a["account_id"]: a["type"] for a in db.select("my_accounts", "select=account_id,type")}
    for imp in imports:
        if imp["account_id"] not in accounts:
            db.upsert("my_accounts", {"user_id": uid, "account_id": imp["account_id"], "name": imp["name"],
                                      "type": imp["type"], "institution": imp["institution"],
                                      "currency": imp["currency"]}, "user_id,account_id", ignore=True)
            accounts[imp["account_id"]] = imp["type"]
        for r in imp["rows"]:
            r["currency"] = imp["currency"]
    rows = to_rows([r for imp in imports for r in imp["rows"]])   # ids from the original amounts
    converted = convert_rows(rows, home)
    for imp in imports:   # statement totals in the home currency, at the rate of the period's last day
        if imp["currency"] != home:
            from agent.fx import convert
            last = max((r for r in rows if r["account_id"] == imp["account_id"]), key=lambda r: r["date"], default=None)
            rate = last["fx_rate"] if last else None
            if rate:
                flow = sum((Decimal(r["amount"]) for r in rows if r["account_id"] == imp["account_id"]), Decimal(0))
                flow = -flow if imp["type"] == "credit_card" else flow
                end = convert(imp["end"], imp["currency"], home, rate)
                imp.update(sum=flow, end=end, begin=end - flow)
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
        answers, cost = categorize(new, use_llm, conventions, accounts, my_past_answers(db) if use_llm else None)
    except Exception as e:   # the AI is a convenience: never lose an upload because of it
        print(f"categorization failed, using rules: {type(e).__name__}", flush=True)
        use_llm = False
        answers, cost = categorize(new, False)

    for imp in imports:
        db.insert("my_statements", {"user_id": uid, "account_id": imp["account_id"], "kind": KIND[imp["type"]],
                                    "period": imp["period"], "source": name,
                                    "begin_amount": f"{imp['begin']:.2f}", "end_amount": f"{imp['end']:.2f}",
                                    "sum_amount": f"{imp['sum']:.2f}", "n": imp["n"],
                                    "reconciled": imp["reconciled"], "format": imp["format"]})
    if new:
        db.upsert("my_transactions", [{
            "user_id": uid, "txn_id": r["txn_id"], "account_id": r["account_id"], "date": r["date"],
            "description": r["description"][:500], "memo": r["memo"][:500], "amount": r["amount"], "source": name,
            "category": answers[r["txn_id"]]["category"], "confidence": answers[r["txn_id"]]["confidence"],
            "reason": answers[r["txn_id"]]["reason"][:1000],
            "orig_amount": r.get("orig_amount"), "orig_currency": r.get("orig_currency"),
            "fx_rate": f"{r['fx_rate']:.6f}" if r.get("fx_rate") else None} for r in new], "user_id,txn_id", ignore=True)
    db.insert("usage", {"user_id": uid, "kind": "upload", "cost_usd": round(cost, 6)})
    from agent.guardrails import needs_context
    unsure = sum(1 for r in new if answers[r["txn_id"]]["confidence"] != "high" or needs_context(r))
    first = imports[0]
    return {"kind": first["name"] if len(imports) == 1 else f"{len(imports)} accounts", "period": first["period"],
            "format": fmt, "reconciled": all(i["reconciled"] for i in imports), "currency": home, "converted": converted,
            "transactions": len(rows), "new": len(new),
            "categorized_by": "ai" if use_llm else "rules", "needs_review": unsure, "cost_usd": round(cost, 5),
            "skipped_paid_elsewhere": sum(i.get("skipped_paid_elsewhere", 0) for i in imports)}


def delete_import(db, account_id, period):
    """One import and the transactions that came from it; decisions on them simply stop applying."""
    st = db.select("my_statements", f"select=source,period&account_id=eq.{q(account_id)}&period=eq.{q(period)}")
    if not st:
        raise ValueError("That import was not found.")
    query = f"account_id=eq.{q(account_id)}&source=eq.{q(st[0]['source'])}"
    if ".." in period:
        a, b = period.split("..")
        query += f"&date=gte.{q(a)}&date=lte.{q(b)}"
    db.delete("my_transactions", query)
    db.delete("my_statements", f"account_id=eq.{q(account_id)}&period=eq.{q(period)}")


def my_conventions(db):
    """The user's rules of thumb as categorizer instructions (defaults where unanswered)."""
    from agent.rubric import instructions_all
    rows = db.select("user_state", "select=rubric&dataset=eq.mine")
    return instructions_all((rows[0].get("rubric") if rows else None) or {})


def recategorize(db, uid, examples=True):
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
    accounts = {a["account_id"]: a["type"] for a in db.select("my_accounts", "select=account_id,type")}
    # Starting the review over is a fresh look: my old answers are not shown to the AI then.
    answers, cost = categorize(txns, True, my_conventions(db), accounts, my_past_answers(db) if examples else None)
    db.upsert("my_transactions", [{**{k: r[k] for k in ("user_id", "txn_id", "account_id", "date", "description",
                                                          "memo", "amount", "source")},
                                   "category": answers[r["txn_id"]]["category"],
                                   "confidence": answers[r["txn_id"]]["confidence"],
                                   "reason": answers[r["txn_id"]]["reason"][:1000]} for r in rows], "user_id,txn_id")
    db.insert("usage", {"user_id": uid, "kind": "upload", "cost_usd": round(cost, 6)})
    return {"recategorized": len(rows), "cost_usd": round(cost, 5)}


def accounts(db):
    return db.select("my_accounts", "select=account_id,name,type,currency&order=name.asc")


def statements(db):
    names = {a["account_id"]: a["name"] for a in db.select("my_accounts", "select=account_id,name")}
    rows = db.select("my_statements", "select=account_id,kind,period,source,n,uploaded_at,reconciled,format"
                                      "&order=uploaded_at.desc")
    return [{**r, "account": names.get(r["account_id"], r["kind"])} for r in rows]


def delete_all(db):
    """Everything the user uploaded or decided on their own data. The demo practice stays."""
    db.delete("my_transactions", "txn_id=not.is.null")
    db.delete("my_statements", "kind=not.is.null")
    db.delete("decisions", "dataset=eq.mine")
    db.delete("user_state", "dataset=eq.mine")
    db.delete("my_accounts", "account_id=not.is.null")

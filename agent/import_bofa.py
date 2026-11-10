"""Import Bank of America PDF statements (checking, savings, credit card) into the
same transactions.csv schema the synthetic data uses.

Real data stays in data/private/ (gitignored). Usage:
    python -m agent.import_bofa                # reads data/private/inbox/*.pdf
    python -m agent.import_bofa --inbox DIR --out DIR

Every statement is reconciled against its own printed totals (beginning balance plus
transactions equals ending balance). Any statement that does not reconcile is reported,
and the script exits non-zero, so a parsing gap can never pass silently.
"""

import argparse
import hashlib
import re
import subprocess
import sys
from datetime import date
from decimal import Decimal
from pathlib import Path

from agent.common import ROOT, write_csv

PRIVATE = ROOT / "data" / "private"

MONTHS = {m: i for i, m in enumerate(
    "January February March April May June July August September October November December".split(), 1)}

AMOUNT = r"-?\$?[\d,]+\.\d\d"
BANK_LINE = re.compile(rf"^(\d\d/\d\d/\d\d)\s{{2,}}(.+?)\s{{2,}}({AMOUNT})\s*$")
CARD_LINE = re.compile(rf"^\s*(\d\d/\d\d)\s+(\d\d/\d\d)\s+(.+?)\s+(\d{{4}})\s+(\d{{4}})\s+({AMOUNT})\s*$")
# A wrapped description line: indented, no date, and not a section total or page footer.
CONT_LINE = re.compile(r"^\s{10,}(\S.*?)\s*$")
STOP_WORDS = ("TOTAL", "Total", "continued", "Page ", "Daily ledger", "Braille")


def money(s):
    return Decimal(s.replace("$", "").replace(",", ""))


def pdf_text(path):
    return subprocess.run(["pdftotext", "-layout", str(path), "-"],
                          capture_output=True, text=True, check=True).stdout


def pdf_text_bytes(data):
    """Text of a PDF given as bytes, without the pdftotext binary (for the online version).
    pypdf's layout mode reproduces pdftotext -layout closely enough that all 18 of my real
    statements parse to the same transactions and reconcile (checked 2026-11-07)."""
    import io
    from pypdf import PdfReader
    reader = PdfReader(io.BytesIO(data))
    if len(reader.pages) > 40:
        raise ValueError("statement has too many pages")
    return "\n\f".join(page.extract_text(extraction_mode="layout") for page in reader.pages)


ACCOUNTS = {
    "checking": ("bofa_checking", "BofA Adv Plus Checking", "checking"),
    "savings": ("bofa_savings", "BofA Advantage Savings", "savings"),
    "card": ("bofa_visa", "BofA Visa Signature", "credit_card"),
}


def parse_statement(text, source):
    """(kind, transactions with stable ids, reconciliation check) for one statement's text,
    or (None, [], None) if it is not a recognized BofA statement."""
    kind = kind_of(text)
    if kind is None:
        return None, [], None
    rows, check = parse_card(text, source) if kind == "card" else parse_bank(text, kind, source)
    for r in rows:
        r["account_id"] = ACCOUNTS[kind][0]
        r["source"] = source
    return kind, rows, check


def to_rows(txns):
    """Sorted output rows with stable ids."""
    txns = sorted(txns, key=lambda r: (r["date"], r["account_id"], str(r["amount"]), r["description"]))
    seen = {}
    return [{"txn_id": stable_id(r, seen), "user": "me", "account_id": r["account_id"], "date": r["date"],
             "description": r["description"], "memo": r["memo"], "amount": f"{r['amount']:.2f}",
             "currency": r.get("currency", "USD"), "source": r["source"]} for r in txns]


def long_date(s):
    m = re.match(r"([A-Z][a-z]+) (\d{1,2}), (\d{4})", s)
    return date(int(m[3]), MONTHS[m[1]], int(m[2]))


def kind_of(text):
    text = text[:200000]
    if "Visa Signature" in text or "Statement Closing Date" in text:
        return "card"
    if "Advantage Savings" in text:
        return "savings"
    if "Adv Plus Banking" in text or "Advantage Plus" in text:
        return "checking"
    return None


MAX_LINE = 400   # real statement lines are under 200 characters; longer ones are skipped, never regex-matched


def safe_lines(text):
    """Lines short enough to match safely. PDF text extractors pad columns with long runs of spaces
    (thousands of characters in some pypdf versions), and a crafted PDF could do worse; the line
    regexes would then backtrack for minutes. Runs of 3+ spaces become 2 (the regexes only need
    "2 or more"), leading indentation is capped (continuation lines only need 10+), and anything
    still longer than MAX_LINE is skipped."""
    out = []
    for line in text.splitlines():
        body = line.lstrip(" ")
        lead = min(len(line) - len(body), 40)
        line = " " * lead + re.sub(r" {3,}", "  ", body)
        out.append(line if len(line) <= MAX_LINE else "")
    return out


def with_continuations(lines, i, first):
    """Append wrapped lines (memo text, foreign-currency amounts) to a transaction."""
    extra = []
    j = i + 1
    while j < len(lines):
        m = CONT_LINE.match(lines[j])
        if not m or any(w in lines[j] for w in STOP_WORDS):
            break
        if BANK_LINE.match(lines[j].strip()) or CARD_LINE.match(lines[j]):
            break
        extra.append(m[1])
        j += 1
    return first, " ".join(extra)


def parse_bank(text, kind, source):
    m = re.search(r"for ([A-Z][a-z]+ \d{1,2}, \d{4}) to ([A-Z][a-z]+ \d{1,2}, \d{4})", text)
    start, end = long_date(m[1]), long_date(m[2])
    begin = money(re.search(rf"Beginning balance on [A-Z][a-z]+ \d+, \d{{4}}\s+({AMOUNT})", text)[1])
    ending = money(re.search(rf"Ending balance on [A-Z][a-z]+ \d+, \d{{4}}\s+({AMOUNT})", text)[1])

    lines = safe_lines(text)
    rows = []
    for i, line in enumerate(lines):
        m = BANK_LINE.match(line)
        if not m:
            continue
        mm, dd, yy = m[1].split("/")
        desc, cont = with_continuations(lines, i, m[2].strip())
        rows.append({
            "date": date(2000 + int(yy), int(mm), int(dd)).isoformat(),
            "description": re.sub(r"\s{2,}", " ", f"{desc} {cont}".strip()),
            "memo": "",
            "amount": money(m[3]),
        })
    total = sum((r["amount"] for r in rows), Decimal("0"))
    check = {"source": source, "kind": kind, "period": f"{start}..{end}",
             "begin": begin, "end": ending, "sum": total, "n": len(rows),
             "ok": begin + total == ending}
    return rows, check


def parse_card(text, source):
    close = re.search(r"Statement Closing Date\s+(\d\d)/(\d\d)/(\d{4})", text)
    cm, cy = int(close[1]), int(close[3])
    prev = money(re.search(rf"Previous Balance\s+({AMOUNT})", text)[1])
    new = money(re.search(rf"New Balance Total\s+({AMOUNT})", text)[1])

    lines = safe_lines(text)
    rows = []
    for i, line in enumerate(lines):
        m = CARD_LINE.match(line)
        if not m:
            continue
        tm, td = (int(x) for x in m[1].split("/"))
        year = cy - 1 if tm > cm else cy  # a December purchase on a January statement
        desc, cont = with_continuations(lines, i, m[3].strip())
        charge = money(m[6])
        rows.append({
            "date": date(year, tm, td).isoformat(),
            "description": re.sub(r"\s{2,}", " ", desc),
            "memo": re.sub(r"\s{2,}", " ", cont),  # e.g. the original foreign-currency amount
            "amount": -charge,  # statement shows charges positive; ours: outflow negative
        })
    total = sum((-r["amount"] for r in rows), Decimal("0"))
    check = {"source": source, "kind": "card", "period": f"closing {cy}-{cm:02d}-{close[2]}",
             "begin": prev, "end": new, "sum": total, "n": len(rows),
             "ok": prev + total == new}
    return rows, check


def stable_id(r, seen):
    """An ID that depends only on the transaction itself, so importing a new month never renumbers
    old ones (my decisions and saved AI answers are keyed by it). Identical transactions on the same
    day (same account, text and amount) are told apart by their order."""
    key = "|".join([r["account_id"], r["date"], r["description"], r["memo"], f"{r['amount']:.2f}"])
    seen[key] = seen.get(key, 0) + 1
    return "b" + hashlib.sha1(f"{key}|{seen[key]}".encode()).hexdigest()[:12]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--inbox", default=PRIVATE / "inbox")
    ap.add_argument("--out", default=PRIVATE / "bofa")
    args = ap.parse_args()

    accounts = ACCOUNTS
    txns, checks = [], []
    for pdf in sorted(Path(args.inbox).glob("*.pdf")):
        kind, rows, check = parse_statement(pdf_text(pdf), pdf.name)
        if kind is None:
            print(f"skip (not a recognized BofA statement): {pdf.name}")
            continue
        txns += rows
        checks.append(check)
    out_rows = to_rows(txns)

    out = Path(args.out)
    write_csv(out / "transactions.csv", out_rows)
    write_csv(out / "accounts.csv", [
        {"user": "me", "account_id": a, "name": n, "type": t, "currency": "USD"}
        for a, n, t in accounts.values()])
    write_csv(out / "reconciliation.csv", [{**c, "begin": f"{c['begin']:.2f}", "end": f"{c['end']:.2f}",
                                            "sum": f"{c['sum']:.2f}"} for c in checks])

    bad = [c for c in checks if not c["ok"]]
    print(f"{len(checks)} statements, {len(out_rows)} transactions -> {out}")
    for c in checks:
        flag = "ok " if c["ok"] else "MISMATCH"
        print(f"  {flag} {c['kind']:8} {c['period']:24} n={c['n']:3}  "
              f"{c['begin']:>10} + {c['sum']:>10} {'=' if c['ok'] else '!='} {c['end']:>10}")
    if bad:
        sys.exit(f"{len(bad)} statement(s) did not reconcile; fix the parser before using the data")


if __name__ == "__main__":
    main()

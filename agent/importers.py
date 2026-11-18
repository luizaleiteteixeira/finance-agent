"""Read bank exports from any bank: OFX/QFX (the Quicken format almost every US bank offers) and CSV.

Bank of America PDF statements keep their own parser (agent/import_bofa.py), which reconciles every
statement to the cent. The formats here are the fallback for every other bank:

  OFX/QFX  the file states the account type, currency and closing balance, and every amount follows
           the same sign rule (money out is negative). Reliable; the balance feeds "Does it fit?".
  CSV      every bank lays it out differently. Columns are found by their header names (or, without a
           header, by what the values look like); the person tells us the account type and name.
           Credit-card exports that show charges as positive numbers are flipped.

Both parsers are linear-time on untrusted input (no DTD or entity processing for OFX, no regex that
can backtrack), and both refuse files that are too big or not what they claim to be.
"""

import csv
import io
import re
from datetime import date, datetime
from decimal import Decimal, InvalidOperation

MAX_ROWS = 5000
TYPES = {"checking", "savings", "credit_card"}


class ImportError_(ValueError):
    """A message for the person uploading the file."""


def slug(s, n=24):
    return re.sub(r"[^a-z0-9]+", "_", s.lower()).strip("_")[:n] or "account"


def detect(data, filename=""):
    head = data[:2048].lstrip()
    if head.startswith(b"%PDF"):
        return "pdf"
    text = head.decode("latin-1", errors="replace").upper()
    if "OFXHEADER" in text or "<OFX>" in text or "<?OFX" in text or filename.lower().endswith((".ofx", ".qfx")):
        return "ofx"
    return "csv"


def decode(data):
    for enc in ("utf-8-sig", "cp1252", "latin-1"):
        try:
            return data.decode(enc)
        except UnicodeDecodeError:
            continue
    return data.decode("latin-1", errors="replace")


def money(s):
    """'$1,234.56', '-12.34', '(12.34)', '12.34-', '12.34 CR', and Brazilian 'R$ -1.234,56' -> Decimal, or None."""
    if s is None:
        return None
    t = str(s).strip().replace("R$", "").replace("$", "").replace("USD", "").replace("BRL", "").replace(" ", "")
    t = t.replace("\u00a0", "")
    if not t:
        return None
    # Decimal separator: the last of '.' or ',' when both appear; a lone ',' followed by 1-2 digits is decimal.
    if "," in t and "." in t:
        t = t.replace(".", "").replace(",", ".") if t.rfind(",") > t.rfind(".") else t.replace(",", "")
    elif "," in t:
        t = t.replace(",", ".") if re.search(r",\d{1,2}\)?-?$", t) else t.replace(",", "")
    neg = False
    if t.startswith("(") and t.endswith(")"):
        neg, t = True, t[1:-1]
    if t.endswith("-"):
        neg, t = True, t[:-1]
    if t.upper().endswith("CR"):
        t = t[:-2].strip()
    if t.upper().endswith("DR"):
        neg, t = True, t[:-2].strip()
    try:
        v = Decimal(t)
    except InvalidOperation:
        return None
    if abs(v) >= Decimal("10000000"):
        return None
    return -abs(v) if neg else v


def check_date(d):
    if not date(2000, 1, 1) <= d <= date.today().replace(year=date.today().year + 1):
        raise ImportError_(f"A date in the file is out of range ({d}).")
    return d.isoformat()


# --- OFX / QFX -------------------------------------------------------------------------------------

TAG = re.compile(r"<([A-Z0-9.]+)>([^<\r\n]*)")


def _fields(block):
    """The simple <TAG>value pairs of an OFX block (works for SGML OFX 1.x and XML OFX 2.x)."""
    out = {}
    for m in TAG.finditer(block):
        out.setdefault(m.group(1), m.group(2).strip())
    return out


def _ofx_date(s):
    return check_date(datetime.strptime(s[:8], "%Y%m%d").date())


def _blocks(text, name):
    """Contents of each <NAME>...</NAME>; if the closing tag is missing (SGML), up to the next <NAME>."""
    out, start = [], 0
    while True:
        i = text.find(f"<{name}>", start)
        if i < 0:
            return out
        j = text.find(f"</{name}>", i)
        k = text.find(f"<{name}>", i + len(name) + 2)
        end = min(x for x in (j, k, len(text)) if x >= 0)
        out.append(text[i + len(name) + 2:end])
        start = end


def parse_ofx(data):
    """[{acct, type, currency, institution, balance, balance_date, start, end, rows}] for each
    bank or card statement in the file."""
    text = decode(data)
    up = text.upper()
    if "<INVSTMTRS>" in up and "<STMTRS>" not in up and "<CCSTMTRS>" not in up:
        raise ImportError_("This is an investment account statement. Upload the cash or checking account "
                           "activity instead (investment holdings are not supported yet).")
    text = re.sub(r"<(/?)([A-Za-z0-9.]+)>", lambda m: f"<{m.group(1)}{m.group(2).upper()}>", text)
    org = _fields("".join(_blocks(text, "FI"))).get("ORG", "")
    statements = [(b, "bank") for b in _blocks(text, "STMTRS")] + [(b, "card") for b in _blocks(text, "CCSTMTRS")]
    if not statements:
        raise ImportError_("No bank or credit-card statement found in this OFX/QFX file.")
    out = []
    for block, kind in statements:
        f = _fields(block)
        acct = f.get("ACCTID", "")
        if kind == "card":
            atype = "credit_card"
        else:
            atype = {"CHECKING": "checking", "SAVINGS": "savings", "MONEYMRKT": "savings",
                     "CREDITLINE": "credit_card"}.get(f.get("ACCTTYPE", "").upper(), "checking")
        rows = []
        for t in _blocks(block, "STMTTRN"):
            tf = _fields(t)
            amt = money(tf.get("TRNAMT"))
            if amt is None or not tf.get("DTPOSTED"):
                continue
            desc = (tf.get("NAME") or tf.get("PAYEE") or tf.get("MEMO") or tf.get("TRNTYPE") or "").strip()
            memo = tf.get("MEMO", "").strip() if tf.get("NAME") else ""
            rows.append({"date": _ofx_date(tf["DTPOSTED"]), "description": desc[:200], "memo": memo[:200], "amount": amt})
            if len(rows) > MAX_ROWS:
                raise ImportError_(f"More than {MAX_ROWS} transactions in one file; export a shorter period.")
        bal = _fields("".join(_blocks(block, "LEDGERBAL")))
        dates = sorted(r["date"] for r in rows)
        tran = _fields("".join(_blocks(block, "BANKTRANLIST")))
        out.append({
            "acct": acct[-4:] if acct else "", "type": atype, "currency": (f.get("CURDEF") or "USD").upper()[:3],
            "institution": org[:80],
            "balance": money(bal.get("BALAMT")), "balance_date": _ofx_date(bal["DTASOF"]) if bal.get("DTASOF") else None,
            "start": _ofx_date(tran["DTSTART"]) if tran.get("DTSTART") else (dates[0] if dates else None),
            "end": _ofx_date(tran["DTEND"]) if tran.get("DTEND") else (dates[-1] if dates else None),
            "rows": rows,
        })
    return out


# --- CSV -------------------------------------------------------------------------------------------

HEADERS = {
    "date": ["transaction date", "trans. date", "trans date", "date", "posting date", "posted date", "post date",
             "data", "data da transação", "data lançamento", "data de lançamento", "data movimento", "data mov"],
    "description": ["description", "original description", "payee", "merchant", "name", "transaction description",
                    "details", "title", "descrição", "descricao", "histórico", "historico", "lançamento", "lancamento",
                    "estabelecimento", "detalhes", "título", "titulo"],
    "amount": ["amount", "amount (usd)", "transaction amount", "valor", "valor (r$)", "valor r$", "value"],
    "debit": ["debit", "debits", "withdrawal", "withdrawals", "withdrawal amount", "money out", "charge", "charges",
              "débito", "debito", "saída", "saida", "saídas"],
    "credit": ["credit", "credits", "deposit", "deposits", "deposit amount", "money in", "payment", "payments",
               "crédito", "credito", "entrada", "entradas"],
    "memo": ["memo", "notes", "extended details", "reference", "identificador", "documento"],
}
DATE_FORMATS = ["%m/%d/%Y", "%m/%d/%y", "%Y-%m-%d", "%d/%m/%Y", "%d/%m/%y", "%m-%d-%Y", "%Y/%m/%d"]


def _is_date(s):
    return bool(re.fullmatch(r"\d{1,4}[/-]\d{1,2}[/-]\d{1,4}", s.strip()))


def _date_format(values, prefer_day_first=False):
    """One format for the whole file; DD/MM if some first part is over 12, or by default for Brazilian files."""
    vals = [v.strip() for v in values if _is_date(v)]
    day_first = prefer_day_first or any(re.match(r"(\d{1,2})/", v) and int(v.split("/")[0]) > 12 for v in vals)
    formats = sorted(DATE_FORMATS, key=lambda f: f.startswith("%m/")) if day_first else DATE_FORMATS
    for fmt in formats:
        if day_first and fmt.startswith("%m/") and any(int(v.split("/")[1]) > 12 for v in vals if "/" in v):
            continue
        try:
            for v in vals[:200]:
                datetime.strptime(v, fmt)
            return fmt
        except ValueError:
            continue
    raise ImportError_("Could not read the dates in this CSV.")


def _norm(h):
    """'Amount($)' -> 'amount', 'Trans. Date' -> 'trans date'."""
    return " ".join(re.sub(r"[^a-z0-9à-ú ]", " ", h.strip().lower()).split())


def _find(header, names):
    h = [_norm(c) for c in header]
    for n in names:
        n = _norm(n)
        if n in h:
            return h.index(n)
    return None


def parse_csv(data, account_type, currency="USD"):
    """Rows from a CSV export: [{date, description, memo, amount}] with money out negative.
    Brazilian exports (currency BRL): day-first dates, decimal commas, Portuguese headers."""
    if account_type not in TYPES:
        raise ImportError_("Choose the account type (checking, savings or credit card) for a CSV file.")
    text = decode(data)
    lines = text.splitlines()
    if len(lines) > MAX_ROWS + 50:
        raise ImportError_(f"More than {MAX_ROWS} lines in one file; export a shorter period.")
    sample = "\n".join(lines[:50])
    try:
        dialect = csv.Sniffer().sniff(sample, delimiters=",;\t|")
    except csv.Error:
        dialect = csv.excel
    try:
        table = [r for r in csv.reader(io.StringIO(text), dialect) if any(c.strip() for c in r)]
    except csv.Error:
        raise ImportError_("This CSV has a malformed or oversized field.") from None
    if not table:
        raise ImportError_("The CSV file is empty.")

    # The header is the first row (within the first 15) that names a date and an amount column.
    head_i = None
    for i, row in enumerate(table[:15]):
        if _find(row, HEADERS["date"]) is not None and (
                _find(row, HEADERS["amount"]) is not None or _find(row, HEADERS["debit"]) is not None):
            head_i = i
            break
    if head_i is not None:
        header, body = table[head_i], table[head_i + 1:]
        col = {k: _find(header, v) for k, v in HEADERS.items()}
        if col["description"] is None:   # pick the text column with the most varied values
            texts = [j for j in range(len(header)) if j not in col.values()]
            col["description"] = max(texts, key=lambda j: len({r[j] for r in body if j < len(r)}), default=None)
    else:   # no header (e.g. Wells Fargo): date column, amount column, longest text column
        header, body = None, table
        first = body[0]
        dc = next((j for j, v in enumerate(first) if _is_date(v)), None)
        ac = next((j for j, v in enumerate(first) if j != dc and money(v) is not None and re.search(r"\d", v)), None)
        tc = max((j for j in range(len(first)) if j not in (dc, ac)),
                 key=lambda j: sum(len(r[j]) for r in body[:50] if j < len(r)), default=None)
        col = {"date": dc, "amount": ac, "description": tc, "debit": None, "credit": None, "memo": None}
    if col["date"] is None or (col["amount"] is None and col["debit"] is None and col["credit"] is None):
        raise ImportError_("Could not find the date and amount columns in this CSV.")
    fmt = _date_format([r[col["date"]] for r in body if col["date"] < len(r)], prefer_day_first=currency == "BRL")

    rows = []
    for r in body:
        get = lambda k: r[col[k]].strip() if col[k] is not None and col[k] < len(r) else ""
        if not _is_date(get("date")):
            continue   # totals, blank or footer lines
        if col["amount"] is not None:
            amt = money(get("amount"))
        else:
            d, c = money(get("debit")), money(get("credit"))
            if d is None and c is None:
                continue
            amt = (abs(c) if c else Decimal(0)) - (abs(d) if d else Decimal(0))
        if amt is None:
            continue
        rows.append({"date": check_date(datetime.strptime(get("date"), fmt).date()),
                     "description": " ".join(get("description").split())[:200] or "(no description)",
                     "memo": " ".join(get("memo").split())[:200], "amount": amt})
        if len(rows) > MAX_ROWS:
            raise ImportError_(f"More than {MAX_ROWS} transactions in one file; export a shorter period.")
    if not rows:
        raise ImportError_("No transactions found in this CSV.")
    # Card exports that list charges as positive numbers (Amex, Discover, ...): flip to money out = negative.
    if account_type == "credit_card" and col["amount"] is not None:
        pos = sum(1 for x in rows if x["amount"] > 0)
        if pos > len(rows) / 2:
            for x in rows:
                x["amount"] = -x["amount"]
    return rows


# --- Venmo ----------------------------------------------------------------------------------------
# Venmo's monthly statement CSV (venmo.com → Statements, or the app: Settings → Statements) has its own shape:
# a title line, then a header with "Datetime", "Type", "Status", "Note", "From", "To", "Amount (total)"
# ("+ $25.00" / "- $25.00"), "Funding Source" and "Destination", and balance-only lines without an ID.
# Each payment becomes "VENMO <the other person>" with the note as memo, so the categorizer sees the purpose.
# Payments paid from a bank account or card (not the Venmo balance) are skipped: that bank or card statement
# already has them, and importing them here too would count them twice. Transfers to the bank stay (they are
# moves between your own accounts, and so is the matching deposit on the bank side).

def is_venmo(text):
    head = text[:3000].lower()
    return "datetime" in head and "amount (total)" in head and ("venmo" in head or "funding source" in head)


def parse_venmo(data):
    """(rows, skipped_paid_elsewhere)."""
    text = decode(data)
    lines = list(csv.reader(text.splitlines()))
    if len(lines) > MAX_ROWS + 50:
        raise ImportError_(f"More than {MAX_ROWS} lines in one file; export a shorter period.")
    hi = next((i for i, r in enumerate(lines) if any(c.strip().lower() == "datetime" for c in r)), None)
    if hi is None:
        raise ImportError_("This doesn't look like a Venmo statement.")
    head = [c.strip().lower() for c in lines[hi]]
    col = {k: head.index(k) if k in head else None for k in
           ("id", "datetime", "type", "status", "note", "from", "to", "amount (total)", "funding source", "destination")}
    get = lambda r, k: r[col[k]].strip() if col[k] is not None and col[k] < len(r) else ""
    out, skipped = [], 0
    for r in lines[hi + 1:]:
        when, amt = get(r, "datetime"), money(get(r, "amount (total)").replace(" ", ""))
        if not when or amt is None or amt == 0:
            continue   # balance lines, totals, disclaimers
        if get(r, "status").lower() in ("failed", "canceled", "cancelled", "pending", "declined"):
            continue
        kind, note = get(r, "type"), get(r, "note")
        funding = get(r, "funding source").lower()
        if amt < 0 and funding and "venmo" not in funding and "transfer" not in kind.lower():
            skipped += 1   # paid from a bank or card: already on that statement
            continue
        if "transfer" in kind.lower():
            desc = f"VENMO TRANSFER TO {get(r, 'destination') or 'BANK'}" if amt < 0 else "VENMO TRANSFER FROM BANK"
        else:
            other = get(r, "to") if amt < 0 else get(r, "from")
            desc = f"VENMO {kind.upper() or 'PAYMENT'} {'TO' if amt < 0 else 'FROM'} {other}".strip()
        try:
            date = datetime.fromisoformat(when.replace("Z", "+00:00")[:19]).date().isoformat()
        except ValueError:
            continue
        out.append({"date": date, "description": " ".join(desc.split())[:200], "memo": " ".join(note.split())[:200],
                    "amount": amt})
    if not out and not skipped:
        raise ImportError_("No completed Venmo transactions in this file.")
    return out, skipped

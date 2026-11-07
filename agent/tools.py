"""Deterministic money tools. The AI may explain these numbers but never computes them.

All arithmetic uses Decimal on cents, so totals match the bank statements exactly.
"""

from collections import defaultdict
from datetime import date, timedelta
from decimal import Decimal

# Money that is not spending: salary and family support, moves between my own accounts
# (including investing and card payments), and expenses that get paid back.
NOT_SPENDING = {"income", "transfer", "reimbursable"}


def _d(x):
    return Decimal(str(x))


def coverage(reconciliation):
    """The date range every account's statements cover, from reconciliation.csv rows.

    Bank rows have period 'YYYY-MM-DD..YYYY-MM-DD'; card rows have 'closing YYYY-MM-DD',
    and a card period starts the day after the previous closing date.
    """
    spans = defaultdict(list)
    for r in reconciliation:
        p = r["period"]
        if p.startswith("closing "):
            close = date.fromisoformat(p.split()[1])
            spans[r["kind"]].append((None, close))
        else:
            a, b = p.split("..")
            spans[r["kind"]].append((date.fromisoformat(a), date.fromisoformat(b)))
    starts, ends = [], []
    for kind, s in spans.items():
        s.sort(key=lambda x: x[1])
        first_start, first_end = s[0]
        if first_start is None:  # card: previous closing is about a month before the first one
            e = first_end.replace(day=min(first_end.day, 28))  # safe for month arithmetic
            prev = e.replace(month=e.month - 1) if e.month > 1 else e.replace(year=e.year - 1, month=12)
            first_start = prev + timedelta(days=1)
        starts.append(first_start)
        ends.append(s[-1][1])
    return max(starts), min(ends)


def complete_months(start, end):
    """Calendar months (YYYY-MM) that lie entirely inside [start, end]."""
    out, y, m = [], start.year, start.month
    while (y, m) <= (end.year, end.month):
        first = date(y, m, 1)
        nxt = date(y + (m == 12), m % 12 + 1, 1)
        if first >= start and nxt - timedelta(days=1) <= end:
            out.append(f"{y}-{m:02d}")
        y, m = (y + 1, 1) if m == 12 else (y, m + 1)
    return out


def spending_by_month(rows, start=None, end=None):
    """Spending per category per month.

    rows: dicts with date (YYYY-MM-DD), amount (negative = money out), category, and an optional
          month (YYYY-MM) when a payment counts for another month (e.g. rent paid early).
    For each month and spending category:
      gross    = money that went out
      paidback = money that came back in the same category (roommate's half of the rent,
                 friends paying their share, merchant refunds)
      net      = gross - paidback (what it really cost me; can be negative in a month when
                 a payback arrives after the expense was paid)
    Months not fully covered by every account's statements are marked partial and left out
    of averages.
    """
    gross = defaultdict(lambda: defaultdict(Decimal))
    back = defaultdict(lambda: defaultdict(Decimal))
    months = set()
    for r in rows:
        cat = r["category"]
        if not cat or cat in NOT_SPENDING:
            continue
        m, amt = r.get("month") or r["date"][:7], _d(r["amount"])
        months.add(m)
        if amt < 0:
            gross[m][cat] += -amt
        else:
            back[m][cat] += amt
    full = set(complete_months(start, end)) if start and end else set(months)
    cats = sorted({c for m in months for c in (*gross[m], *back[m])})

    out = []
    for m in sorted(months):
        g = {c: gross[m][c] for c in cats}
        b = {c: back[m][c] for c in cats}
        n = {c: g[c] - b[c] for c in cats}
        out.append({"month": m, "partial": m not in full, "gross": g, "paidback": b, "net": n,
                    "total_gross": sum(g.values(), Decimal(0)),
                    "total_paidback": sum(b.values(), Decimal(0)),
                    "total_net": sum(n.values(), Decimal(0))})

    complete = [x for x in out if not x["partial"]]
    k = len(complete)
    avg = {c: (sum((x["net"][c] for x in complete), Decimal(0)) / k).quantize(Decimal("0.01")) if k else None
           for c in cats}
    avg_total = (sum((x["total_net"] for x in complete), Decimal(0)) / k).quantize(Decimal("0.01")) if k else None
    # Order categories by what they really cost over the complete months, largest first.
    order = sorted(cats, key=lambda c: -(avg[c] if avg[c] is not None else 0))
    return {"months": out, "categories": order, "avg_net": avg, "avg_total_net": avg_total,
            "complete_months": [x["month"] for x in complete],
            "coverage": [start.isoformat(), end.isoformat()] if start and end else None}


def to_json(result):
    """Decimals -> strings with 2 decimals, for the API."""
    def conv(v):
        if isinstance(v, Decimal):
            return f"{v:.2f}"
        if isinstance(v, dict):
            return {k: conv(x) for k, x in v.items()}
        if isinstance(v, list):
            return [conv(x) for x in v]
        return v
    return conv(result)


def counts_for_month(txn_date, month_rule=None):
    """The month a transaction counts for. 'next_if_day>=25': paid at month end for next month."""
    y, m, d = (int(x) for x in txn_date.split("-"))
    if month_rule == "next_if_day>=25" and d >= 25:
        y, m = (y + 1, 1) if m == 12 else (y, m + 1)
    return f"{y}-{m:02d}"


def apply_splits(rows, rules):
    """Split transactions whose memory rule has a 'split': up to cap_per_month (per counted month)
    keeps the rule's category; the rest goes to 'rest'. Returns (rows, months that are estimates).

    Used when one deposit mixes several things and the true breakdown is not in my data yet
    (e.g. Venmo cash-outs before I import my Venmo statements).
    """
    by_id = {r["id"]: r for r in rules}
    used, out, estimated = {}, [], set()
    for row in sorted(rows, key=lambda r: r["date"]):
        rule = by_id.get(row.get("rule") or "")
        sp = rule.get("split") if rule else None
        amt = _d(row["amount"])
        if not sp or amt <= 0:
            out.append(row)
            continue
        month = row.get("month") or row["date"][:7]
        key = (rule["id"], month)
        room = max(Decimal(0), _d(sp["cap_per_month"]) - used.get(key, Decimal(0)))
        part = min(amt, room)
        used[key] = used.get(key, Decimal(0)) + part
        if part:
            out.append({**row, "amount": f"{part:.2f}"})
        if amt - part:
            out.append({**row, "amount": f"{amt - part:.2f}", "category": sp["rest"]})
        if sp.get("estimate"):
            estimated.add(month)
    return out, estimated

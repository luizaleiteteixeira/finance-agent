"""Deterministic money tools. The AI may explain these numbers but never computes them.

All arithmetic uses Decimal on cents, so totals match the bank statements exactly.
"""

import re
from collections import defaultdict
from datetime import date, timedelta
from decimal import ROUND_CEILING, Decimal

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
        p, key = r["period"], r.get("account") or r["kind"]
        if p.startswith("closing "):
            close = date.fromisoformat(p.split()[1])
            spans[key].append((None, close))
        else:
            a, b = p.split("..")
            spans[key].append((date.fromisoformat(a), date.fromisoformat(b)))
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


def _next_month(ym):
    y, m = int(ym[:4]), int(ym[5:])
    return f"{y + (m == 12)}-{m % 12 + 1:02d}"


def trip_fit(*, checking, savings, investments, card_owed, floors, monthly_inflow, monthly_spending,
             cost, trip_month, start_month, horizon=6):
    """Does a planned expense fit? A month-by-month projection of cash (checking + savings).

    - Cash starts at checking + savings minus what I owe on the card (that bill is paid from cash).
    - Each month adds monthly_inflow and subtracts monthly_spending (my usual spending without
      travel, since the trip is the travel). The trip's cost leaves cash in trip_month.
    - It fits when cash never drops below the floors (checking + savings minimums), from now
      through horizon months after the trip. Investments are shown but never used: moving them
      is my decision, not the tool's.
    All inputs are Decimal-compatible; returns Decimals.
    """
    checking, savings, investments, card_owed = map(_d, (checking, savings, investments, card_owed))
    inflow, spend, cost = _d(monthly_inflow), _d(monthly_spending), _d(cost)
    floor = sum((_d(v) for v in floors.values()), Decimal(0))
    surplus = inflow - spend

    cash_now = checking + savings - card_owed
    path, cash, m = [], cash_now, start_month
    end = trip_month
    for _ in range(horizon):
        end = _next_month(end)
    while m <= end:
        cash += surplus
        if m == trip_month:
            cash -= cost
        path.append({"month": m, "cash": cash})
        m = _next_month(m)
    low = min(path, key=lambda p: p["cash"]) if path else {"month": start_month, "cash": cash_now}
    before_trip = next((p["cash"] + cost for p in path if p["month"] == trip_month), cash_now)
    after_trip = before_trip - cost
    fits = trip_month >= start_month and low["cash"] >= floor

    # If it does not fit: the first month (within 24) when it would, keeping the same rule.
    wait_until = None
    if not fits and surplus > 0:
        m = trip_month
        for _ in range(24):
            m = _next_month(m)
            months_until = 0
            k = start_month
            while k <= m:
                months_until += 1
                k = _next_month(k)
            if cash_now + surplus * months_until - cost >= floor:
                wait_until = m
                break
    return {
        "fits": fits,
        "cash_now": cash_now, "floor": floor, "surplus_per_month": surplus,
        "cash_before_trip": before_trip, "cash_after_trip": after_trip,
        "margin_after_trip": after_trip - floor,
        "lowest": low, "path": path,
        "shortfall": max(Decimal(0), floor - low["cash"]),
        "wait_until": wait_until,
        "investments": investments,
        "accounts_now": {"checking": checking, "savings": savings, "card_owed": card_owed},
    }


import re as _re

AIRLINES = r"COPA AIR|AMERICAN AI|ALASKA AIR|SOUTHWES|UNITED|DELTA|JETBLUE|LATAM|AZUL|GOL LINHAS|AVIANCA|FRONTIER|SPIRIT|KOREAN AIR|MIAT"
LODGING = r"AIRBNB|HOTEL|BOOKING\.COM|COURTYARD|MARRIOTT|HILTON|HYATT|VRBO|HOSTEL|INN\b"
# Airline memos carry the passenger, the travel date and the route, e.g.
# "LUIZA LEITETEIXEIRA 12/05 SFO/PTY ONEWAY" or "TEIXEIRA/LUI 06/19 SFO/ORD RNDTRP ORD/SFO".
FLIGHT_MEMO = _re.compile(r"^(?P<who>.*?)\s+(?P<mm>\d\d)/(?P<dd>\d\d)\s+(?P<route>[A-Z]{3}/[A-Z]{3})\s*(?P<kind>ONEWAY|RNDTRP)?")


def travel_kind(row):
    """flights, lodging, on the trip, or paid back (friends' shares of a trip I paid)."""
    if _d(row["amount"]) > 0:
        return "paidback"
    text = f"{row['description']} {row.get('memo', '')}".upper()
    if _re.search(AIRLINES, text):
        return "flights"
    if _re.search(LODGING, text):
        return "lodging"
    return "on_trip"


def flight_info(row):
    """Travel date (YYYY-MM-DD), route and passenger from an airline memo, or None."""
    m = FLIGHT_MEMO.match(row.get("memo") or "")
    if not m:
        return None
    paid = row["date"]
    y = int(paid[:4])
    mm, dd = int(m["mm"]), int(m["dd"])
    if (mm, dd) < (int(paid[5:7]), int(paid[8:10])):
        y += 1   # a flight dated before the purchase is next year's
    return {"travel_date": f"{y}-{mm:02d}-{dd:02d}", "route": m["route"], "passenger": m["who"].strip(),
            "kind": (m["kind"] or "").lower()}


def travel_breakdown(rows, today):
    """Travel by kind and month, plus every flight with its travel date (to see what is prepaid)."""
    kinds = ["flights", "lodging", "on_trip", "paidback"]
    by = defaultdict(lambda: defaultdict(Decimal))
    flights = []
    for r in rows:
        if r["category"] != "travel":
            continue
        k, m = travel_kind(r), r.get("month") or r["date"][:7]
        by[m][k] += -_d(r["amount"])          # paid back shows as negative spending
        if k == "flights":
            info = flight_info(r)
            flights.append({"paid_on": r["date"], "amount": -_d(r["amount"]), **(info or {}),
                            "upcoming": bool(info and info["travel_date"] > today)})
    months = sorted(by)
    return {"kinds": kinds, "months": [{"month": m, **{k: by[m][k] for k in kinds},
                                        "net": sum((by[m][k] for k in kinds), Decimal(0))} for m in months],
            "flights": sorted(flights, key=lambda f: f.get("travel_date") or f["paid_on"]),
            "prepaid_upcoming": sum((f["amount"] for f in flights if f["upcoming"]), Decimal(0))}


ARRIVAL = _re.compile(r"ARRIVAL DATE (\d\d)/(\d\d)/(\d\d)")


def trip_month(row):
    """The month a travel expense is used: a flight's travel date, a hotel's arrival date,
    otherwise the month it was paid (e.g. Airbnb, whose statement line has no stay dates)."""
    info = flight_info(row) if travel_kind(row) == "flights" else None
    if info:
        return info["travel_date"][:7]
    m = ARRIVAL.search(row.get("memo") or "")
    if m:
        return f"20{m[3]}-{m[1]}"
    return row.get("month") or row["date"][:7]


def by_trip_month(rows, rules=(), chosen=None):
    """Copy of rows where travel counts in the month of the trip instead of the month paid.

    chosen: {txn_id: "YYYY-MM"}, the month the person picked for a travel expense; it wins over
    everything else (statements often don't say when the trip was).
    A memory rule with trip_months (e.g. a ski house for January and February) spreads each of
    its transactions evenly over those months, to the cent.
    """
    spread = {r["id"]: r["trip_months"] for r in rules if r.get("trip_months")}
    chosen = chosen or {}
    out = []
    for r in rows:
        if r["category"] != "travel":
            out.append(r)
        elif r.get("txn_id") in chosen:
            out.append({**r, "month": chosen[r["txn_id"]]})
        elif r.get("rule") in spread:
            months = spread[r["rule"]]
            cents = int((_d(r["amount"]) * 100).to_integral_value())
            share, rem = divmod(abs(cents), len(months))
            sign = -1 if cents < 0 else 1
            for i, m in enumerate(months):
                part = sign * (share + (1 if i < rem else 0))
                out.append({**r, "month": m, "amount": f"{Decimal(part) / 100:.2f}"})
        else:
            out.append({**r, "month": trip_month(r)})
    return out


def goal_status(*, checking, savings, card_owed, floors, monthly_inflow, monthly_spending):
    """Am I on track with my minimums (e.g. $2,500 in checking and $10,000 in savings)?

    - behind:   cash (checking + savings - card bill) is below the minimums now
    - tight:    above them, but by less than one month of usual spending
    - on_track: above them by at least one month of usual spending
    Also: how much cash grows per month, and in how many months the cushion reaches one month
    of spending (None if it never would, i.e. no monthly surplus).
    """
    checking, savings, card_owed = map(_d, (checking, savings, card_owed))
    spend, inflow = _d(monthly_spending), _d(monthly_inflow)
    floor = sum((_d(v) for v in floors.values()), Decimal(0))
    cash = checking + savings - card_owed
    margin, surplus = cash - floor, inflow - spend
    status = "behind" if margin < 0 else "tight" if margin < spend else "on_track"
    months_to_cushion = None
    if status != "on_track" and surplus > 0:
        need = spend - margin
        # ceiling; note Decimal // truncates toward zero, so -(-a // b) would round down here
        months_to_cushion = int((need / surplus).to_integral_value(rounding=ROUND_CEILING))
    per_account = {k: {"balance": v, "minimum": _d(floors[f"bofa_{k}"]), "ok": v >= _d(floors[f"bofa_{k}"])}
                   for k, v in (("checking", checking), ("savings", savings)) if f"bofa_{k}" in floors}
    return {"status": status, "cash": cash, "floor": floor, "margin": margin,
            "surplus_per_month": surplus, "months_to_cushion": months_to_cushion,
            "usual_spending": spend, "per_account": per_account}


def month_detail(rows, month, full_months, avg_net, avg_total):
    """One month in detail, from the same rows and rules as spending_by_month:
      categories: net spending per category this month, with that category's average per full month
      pace:       cumulative net spending by day of month, this month and a typical full month
      merchants:  the merchants that cost the most this month (net)
      biggest:    the five largest single outflows
    A payment that counts for another month (rent paid early, a trip spread over its months) counts on
    day 1 of the month it counts for."""
    def counts(r):
        return r.get("month") or r["date"][:7]

    def day(r):
        return int(r["date"][8:10]) if r["date"][:7] == counts(r) else 1

    spend = [r for r in rows if r.get("category") and r["category"] not in NOT_SPENDING]
    mine = [r for r in spend if counts(r) == month]

    cats = defaultdict(Decimal)
    for r in mine:
        cats[r["category"]] -= _d(r["amount"])
    categories = sorted(({"category": c, "net": v, "avg": avg_net.get(c)} for c, v in cats.items() if v),
                        key=lambda x: -x["net"])

    def cumulative(rs):
        daily = defaultdict(Decimal)
        for r in rs:
            daily[day(r)] -= _d(r["amount"])
        out, run = [], Decimal(0)
        for d in range(1, 32):
            run += daily.get(d, Decimal(0))
            out.append(run)
        return out

    this = cumulative(mine)
    typical = None
    if full_months:
        curves = [cumulative([r for r in spend if counts(r) == m]) for m in full_months]
        typical = [(sum((c[i] for c in curves), Decimal(0)) / len(curves)).quantize(Decimal("0.01")) for i in range(31)]

    merch = defaultdict(lambda: {"net": Decimal(0), "n": 0, "category": None})
    for r in mine:
        key = re.sub(r"\\(.)", r"\1", (r.get("pattern") or "").lstrip("^")) or r.get("description", "")[:30]
        m = merch[key]
        m["net"] -= _d(r["amount"])
        m["n"] += 1
        m["category"] = m["category"] or r["category"]
    merchants = sorted(({"merchant": k, **v} for k, v in merch.items() if v["net"] > 0), key=lambda x: -x["net"])[:6]

    biggest = sorted((r for r in mine if _d(r["amount"]) < 0), key=lambda r: _d(r["amount"]))[:5]
    return {
        "month": month, "full": month in full_months,
        "total": sum(cats.values(), Decimal(0)), "avg_total": avg_total,
        "categories": categories, "pace": {"this": this, "typical": typical},
        "merchants": merchants,
        "biggest": [{"date": r["date"], "description": r.get("description", ""), "category": r["category"],
                     "amount": _d(r["amount"])} for r in biggest],
    }

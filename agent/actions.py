"""Ranked next actions: "tell me in 30 seconds if I'm okay, and what to change."

Deterministic: each rule looks at tool outputs and proposes at most one action, with the money
at stake and a one-line reason built from those numbers. Actions are ranked by a score
(money at stake, then urgency) and the top 3 are shown. I can mark one done, snooze it (comes
back after 7 days) or dismiss it (never again). Guidance, not advice: every action is about my
own data, goals or bookkeeping, never an investment or a transfer.
"""

from datetime import date, timedelta


MONTHS = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()


def _month(ym):
    return f"{MONTHS[int(ym[5:7]) - 1]} {ym[:4]}"


def _m(v):
    v = float(v)
    from agent.explain import money   # follows the person's currency ($ or R$)
    return money(v)


def candidates(*, goal, spending, pending_refunds, unchecked_ai, estimated_months, statements_end, today, labels=None):
    """goal/spending: tool outputs (strings or numbers); returns a list of action dicts."""
    out = []
    # 1. Money someone owes me
    for p in pending_refunds:
        amt = float(p["amount"])
        out.append({"id": f"refund:{p['id']}", "title": f"Follow up on the {_m(amt)} refund",
                    "reason": f"{p['what']}. It hasn't come back yet.", "stake": amt, "urgency": 3})
    # 2. Savings minimums
    status, margin = goal["status"], float(goal["margin"])
    if status == "behind":
        out.append({"id": "goal:behind", "title": "Get back above your minimums",
                    "reason": f"Cash is {_m(-margin)} below the minimums you set ({_m(goal['floor'])}).",
                    "stake": -margin, "urgency": 3})
    elif status == "tight":
        out.append({"id": "goal:tight", "title": "Check big purchases before you make them",
                    "reason": f"You are only {_m(margin)} above your minimums, less than one month of usual "
                              f"spending ({_m(goal['usual_spending'])}). Use “Does it fit?” first.",
                    "stake": float(goal["usual_spending"]) - margin, "urgency": 2})
    # 3. A category well above its own average in the latest full month
    full = [m for m in spending["months"] if not m["partial"]]
    if full:
        last = full[-1]
        spikes = []
        for c, avg in spending["avg_net"].items():
            avg, v = float(avg), float(last["net"][c])
            if avg > 50 and v > 1.5 * avg and v - avg > 150:
                spikes.append((v - avg, c, v, avg))
        if spikes:
            extra, c, v, avg = max(spikes)
            out.append({"id": f"spike:{last['month']}:{c}", "category": c,
                        "title": f"Look at {(labels or {}).get(c, c)} in {_month(last['month'])}",
                        "reason": f"{_m(v)} that month vs {_m(avg)} on average.",
                        "stake": extra, "urgency": 1})
    # 4. Bookkeeping that makes everything else more accurate
    if unchecked_ai:
        out.append({"id": "review:unchecked", "title": f"Skim {unchecked_ai} transactions the AI filed alone",
                    "reason": "Each check measures and improves how often its confident answers are right.",
                    "stake": 0, "urgency": 1})
    if estimated_months:
        out.append({"id": "data:estimate", "title": "Import the statements behind an estimate",
                    "reason": f"{len(estimated_months)} month(s) use an estimate ({', '.join(_month(m) for m in estimated_months)}).",
                    "stake": 0, "urgency": 1})
    if statements_end and date.fromisoformat(statements_end) < date.fromisoformat(today) - timedelta(days=20):
        out.append({"id": f"data:stale:{statements_end}", "title": "Download your latest statements",
                    "reason": f"Your data ends on {statements_end}; spending since then isn't included.",
                    "stake": 0, "urgency": 2})
    return out


def rank(actions, state, today, top=3):
    """Drop done/dismissed and still-snoozed actions; order by money at stake, then urgency."""
    live = []
    for a in actions:
        s = state.get(a["id"], {})
        if s.get("status") in ("done", "dismissed"):
            continue
        if s.get("status") == "snoozed" and s.get("until", "") > today:
            continue
        live.append(a)
    live.sort(key=lambda a: (-(a["stake"] > 0), -a["urgency"], -a["stake"]))
    return live[:top], len(live)

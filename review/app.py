"""Review screen for my real transactions: approve or correct each category, and turn a
correction into a memory rule that applies to similar transactions.

Final category, in order of precedence:
  1. my decision on that exact transaction (data/private/decisions.json)
  2. a memory rule (data/private/memory.json; newest rule first)
  3. the LLM's answer (predictions.csv)

Before a new rule is saved, the page shows every transaction it would change and flags
any confident answer it would overwrite, so an over-broad rule cannot pass silently.
Everything runs on 127.0.0.1 and reads and writes only data/private/.

    .venv/bin/python -m review.app            # then open http://127.0.0.1:8766
"""

import argparse
import json
import re
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from agent.common import canonical, categories, now, read_csv  # noqa: E402
from agent.guardrails import (WHY as CONTEXT_WHY, MARKETPLACE_DEFAULT, marketplace,  # noqa: E402
                              marketplace_pattern, needs_context)
from agent.memory import compile_rules, load as load_rules, lookup  # noqa: E402
from agent.tools import apply_splits, trip_month, counts_for_month, coverage, spending_by_month, to_json, travel_breakdown, trip_fit, by_trip_month, goal_status, month_detail  # noqa: E402

PRIVATE = ROOT / "data" / "private"
PAGE = Path(__file__).with_name("review.html")


def atomic_write(path, obj):
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(obj, indent=2, ensure_ascii=False) + "\n")
    tmp.replace(path)


PROCESSOR = r"(PAYPAL|PP|SQ|TST|SP|STRIPE|VENMO|CASH ?APP|GOOGLE|GOOGLE PAY|AMZN|POS|ACH|CHECKCARD|PURCHASE)\s*\*?"


SAFE_PATTERN_LEN = 200


def unsafe_pattern(pattern):
    """Why a user-supplied rule pattern is refused, or None. Rule patterns run on every transaction on
    every request, and anyone can send one to the online demo, so patterns that can backtrack
    exponentially (a quantified group, like (a+)+ or (a|aa)*, or a back-reference) are not accepted.
    The patterns the app suggests (an escaped merchant prefix) always pass."""
    if not isinstance(pattern, str) or not 0 < len(pattern) <= SAFE_PATTERN_LEN:
        return f"pattern must be 1-{SAFE_PATTERN_LEN} characters"
    body = re.sub(r"\\.", "", pattern)          # ignore escaped characters
    if re.search(r"\)[*+?{]", body):
        return "a group followed by *, +, ? or {} is not allowed"
    if re.search(r"[*+?}]\s*[*+{]", body) or re.search(r"\\[1-9]", pattern):
        return "nested quantifiers and back-references are not allowed"
    try:
        re.compile(pattern)
    except re.error as e:
        return f"invalid pattern: {e}"
    return None


def suggest_pattern(desc):
    """A merchant key: the description up to the first ID-like part (Conf#, DES:, long numbers).
    A marketplace's key is the brand alone ("AMAZON.COM*2K4X9" and "AMZN Mktp US*R83" are both Amazon)."""
    mk = marketplace(desc)
    if mk:
        return marketplace_pattern(mk)
    key = re.split(r'\s+for "|\s+Conf#|\s+DES:|\s+ID:|\s*#\s*\d|\*?(?=[A-Z]*\d)[A-Z0-9]{6,}|\s\d{3,}|\d{3}-\d', desc)[0]
    key = key.rstrip(" *-#.")
    # A payment processor or P2P prefix alone ("PAYPAL", "SQ", "VENMO") is not a merchant: a rule on
    # it would re-file every merchant behind that processor. Keep the next token too.
    if len(key) < 4 or re.fullmatch(PROCESSOR, key, re.I):
        key = " ".join(desc.split()[:2]).rstrip(" *-#.")
    return "^" + re.escape(key)


def confirmations_needed(txn):
    """✓s before a suggestion-only rule files by itself: two where context decides (people, airlines)."""
    return 2 if needs_context(txn) else 1


def usual_spending(sp):
    """Average spending per full month without travel; 0 until there is a full month of data."""
    if sp["avg_total_net"] is None:
        return 0
    return sp["avg_total_net"] - (sp["avg_net"].get("travel") or 0)


class Store:
    currency = "USD"   # the one currency amounts are shown in

    def __init__(self, data, preds, memory, decisions, home=PRIVATE, today=None):
        """home holds my own inputs and outputs (balances.json, plan.json, AI logs);
        today fixes the date for a demo dataset (YYYY-MM-DD), otherwise the real date is used."""
        self.home, self._today = Path(home), today
        self.txns = read_csv(data / "transactions.csv")
        self.accounts = {a["account_id"]: a for a in read_csv(data / "accounts.csv")}
        self.preds = {p["txn_id"]: {**p, "category": canonical(p["category"])} for p in read_csv(preds)}
        self.memory_path, self.decisions_path, self.data = memory, decisions, data
        self.cat_ids = {c["id"] for c in categories()}
        rec = data / "reconciliation.csv"
        self.coverage = coverage(read_csv(rec)) if rec.exists() else (None, None)

    def today(self):
        from datetime import date
        return self._today or date.today().isoformat()

    def balances(self):
        """Latest statement balances (checking, savings, all cards summed) plus balances I entered
        (investments)."""
        last = {}
        for r in self.reconciliation():
            if r.get("has_balance") is False:
                continue   # a CSV export states no balance
            last[(r["kind"], r.get("account") or r["kind"])] = r   # statements are in date order
        bal = {}
        for (kind, _), v in last.items():
            as_of = v["period"].split("..")[-1].replace("closing ", "")
            if kind in bal:   # several cards: add up what I owe, keep the oldest date
                bal[kind] = {"balance": f"{float(bal[kind]['balance']) + float(v['end']):.2f}",
                             "as_of": min(bal[kind]["as_of"], as_of)}
            else:
                bal[kind] = {"balance": v["end"], "as_of": as_of}
        for a in self.extra_balances():
            bal[a["type"]] = {"balance": f"{a['balance']:.2f}", "as_of": a["as_of"], "name": a["name"]}
        for kind in ("checking", "savings", "card"):   # an account with no statement counts as zero
            bal.setdefault(kind, {"balance": "0.00", "as_of": None, "missing": True})
        return bal

    def trip(self, cost, month):
        plan = self.plan()
        sp = spending_by_month(apply_splits(self.resolve(), self.memory()["rules"])[0], *self.coverage)
        usual = usual_spending(sp)
        b = self.balances()
        today = self.today()[:7]
        r = trip_fit(checking=b["checking"]["balance"], savings=b["savings"]["balance"],
                     investments=b.get("investments", {}).get("balance", "0"), card_owed=b["card"]["balance"],
                     floors=plan["floors"], monthly_inflow=plan["monthly_inflow_estimate"],
                     monthly_spending=usual, cost=cost, trip_month=month, start_month=today)
        r["inputs"] = {"balances": b, "floors": plan["floors"], "monthly_inflow": plan["monthly_inflow_estimate"],
                       "inflow_note": plan.get("inflow_note", ""), "monthly_spending": usual,
                       "spending_months": sp["complete_months"], "cost": cost, "trip_month": month,
                       "start_month": today}
        return to_json(r)

    def actions(self, top=3):
        from agent.actions import candidates, rank
        rules = {r["id"]: r for r in self.memory()["rules"]}
        rows = self.resolve()
        pending = [{"id": t["rule"], "amount": f"{-float(t['amount']):.2f}", "what": rules[t["rule"]]["note"].split(";")[0]}
                   for t in rows if t["rule"] and rules[t["rule"]].get("pending_refund")]
        paid, trip = self.spending("paid"), self.spending("trip")
        b = self.balances()
        ends = [v["as_of"] for k, v in b.items() if k != "investments" and v.get("as_of")]
        acts = candidates(goal=to_json(self.goal()), spending=trip, pending_refunds=pending,
                          unchecked_ai=sum(1 for t in rows if t["src"] == "ai_high"),
                          estimated_months=[m["month"] for m in paid["months"] if m.get("estimated")],
                          statements_end=min(ends) if ends else None, today=self.today(),
                          labels={c["id"]: c["label"] for c in categories()})
        shown, live = rank(acts, self.action_state(), self.today(), top=top)
        return {"top": shown, "live": live}

    def set_action(self, action_id, status):
        from datetime import date, timedelta
        state = self.action_state()
        if status == "reset":
            state.pop(action_id, None)
        else:
            entry = {"status": status, "at": now()}
            if status == "snoozed":
                entry["until"] = (date.fromisoformat(self.today()) + timedelta(days=7)).isoformat()
            state[action_id] = entry
        self.save_action_state(state)

    # Storage hooks: files here; the online version (cloud/store.py) keeps them in Postgres per user.
    def reconciliation(self):
        rec = self.data / "reconciliation.csv"
        return read_csv(rec) if rec.exists() else []

    def plan(self):
        return json.loads((self.home / "plan.json").read_text())

    def extra_balances(self):
        extra = self.home / "balances.json"
        return json.loads(extra.read_text())["accounts"] if extra.exists() else []

    def action_state(self):
        p = self.home / "actions.json"
        return json.loads(p.read_text()) if p.exists() else {}

    def save_action_state(self, state):
        atomic_write(self.home / "actions.json", state)

    def rules(self):
        return compile_rules(self.memory()["rules"], extra=[c["id"] for c in self.custom_categories()])

    # --- A person's own categories, named from "Other" --------------------------------------------
    # When something lands in "Other", the person can say what it is ("Pets"). That becomes a category
    # of their own: it appears in their lists and charts, the transaction moves there, and a memory rule
    # sends similar transactions there next time instead of "Other". Stored with their memory, so it is
    # theirs alone (and per dataset online). Spending categories only: income, transfers and
    # reimbursable keep their fixed meaning.
    MAX_CUSTOM_CATEGORIES = 20

    def custom_categories(self):
        return self.memory().get("custom_categories", [])

    def all_categories(self):
        """Every category this person can use, in alphabetical order, with Other last."""
        cats = categories() + [{"id": c["id"], "label": c["label"], "description": "Your own category"}
                               for c in self.custom_categories()]
        return sorted(cats, key=lambda c: (c["id"] == "other", c["label"].lower()))

    def valid_categories(self):
        return self.cat_ids | {c["id"] for c in self.custom_categories()}

    # --- Charts a person asks for (agent/charts.py) ------------------------------------------------
    def chart_context(self):
        sp = self.spending("paid")
        return ({c["id"]: c["label"] for c in self.all_categories()},
                {a: v["name"] for a, v in self.accounts.items()},
                [m["month"] for m in sp["months"]])

    def chart_rows(self):
        rows, _ = apply_splits(self.resolve(), self.memory()["rules"])
        return rows

    def _chart(self, spec):
        from agent.charts import chart_data
        cats, accts, _ = self.chart_context()
        return chart_data(self.chart_rows(), spec, cats, accts)

    def model_cost(self, cost):
        """Where a model call's cost is recorded (the online version logs it per user)."""

    def chart_allowed(self):
        """The online version checks daily limits and the app's budget here."""

    def ask_chart(self, request):
        from agent.charts import ask_spec, validate
        from agent.llm_categorizer import client
        import os
        request = " ".join(str(request).split())[:300]
        if len(request) < 3:
            raise ValueError("Say what you'd like to see, for example: “Groceries by month”.")
        if not os.environ.get("OPENAI_API_KEY"):
            raise ValueError("Asking for charts needs the AI, which is not switched on here.")
        self.chart_allowed()
        cats, accts, months = self.chart_context()
        raw, cost = ask_spec(request, cats, accts, months, client())
        self.model_cost(cost)
        spec, problems = validate(raw, cats, accts, months)
        spec["request"] = request
        if not spec["supported"]:
            return {"spec": spec, "data": None, "problems": problems}
        return {"spec": spec, "data": self._chart(spec), "problems": problems}

    def preview_chart(self, spec):
        """A chart from a ready-made or edited specification: validated, computed, not saved. No AI call."""
        from agent.charts import validate
        cats, accts, months = self.chart_context()
        clean, problems = validate(spec, cats, accts, months)
        clean["request"] = " ".join(str(spec.get("request", "")).split())[:300]
        return {"spec": clean, "data": self._chart(clean) if clean["supported"] else None, "problems": problems}

    def charts(self):
        out = []
        for c in self.memory().get("charts", []):
            try:
                out.append({"spec": c, "data": self._chart(c)})
            except Exception:   # a chart that no longer fits the data (e.g. a deleted category) is skipped
                continue
        return out

    def save_chart(self, spec):
        from agent.charts import MAX_SAVED, validate
        cats, accts, months = self.chart_context()
        clean, _ = validate(spec, cats, accts, months)
        if not clean["supported"]:
            raise ValueError("That chart can't be saved.")
        mem = self.memory()
        charts = mem.setdefault("charts", [])
        if len(charts) >= MAX_SAVED:
            raise ValueError(f"You can keep up to {MAX_SAVED} charts; delete one first.")
        clean["id"] = f"ch_{len(charts) + 1}_{now()[11:19].replace(':', '')}"
        clean["request"] = " ".join(str(spec.get("request", "")).split())[:300]
        charts.append(clean)
        self.save_memory(mem)
        return clean["id"]

    def delete_chart(self, chart_id):
        mem = self.memory()
        mem["charts"] = [c for c in mem.get("charts", []) if c.get("id") != chart_id]
        self.save_memory(mem)

    def marketplace_choice(self):
        """How this person files marketplace purchases (rules of thumb): shopping, own or ask."""
        r = self.rubric() if hasattr(self, "rubric") else {}
        return (r or {}).get("marketplace", "shopping")

    def marketplace_category(self):
        if self.marketplace_choice() == "own":
            own = next((c["id"] for c in self.memory().get("custom_categories", []) if c["label"].lower() == "marketplace"), None)
            if own:
                return own
        return MARKETPLACE_DEFAULT

    def custom_category(self, label):
        """The id of the person's category called `label`, created if needed (or a standard one with that name)."""
        label = " ".join(str(label).split())[:30]
        if len(label) < 2:
            raise ValueError("Give it a name of at least 2 characters.")
        mem = self.memory()
        mine = mem.setdefault("custom_categories", [])
        hit = next((c for c in mine if c["label"].lower() == label.lower()), None)
        std = next((c for c in categories() if c["label"].lower() == label.lower()), None)
        if std:
            return std["id"], label
        if hit:
            return hit["id"], label
        if len(mine) >= self.MAX_CUSTOM_CATEGORIES:
            raise ValueError(f"You already have {self.MAX_CUSTOM_CATEGORIES} categories of your own.")
        base = "c_" + (re.sub(r"[^a-z0-9]+", "_", label.lower()).strip("_") or "mine")[:30]
        cat, n = base, 2
        while cat in {c["id"] for c in mine}:
            cat, n = f"{base}_{n}", n + 1
        mine.append({"id": cat, "label": label, "added_at": now()})
        self.save_memory(mem)
        return cat, label

    def name_other(self, txn_id, label):
        """Create (or reuse) the person's category called `label` and file this transaction there."""
        cat, label = self.custom_category(label)
        return {"category": cat, "label": label, "learned": self.decide(txn_id, cat)}

    def save_memory(self, mem):
        atomic_write(self.memory_path, mem)

    def categories_list(self):
        return self.all_categories()

    def ask(self, question):
        from agent.agent import ask
        from agent.llm_categorizer import client
        r = ask(question, self, client(), today=self.today(), run_id="agent-app")
        log = self.home / "runs" / "agent"
        log.mkdir(parents=True, exist_ok=True)
        with (log / "questions.jsonl").open("a") as f:
            f.write(json.dumps({"ts": now(), **{k: v for k, v in r.items() if k != "facts"}}, ensure_ascii=False) + "\n")
        return r

    def plan_inputs(self):
        plan = self.plan()
        rows, _ = apply_splits(self.resolve(), self.memory()["rules"])
        sp = spending_by_month(rows, *self.coverage)
        usual = usual_spending(sp)
        return plan, usual

    def goal(self):
        plan, usual = self.plan_inputs()
        b = self.balances()
        return goal_status(checking=b["checking"]["balance"], savings=b["savings"]["balance"],
                           card_owed=b["card"]["balance"], floors=plan["floors"],
                           monthly_inflow=plan["monthly_inflow_estimate"], monthly_spending=usual)

    def facts(self):
        """Everything the summary may say, as preformatted strings computed by the tools."""
        from agent.explain import money
        cats = {c["id"]: c["label"] for c in categories()}
        paid, trip = self.spending("paid"), self.spending("trip")
        g, b = self.goal(), self.balances()
        plan, _ = self.plan_inputs()
        full = trip["complete_months"]
        avg_trip = {k: float(v) for k, v in trip["avg_net"].items() if v is not None}
        top = sorted(avg_trip.items(), key=lambda kv: -kv[1])[:5]
        rules = {r["id"]: r for r in self.memory()["rules"]}
        pending = [{"what": rules[t["rule"]]["note"], "amount": money(-float(t["amount"]))}
                   for t in self.resolve() if t["rule"] and rules[t["rule"]].get("pending_refund")]
        upcoming = [f for f in trip["travel"]["flights"] if f["upcoming"]]
        return {
            "period": f"{full[0]} to {full[-1]} ({len(full)} full months)" if full else "",
            "average_spending_per_month": money(trip["avg_total_net"]) if full else "no full month yet",
            "average_spending_per_month_counting_travel_when_paid": money(paid["avg_total_net"]) if full else "no full month yet",
            "average_spending_per_month_without_travel": money(float(trip["avg_total_net"]) - avg_trip.get("travel", 0)) if full else "no full month yet",
            "top_categories_average_per_month": [{"category": cats.get(c, c), "average": money(v)} for c, v in top],
            "travel": {"already_paid_for_upcoming_trips": money(trip["travel"]["prepaid_upcoming"]),
                       "upcoming_trips": [{"travel_date": f.get("travel_date"), "route": f.get("route"),
                                           "amount": money(f["amount"])} for f in upcoming]},
            "my_minimums": {"checking": money(plan["floors"]["bofa_checking"]),
                            "savings": money(plan["floors"]["bofa_savings"]), "total": money(g["floor"])},
            "goal": {"status": g["status"].replace("_", " "), "cash_now_after_card_bill": money(g["cash"]),
                     "above_minimums_by": money(g["margin"]),
                     "usual_monthly_inflow": money(plan["monthly_inflow_estimate"]),
                     "usual_savings_per_month": money(g["surplus_per_month"]),
                     "months_until_cushion_of_one_month_of_spending": str(g["months_to_cushion"]) if g["months_to_cushion"] else "already there"},
            "investments_not_counted_as_cash": money(b["investments"]["balance"]) if "investments" in b else "none",
            "pending_refunds": pending,
            "data_notes": [
                f"Balances are from the latest statements ({b['card']['as_of']} to {b['savings']['as_of']}); later spending is not included."]
                + (["Housing for some months is an estimate until Venmo statements are imported."]
                   if any(m.get("estimated") for m in paid["months"]) else []),
        }

    def summary(self):
        from agent.explain import summarize
        from agent.llm_categorizer import client
        facts = self.facts()
        r = summarize(facts, client(), run_id="explain-real")
        r["facts"], r["created_at"] = facts, now()
        out = self.home / "runs" / "explain"
        out.mkdir(parents=True, exist_ok=True)
        atomic_write(out / "latest.json", r)
        return r

    def last_summary(self):
        p = self.home / "runs" / "explain" / "latest.json"
        return json.loads(p.read_text()) if p.exists() else None

    def spending(self, view="paid"):
        rows, estimated = apply_splits(self.resolve(), self.memory()["rules"])
        rules = self.memory()["rules"]
        result = spending_by_month(by_trip_month(rows, rules, self.trip_months()) if view == "trip" else rows, *self.coverage)
        result["view"] = view
        for m in result["months"]:
            m["estimated"] = m["month"] in estimated
        result["travel"] = travel_breakdown(rows, self.today())
        return to_json(result)

    def trip_months(self):
        """{txn_id: "YYYY-MM"}: the trip month I chose for travel expenses."""
        return dict(self.memory().get("trip_month_by_txn", {}))

    def set_trip_month(self, txn_id, month):
        mem = self.memory()
        chosen = mem.setdefault("trip_month_by_txn", {})
        if month:
            chosen[txn_id] = month
        else:
            chosen.pop(txn_id, None)
        self.save_memory(mem)

    def month_detail(self, month, view="paid"):
        """A month in detail for the Home page, from the same rows as the spending chart."""
        rules = self.memory()["rules"]
        rows, _ = apply_splits(self.resolve(), rules)
        rows = by_trip_month(rows, rules, self.trip_months()) if view == "trip" else rows
        sp = spending_by_month(rows, *self.coverage)
        d = month_detail(rows, month, sp["complete_months"], sp["avg_net"], sp["avg_total_net"])
        d["months"] = [m["month"] for m in sp["months"]]
        d["view"] = view
        return to_json(d)

    def memory(self):
        return json.loads(self.memory_path.read_text())

    def decisions(self):
        return json.loads(self.decisions_path.read_text()) if self.decisions_path.exists() else {}

    def resolve(self, rules=None, decisions=None):
        rules = self.rules() if rules is None else rules
        decisions = self.decisions() if decisions is None else decisions
        mk_choice, mk_cat = self.marketplace_choice(), self.marketplace_category()
        chosen_trip = self.trip_months()
        out = []
        for t in self.txns:
            p = self.preds[t["txn_id"]]
            d = decisions.get(t["txn_id"])
            r = lookup(rules, t)
            mk = marketplace(t)
            if d:
                cat, src, why = canonical(d["category"]), "you", "You decided this"
            elif r and r.get("soft"):   # learned from one answer, but context-dependent: suggest, don't file
                n = confirmations_needed(t)
                cat, src, why = r["category"], "ai_medium", (f"Suggested from your earlier answer (rule “{r['id']}”). "
                                                             + ("✓ to confirm; after two confirmations it is filed for you." if n == 2
                                                                else "✓ once to confirm, and similar ones are filed for you from then on."))
            elif r:
                cat, src, why = r["category"], "memory", f"Memory rule “{r['id']}”: {r.get('note', '')}"
            elif mk and mk_choice == "ask":   # the person chose to decide each marketplace purchase
                cat, src = (p["category"] if p["category"] in self.cat_ids else MARKETPLACE_DEFAULT), "ai_medium"
                why = f"{mk} purchase: you chose to decide these yourself (rules of thumb)."
            elif mk:   # a marketplace: the statement can't say what was bought (agent/guardrails.py)
                cat, src = mk_cat, "ai_high"
                why = (f"{mk} purchase: filed as {'Marketplace' if mk_cat != MARKETPLACE_DEFAULT else 'Shopping'}, "
                       "since the statement doesn't say what you bought. Know what it was? Change it; only this purchase changes.")
            else:
                cat, src, why = p["category"], f"ai_{p['confidence']}", p["reason"]
                ctx = needs_context(t) if src == "ai_high" else None
                if ctx:   # guardrail: the AI may not file these on its own (docs/RESULTS.md, real-data accuracy)
                    src, why = "ai_medium", f"{CONTEXT_WHY[ctx]} The AI suggests: {p['reason']}"
            month = counts_for_month(t["date"], r.get("month_rule") if r else None)
            out.append({**t, "category": cat, "src": src, "why": why, "month": month,
                        "rule": r["id"] if r and not d else "",
                        "ai_category": p["category"], "ai_confidence": p["confidence"],
                        "account_name": self.accounts[t["account_id"]]["name"],
                        "pattern": suggest_pattern(t["description"]), "marketplace": mk or "",
                        "decided_at": d.get("decided_at", "") if d else ""})
            if cat == "travel":
                out[-1]["trip_month"] = chosen_trip.get(t["txn_id"]) or trip_month(out[-1])
                out[-1]["trip_month_chosen"] = t["txn_id"] in chosen_trip
        return out

    def decide(self, txn_id, category, learn=True):
        """Save my answer for this transaction, then learn from it so similar ones need no answer."""
        self.record_trust([txn_id], category)
        self.save_decision(txn_id, category)
        return self.learn(txn_id, category) if learn else None

    # --- Trust per category ------------------------------------------------------------------------
    # The one-time check of the AI's work keeps asking about every new merchant. Trust lets it stop
    # asking where the AI has proven right *for me*: in a category where I confirmed its confident
    # answers at least TRUST_MIN times and corrected at most 1 in 10, new merchants are no longer
    # sent to the check. One correction later can take the trust away again.
    TRUST_MIN = 5

    def record_trust(self, txn_ids, category, unit=1):
        """Count my verdict on the AI's confident answers (each merchant group counts once)."""
        rows = {t["txn_id"]: t for t in self.resolve()}
        firsts = [rows[t] for t in txn_ids if t in rows and rows[t]["src"] == "ai_high"]
        if not firsts:
            return
        ai = firsts[0]["ai_category"]
        mem = self.memory()
        tr = mem.setdefault("trust", {}).setdefault(ai, {"ok": 0, "fixed": 0})
        tr["ok" if category == ai else "fixed"] += unit
        self.save_memory(mem)

    def trusted(self):
        t = self.memory().get("trust", {})
        return {c for c, v in t.items() if v["ok"] >= self.TRUST_MIN and v["fixed"] * 10 <= v["ok"]}



    def undo(self, txn_id):
        self.remove_decision(txn_id)
        self.unlearn(txn_id)

    def undo_many(self, txn_ids):
        """Take back several answers at once (and the rules they created, unless later answers confirmed them)."""
        ids = set(txn_ids)
        self.remove_decisions(ids)
        mem, kept = self.memory(), self.decisions()
        desc = {t["txn_id"]: t["description"] for t in self.txns}

        def supported(r):   # a rule an undone answer created stays only if an answer I kept still backs it
            rx = re.compile(r["match"], re.I)
            return any(v["category"] == r["category"] and rx.search(desc.get(k, "")) for k, v in kept.items())
        keep = [r for r in mem["rules"] if not (r.get("from_txn") in ids and not supported(r))]
        if len(keep) != len(mem["rules"]):
            mem["rules"] = keep
            self.save_memory(mem)
        return len(ids)

    def remove_decisions(self, txn_ids):
        d = self.decisions()
        for t in txn_ids:
            d.pop(t, None)
        atomic_write(self.decisions_path, d)

    def save_decision(self, txn_id, category):
        d = self.decisions()
        d[txn_id] = {"category": category, "decided_at": now()}
        atomic_write(self.decisions_path, d)

    def remove_decision(self, txn_id):
        d = self.decisions()
        d.pop(txn_id, None)
        atomic_write(self.decisions_path, d)

    def learn(self, txn_id, category):
        """Turn one review answer into memory for similar transactions.

        - Same merchant key as the review screen suggests (never a processor prefix alone).
        - If a rule already gives this category, count a confirmation instead; a suggestion-only rule
          becomes a filing rule after one confirmation (two for payments between people and airlines).
        - Suggestion-only ("soft") when the category depends on context (payments between people,
          airline charges), when the new rule would change an answer from an older rule of mine, or when
          the AI had confidently put this merchant's transactions in more than one category (a sign the
          key covers different kinds of purchase). Those then show up in review, pre-filled, instead of
          being silently re-filed: the guard against the over-broad rules found earlier.
          Overriding the AI's one confident category for a merchant is a convention of mine, and is
          filed from then on (second user test: suggestions that always waited for a ✓ meant every new
          month asked the same questions again).
        - A marketplace purchase teaches nothing about the next one (it can be anything): no rule; the
          page offers to make this category the default for that marketplace instead.
        Returns what was learned, for the page to show."""
        t = next(x for x in self.txns if x["txn_id"] == txn_id)
        mem = self.memory()
        current = lookup(compile_rules(mem["rules"], extra=[c["id"] for c in mem.get("custom_categories", [])]), t)
        if current and current["category"] == category:
            for r in mem["rules"]:
                if r["id"] == current["id"]:
                    r["confirmations"] = r.get("confirmations", 0) + 1
                    if r.get("soft") and r["confirmations"] >= confirmations_needed(t):
                        r["soft"] = False
                        r["note"] = r.get("note", "") + "; confirmed, now filed automatically"
            self.save_memory(mem)
            still = bool(current.get("soft")) and current.get("confirmations", 0) + 1 < confirmations_needed(t)
            return {"rule": current["id"], "confirmed": True, "soft": still,
                    **({} if still or not current.get("soft") else self.similar(current["id"], txn_id))}
        mk = marketplace(t)
        if mk:
            return {"marketplace": mk, "category": category, "pattern": marketplace_pattern(mk)}
        pattern = suggest_pattern(t["description"])
        if len(pattern) < 6:
            return None
        preview = self.preview_rule(pattern, category)
        changed = [c for c in preview["changes"] if c["txn_id"] in set(preview["risky"])]
        over_rule = any(c["src"] == "memory" for c in changed)
        mixed = len({c["category"] for c in changed if c["src"] == "ai_high"}) >= 2
        soft = bool(needs_context(t)) or over_rule or mixed
        n = 1 + sum(1 for r in mem["rules"] if r["id"].startswith("auto_"))
        rule = {"id": f"auto_{n}", "match": pattern, "category": category, "auto": True, "soft": soft,
                "from_txn": txn_id, "confirmations": 0, "added_at": now(),
                "note": f"Learned from your review on {now()[:10]}" + (" (suggests only)" if soft else "")}
        mem["rules"].insert(0, rule)
        self.save_memory(mem)
        return {"rule": rule["id"], "soft": soft, "category": category,
                "why_soft": needs_context(t) or ("over_rule" if over_rule else "mixed" if mixed else None),
                **self.similar(rule["id"], txn_id)}

    def similar(self, rule_id, except_txn=None):
        """What a learned rule did right away: filed similar transactions, or pre-filled them for one-click approval."""
        rows = [t for t in self.resolve() if t["rule"] == rule_id and t["txn_id"] != except_txn]
        return {"filed": sum(1 for t in rows if t["src"] == "memory"),
                "to_approve": [t["txn_id"] for t in rows if t["src"] == "ai_medium"]}

    def decide_many(self, txn_ids, category, learn="each"):
        """Answer several transactions at once.
        learn="each": every answer confirms the learned rule (approve-all-similar after a suggestion).
        learn="once": one rule from the first, then the rest are saved in one write (checking a whole
        merchant group of the AI's work)."""
        if learn == "once":   # a whole merchant group from the check: one verdict, one rule
            last = self.decide(txn_ids[0], category)
            self.save_decisions(txn_ids[1:], category)
            return last
        last = None
        for tid in txn_ids:
            last = self.decide(tid, category)
        return last

    def save_decisions(self, txn_ids, category):
        if not txn_ids:
            return
        d = self.decisions()
        for tid in txn_ids:
            d[tid] = {"category": category, "decided_at": now()}
        atomic_write(self.decisions_path, d)

    def audit_groups(self, with_trust=False):
        """The AI's unchecked confident answers, grouped by merchant key and category, biggest first:
        one look per merchant instead of one per transaction. Categories I trust are left out."""
        trusted = self.trusted()
        groups, skipped = {}, {}
        for t in self.resolve():
            if t["src"] == "ai_high" and not t["marketplace"]:   # a marketplace default is not the AI's answer
                if t["category"] in trusted:
                    skipped[t["category"]] = skipped.get(t["category"], 0) + 1
                else:
                    groups.setdefault((t["pattern"], t["category"]), []).append(t)
        out = [{"key": k[0], "category": k[1], "n": len(ts), "txn_ids": [t["txn_id"] for t in ts],
                "total": f"{sum(abs(float(t['amount'])) for t in ts):.2f}",
                "examples": [{"date": t["date"], "description": t["description"], "memo": t["memo"],
                              "amount": t["amount"], "account": t["account_name"]} for t in ts[:3]],
                "reason": ts[0]["why"]} for k, ts in groups.items()]
        out = sorted(out, key=lambda g: (-g["n"], -float(g["total"])))
        if not with_trust:
            return out
        trust = self.memory().get("trust", {})
        return {"groups": out, "trusted": [{"category": c, **trust[c], "not_asked": skipped.get(c, 0)}
                                           for c in sorted(trusted)]}

    def unlearn(self, txn_id):
        """Undoing an answer also removes the rule it created, unless later answers confirmed it."""
        mem = self.memory()
        keep = [r for r in mem["rules"] if not (r.get("from_txn") == txn_id and not r.get("confirmations"))]
        if len(keep) != len(mem["rules"]):
            mem["rules"] = keep
            self.save_memory(mem)

    def preview_rule(self, pattern, category):
        rx = re.compile(pattern, re.I)
        rows = self.resolve()
        hits = [r for r in rows if rx.search(r["description"])]
        changes = [r for r in hits if r["src"] != "you" and r["category"] != category]
        risky = [r for r in changes if r["src"] in ("memory", "ai_high")]
        slim = lambda r: {k: r[k] for k in ("txn_id", "date", "description", "amount", "category", "src")}
        return {"matches": len(hits), "changes": [slim(r) for r in changes],
                "risky": [r["txn_id"] for r in risky],
                "kept_by_you": sum(1 for r in hits if r["src"] == "you")}

    def save_rule(self, pattern, category, note):
        mem = self.memory()
        n = 1 + sum(1 for r in mem["rules"] if r["id"].startswith("user_"))
        rule = {"id": f"user_{n}", "match": pattern, "category": category,
                "note": note or "Added in the review screen", "added_at": now()}
        mem["rules"].insert(0, rule)   # newest correction wins
        self.save_memory(mem)
        return rule["id"]

    def delete_rule(self, rule_id):
        mem = self.memory()
        mem["rules"] = [r for r in mem["rules"] if r["id"] != rule_id]
        self.save_memory(mem)


def handle(store, method, path, body, dataset_note=None):
    """The JSON API, shared by the local server and the online version. Returns (status, body)."""
    if method == "GET":
        if path == "/api/state":
            cats = [{"id": c["id"], "label": c["label"], "description": c["description"]} for c in store.all_categories()]
            rules = [{k: v for k, v in r.items() if not k.startswith("_")} for r in store.memory()["rules"]]
            kept = [k for k in store.action_state() if k.startswith("keep:")]
            return 200, {"txns": store.resolve(), "categories": cats, "rules": rules, "dataset_note": dataset_note,
                         "kept": kept, "currency": store.currency}
        if path == "/api/actions":
            return 200, store.actions()
        if path.startswith("/api/month?") or path == "/api/month":
            from urllib.parse import parse_qs, urlparse
            qs = parse_qs(urlparse(path).query)
            month, view = (qs.get("m") or [""])[0], (qs.get("view") or ["paid"])[0]
            if not re.fullmatch(r"20\d\d-(0[1-9]|1[0-2])", month) or view not in ("paid", "trip"):
                return 400, {"error": "m=YYYY-MM and view=paid|trip are required"}
            return 200, store.month_detail(month, view)
        if path == "/api/charts":
            return 200, {"charts": store.charts()}
        if path == "/api/audit":
            return 200, store.audit_groups(with_trust=True)
        if path == "/api/goal":
            return 200, to_json(store.goal())
        if path == "/api/summary":
            return 200, store.last_summary() or {}
        if path in ("/api/spending", "/api/spending?view=paid", "/api/spending?view=trip"):
            return 200, store.spending("trip" if path.endswith("=trip") else "paid")
        return 404, {"error": "not found"}
    if not isinstance(body, dict):
        return 400, {"error": "bad json"}
    known = {t["txn_id"] for t in store.txns}
    cat = body.get("category")
    try:
        if path == "/api/decide":
            if body.get("txn_id") not in known or cat not in store.valid_categories():
                return 400, {"error": "unknown transaction or category"}
            learned = store.decide(body["txn_id"], cat, learn=body.get("learn", True) is not False)
            return 200, {"ok": True, "learned": learned}
        if path == "/api/trip-month":   # the month a travel expense belongs to ("" = let the app decide)
            m = str(body.get("month") or "")
            if body.get("txn_id") not in known or (m and not re.fullmatch(r"20\d\d-(0[1-9]|1[0-2])", m)):
                return 400, {"error": "a known transaction and a month (YYYY-MM) are required"}
            store.set_trip_month(body["txn_id"], m)
            return 200, {"ok": True}
        if path == "/api/decide-batch":   # several answers, each with its own category, in one request
            items = body.get("items")
            if (not isinstance(items, list) or not 0 < len(items) <= 500
                    or any(not isinstance(i, dict) or i.get("txn_id") not in known
                           or i.get("category") not in store.valid_categories() for i in items)):
                return 400, {"error": "items (1-500 known transactions, each with a valid category) are required"}
            for i in items:   # each answer is saved and teaches the app, as a single ✓ would
                store.decide(i["txn_id"], i["category"])
            return 200, {"ok": True, "approved": len(items)}
        if path == "/api/decide-many":
            ids = body.get("txn_ids")
            if not isinstance(ids, list) or not 0 < len(ids) <= 500 or not set(ids) <= known or cat not in store.valid_categories():
                return 400, {"error": "txn_ids (1-500 known transactions) and a valid category are required"}
            how = "once" if body.get("learn") == "once" else "each"
            return 200, {"ok": True, "approved": len(ids), "learned": store.decide_many(ids, cat, how)}
        if path == "/api/chart/preset":
            from agent.charts import PRESETS
            if body.get("id") not in PRESETS:
                return 400, {"error": "unknown chart"}
            return 200, store.preview_chart(PRESETS[body["id"]])
        if path == "/api/chart/ask":
            return 200, store.ask_chart(body.get("request", ""))
        if path == "/api/chart/save":
            if not isinstance(body.get("spec"), dict):
                return 400, {"error": "a chart is required"}
            return 200, {"ok": True, "id": store.save_chart(body["spec"])}
        if path == "/api/chart/delete":
            store.delete_chart(str(body.get("id", ""))[:40])
            return 200, {"ok": True}
        if path == "/api/category/name":
            if body.get("txn_id") not in known:
                return 400, {"error": "unknown transaction"}
            return 200, {"ok": True, **store.name_other(body["txn_id"], body.get("label", ""))}
        if path == "/api/undo-many":
            ids = body.get("txn_ids")
            if not isinstance(ids, list) or not 0 < len(ids) <= 2000 or not set(ids) <= known:
                return 400, {"error": "a list of known transactions is required"}
            return 200, {"ok": True, "undone": store.undo_many(ids)}
        if path == "/api/undo":
            if body.get("txn_id") not in known:
                return 400, {"error": "unknown transaction"}
            store.undo(body["txn_id"])
            return 200, {"ok": True}
        if path in ("/api/rule/preview", "/api/rule/save"):
            pattern = body.get("pattern", "")
            if cat not in store.valid_categories():
                return 400, {"error": "a valid category is required"}
            why = unsafe_pattern(pattern)
            if why:
                return 400, {"error": why}
            if path.endswith("preview"):
                return 200, store.preview_rule(pattern, cat)
            return 200, {"ok": True, "id": store.save_rule(pattern, cat, str(body.get("note", ""))[:300])}
        if path == "/api/summary":
            return 200, store.summary()
        if path == "/api/action":
            if body.get("status") not in ("done", "snoozed", "dismissed", "reset") or not body.get("id"):
                return 400, {"error": "id and status (done|snoozed|dismissed|reset) required"}
            store.set_action(str(body["id"])[:200], body["status"])
            return 200, store.actions()
        if path == "/api/ask":
            q = str(body.get("question", "")).strip()
            if not (2 <= len(q) <= 500):
                return 400, {"error": "question must be 2-500 characters"}
            return 200, store.ask(q)
        if path == "/api/trip":
            try:
                cost = float(body.get("cost"))
            except (TypeError, ValueError):
                cost = -1
            month = str(body.get("month", ""))
            if not (0 < cost < 1e7) or not re.fullmatch(r"20\d\d-(0[1-9]|1[0-2])", month):
                return 400, {"error": "cost must be a positive number and month YYYY-MM"}
            return 200, store.trip(f"{cost:.2f}", month)
        if path == "/api/rule/delete":
            store.delete_rule(str(body.get("id", "")))
            return 200, {"ok": True}
    except re.error as e:
        return 400, {"error": f"invalid pattern: {e}"}
    return 404, {"error": "not found"}


def make_handler(store, port):
    allowed_hosts = {f"127.0.0.1:{port}", f"localhost:{port}"}

    class Handler(BaseHTTPRequestHandler):
        def _send(self, code, body, ctype="application/json"):
            data = body.encode() if isinstance(body, str) else body
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(data)

        def _json(self, code, obj):
            self._send(code, json.dumps(obj, ensure_ascii=False))

        def _host_ok(self):
            # Real bank data: refuse requests addressed to any other host name (DNS rebinding).
            if self.headers.get("Host") in allowed_hosts:
                return True
            self._json(403, {"error": "forbidden host"})
            return False

        def do_GET(self):
            if not self._host_ok():
                return
            if self.path == "/":
                return self._send(200, PAGE.read_bytes(), "text/html; charset=utf-8")
            note = None if store.home == PRIVATE else ("Demo with synthetic data (a made-up analyst, ~$95k). "
                                                       "Nothing here is real.")
            self._json(*handle(store, "GET", self.path, None, note))

        def do_POST(self):
            if not self._host_ok():
                return
            try:
                body = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))) or "{}")
            except json.JSONDecodeError:
                return self._json(400, {"error": "bad json"})
            try:
                self._json(*handle(store, "POST", self.path, body))
            except ValueError as e:   # our own messages for the person (as the online version does)
                self._json(400, {"error": str(e)})

        def log_message(self, *args):
            pass

    return Handler


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8766)
    ap.add_argument("--data", type=Path, default=PRIVATE / "bofa")
    ap.add_argument("--preds", type=Path, default=PRIVATE / "runs" / "llm-v1-bofa" / "predictions.csv")
    ap.add_argument("--memory", type=Path, default=PRIVATE / "memory.json")
    ap.add_argument("--decisions", type=Path, default=PRIVATE / "decisions.json")
    ap.add_argument("--home", type=Path, default=PRIVATE, help="balances.json, plan.json and AI logs")
    ap.add_argument("--today", default=None, help="fix the date (YYYY-MM-DD), for the synthetic demo")
    ap.add_argument("--demo", action="store_true", help="serve the synthetic demo in data/demo")
    a = ap.parse_args()
    if a.demo:
        demo = ROOT / "data" / "demo"
        cfg = json.loads((demo / "demo.json").read_text())
        a.data, a.preds, a.memory, a.decisions, a.home, a.today = (
            demo, demo / "predictions.csv", demo / "memory.json", demo / "decisions.json", demo, cfg["today"])
    store = Store(ROOT / a.data, ROOT / a.preds, ROOT / a.memory, ROOT / a.decisions, ROOT / a.home, a.today)
    print(f"Review screen on http://127.0.0.1:{a.port}  ({len(store.txns)} transactions)", flush=True)
    ThreadingHTTPServer(("127.0.0.1", a.port), make_handler(store, a.port)).serve_forever()


if __name__ == "__main__":
    main()

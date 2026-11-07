"""Each user's rules of thumb for the categories that are personal conventions (config/rubric.json).

The answers become instructions the categorizer must follow, ahead of its general rules."""

import json

from agent.common import ROOT

RUBRIC = ROOT / "config" / "rubric.json"


def questions():
    return json.loads(RUBRIC.read_text())["questions"]


def clean(answers):
    """Keep only known question ids with known option ids."""
    out = {}
    for q in questions():
        a = (answers or {}).get(q["id"])
        if a in {o["id"] for o in q["options"]}:
            out[q["id"]] = a
    return out


def instructions(answers):
    """One line per question: the user's choice, or the default if they haven't answered."""
    lines = []
    for q in questions():
        pick = (answers or {}).get(q["id"], q["default"])
        opt = next((o for o in q["options"] if o["id"] == pick), None) or \
            next(o for o in q["options"] if o["id"] == q["default"])
        lines.append(f"- {opt['instruction']}")
    return "\n".join(lines)

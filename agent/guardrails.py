"""Which transactions the AI must not file on its own, because the right category depends on
context it cannot see.

Found on my real data (docs/RESULTS.md, "Real-data accuracy"): every one of the AI's 16 confident
mistakes was either a payment between people (was this dinner a group split? was this Zelle my
friend paying back the ski house?) or an airline charge (was the ticket for me, or for someone who
paid me back?). Without a memory rule or a decision for them, these always go to review.
"""

import re

P2P = re.compile(r"\b(ZELLE|VENMO|CASH ?APP|APPLE CASH|PAYPAL \*?[A-Z]+ [A-Z]+|PIX)\b", re.I)
AIRLINE = re.compile(
    r"\b(AIRLINES?|AIRWAYS|AIR LINES|COPA AIR|ALASKA AIR|SOUTHWES|UNITED \d|UNITED AIR|AMERICAN AIR|AA\.COM|"
    r"DELTA AIR|JETBLUE|HAWAIIAN AIR|SPIRIT AIRL|FRONTIER AIR|LATAM|AZUL LINHAS|GOL LINHAS|AVIANCA|AEROMEXICO|"
    r"AIR CANADA|AIR FRANCE|BRITISH AIRW|LUFTHANSA|IBERIA|KLM|EMIRATES|TAP AIR|VOLARIS|WESTJET)\b", re.I)


def needs_context(txn):
    """'p2p', 'airline', or None."""
    text = f"{txn.get('description', '')} {txn.get('memo', '')}"
    if P2P.search(text):
        return "p2p"
    if AIRLINE.search(text):
        return "airline"
    return None


WHY = {
    "p2p": "Payment between people: only you know if it was a split, a payback or a gift.",
    "airline": "Airline charge: only you know if the ticket was yours or bought for someone who pays you back.",
}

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


# --- Online marketplaces ----------------------------------------------------------------------------
# From the second user test (my father): "AMAZON.COM*2K4X9" and "MERCADOLIVRE*3PRODUTOS" were each learned as
# a different merchant, and he had to answer the same marketplace again and again. A marketplace purchase can
# be anything (detergent, clothes, a phone), so the statement never says what was bought:
#  - its merchant key is the brand alone, whatever comes after it;
#  - it is filed as Shopping by default (or the person's own default for that marketplace);
#  - fixing one purchase changes only that purchase; a default for all of them is a separate, explicit choice.
# Amazon Prime, Fresh, Kindle, Music and AWS are not the marketplace and are left to the AI.
MARKETPLACES = {
    "Amazon": r"AMZN\s?MKTP|AMZN\.COM|AMAZON\.COM|AMAZON\s?(MKTP|MKTPL|MARKETPLACE|MARKETPL|RETA|SERVICOS|BR\b)|AMZ\s?\*|^AMAZON\s?\*",
    "Mercado Livre": r"MERCADO\s?LIVRE|MERCADOLIVRE|MERCADO\s?LIBRE|MERCADOLIBRE",
    "Shopee": r"SHOPEE",
    "AliExpress": r"ALIEXPRESS",
    "Shein": r"SHEIN",
    "Temu": r"\bTEMU\b",
    "Magalu": r"MAGALU|MAGAZINE\s?LUIZA|MAGAZINELUIZA",
    "Americanas": r"AMERICANAS",
    "eBay": r"\bEBAY\b",
    "Etsy": r"\bETSY\b",
}
_MARKETPLACE_RX = {name: re.compile(rx, re.I) for name, rx in MARKETPLACES.items()}
MARKETPLACE_DEFAULT = "shopping"


def marketplace(txn):
    """The marketplace's name ("Amazon"), or None."""
    desc = txn.get("description", "") if isinstance(txn, dict) else str(txn)
    return next((name for name, rx in _MARKETPLACE_RX.items() if rx.search(desc)), None)


def marketplace_pattern(name):
    """The rule pattern that matches every purchase from this marketplace."""
    return MARKETPLACES[name]

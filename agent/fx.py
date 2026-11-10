"""US dollar / Brazilian real conversion with the Banco Central do Brasil's official PTAX rate.

Each transaction is converted at the PTAX selling rate of its own date (BRL per USD). Weekends and
holidays use the last business day before, which is how PTAX is normally applied. The original amount,
currency and rate are kept with the transaction. If the rate cannot be fetched, the import is refused:
the app never guesses an exchange rate.
"""

import json
import urllib.parse
import urllib.request
from datetime import date, timedelta
from decimal import ROUND_HALF_UP, Decimal

SUPPORTED = ("USD", "BRL")
SYMBOL = {"USD": "$", "BRL": "R$"}
PTAX = ("https://olinda.bcb.gov.br/olinda/servico/PTAX/versao/v1/odata/"
        "CotacaoDolarPeriodo(dataInicial=@dataInicial,dataFinalCotacao=@dataFinalCotacao)")


class FxError(ValueError):
    pass


def fetch_ptax(start, end, opener=urllib.request.urlopen):
    """{YYYY-MM-DD: BRL per USD} for business days from a week before start to end."""
    a = (date.fromisoformat(start) - timedelta(days=7)).strftime("%m-%d-%Y")
    b = date.fromisoformat(end).strftime("%m-%d-%Y")
    query = urllib.parse.urlencode({"@dataInicial": f"'{a}'", "@dataFinalCotacao": f"'{b}'", "$format": "json",
                                    "$select": "cotacaoVenda,dataHoraCotacao"}, safe="@'$,")
    try:
        with opener(f"{PTAX}?{query}", timeout=15) as r:
            values = json.loads(r.read())["value"]
    except Exception:
        raise FxError("Could not get the exchange rate from Banco Central right now; nothing was saved. "
                      "Please try again in a few minutes.") from None
    rates = {}
    for v in values:
        rate = Decimal(str(v["cotacaoVenda"]))
        if not Decimal("1") < rate < Decimal("50"):
            raise FxError("The exchange rate looks wrong; nothing was saved.")
        rates[v["dataHoraCotacao"][:10]] = rate   # several bulletins a day: the last one wins
    if not rates:
        raise FxError("No exchange rate was published for these dates; nothing was saved.")
    return rates


def daily(rates, start, end):
    """A rate for every calendar day from start to end, carrying the last business day forward."""
    out, last = {}, None
    d, stop = date.fromisoformat(start) - timedelta(days=7), date.fromisoformat(end)
    while d <= stop:
        last = rates.get(d.isoformat(), last)
        if d >= date.fromisoformat(start):
            if last is None:
                raise FxError(f"No exchange rate on or before {d}; nothing was saved.")
            out[d.isoformat()] = last
        d += timedelta(days=1)
    return out


def convert(amount, from_cur, to_cur, brl_per_usd):
    """Amount in to_cur, to the cent."""
    amount = Decimal(amount)
    if from_cur == to_cur:
        return amount
    if (from_cur, to_cur) == ("BRL", "USD"):
        out = amount / brl_per_usd
    elif (from_cur, to_cur) == ("USD", "BRL"):
        out = amount * brl_per_usd
    else:
        raise FxError(f"Only US dollars and Brazilian reais are supported, not {from_cur}.")
    return out.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)

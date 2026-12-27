"""The selling price and the text for the customer. Plain code and templates: never the model.

Supplier net prices and the margin are confidential (spec A2). So the customer text is built only
from the selling price, the hotel name and the validated trip details. Nothing is sent from here:
a person reads the text and sends it.
"""

import math
from datetime import date

from tqa.config import MARKUP_PERCENT

OWNER_LIMIT_EUR = 3000  # spec C4: bigger offers need the owner's approval
AGENCY = "Tramonto Viaggi"


def selling_price(net_total, markup_percent: int = MARKUP_PERCENT) -> int:
    """Net plus the margin, rounded UP to whole euros."""
    return math.ceil(net_total * (100 + markup_percent) / 100)


def internal_notes(selling: int, budget_eur: int | None) -> list[str]:
    """Warnings for the approving agent. Never part of the customer text."""
    notes = []
    if selling > OWNER_LIMIT_EUR:
        notes.append(f"over {OWNER_LIMIT_EUR} EUR: needs the owner's approval")
    if budget_eur is not None and selling > budget_eur:
        notes.append(f"over the customer's budget of {budget_eur} EUR")
    return notes


_MONTH_NAMES = {
    "en": "January February March April May June July August September October November December",
    "it": "gennaio febbraio marzo aprile maggio giugno luglio agosto settembre ottobre "
    "novembre dicembre",
}

_TEXT = {
    "en": {
        "hello": "Hello,\n\nthank you for your request.",
        "intro": "Our proposal for {party}, from {start} to {end}:",
        "adults": ("adult", "adults"),
        "children": ("child", "children"),
        "and": "and",
        "total": "{price} in total",
        "confirm": "availability to be confirmed",
        "terms": "Prices are subject to availability until you book.",
        "ask": "To prepare your quote we still need a few details:",
        "bye": f"Kind regards,\n{AGENCY}",
    },
    "it": {
        "hello": "Buongiorno,\n\ngrazie per la vostra richiesta.",
        "intro": "La nostra proposta per {party}, {start} {end}:",
        "adults": ("adulto", "adulti"),
        "children": ("bambino", "bambini"),
        "and": "e",
        "total": "{price} in totale",
        "confirm": "disponibilità da confermare",
        "terms": "I prezzi sono soggetti a disponibilità fino alla prenotazione.",
        "ask": "Per preparare il preventivo ci servono ancora alcuni dettagli:",
        "bye": f"Cordiali saluti,\n{AGENCY}",
    },
}


def _day(day: date, language: str) -> str:
    return f"{day.day} {_MONTH_NAMES[language].split()[day.month - 1]} {day.year}"


def _period(start: date, end: date, language: str) -> tuple[str, str]:
    """The two dates for the intro. Italian elides before 1, 8 and 11: "dall'8", "all'11"."""
    first, last = _day(start, language), _day(end, language)
    if language != "it":
        return first, last
    elided = (1, 8, 11)
    from_ = "dall'" if start.day in elided else "dal "
    to = "all'" if end.day in elided else "al "
    return from_ + first, to + last


def _money(amount: int, language: str) -> str:
    text = f"{amount:,}"
    return f"{text.replace(',', '.')} €" if language == "it" else f"€{text}"


def quote_reply(request: dict, lines: list[dict]) -> str:
    """The proposal to the customer, in their language. "" when there is nothing to offer."""
    if not lines:
        return ""
    language = request["language"]
    t = _TEXT[language]
    counts = [
        (request["adults"], t["adults"]),
        (len(request.get("children_ages") or []), t["children"]),
    ]
    party = f" {t['and']} ".join(f"{n} {words[n != 1]}" for n, words in counts if n)
    start, end = _period(
        *(date.fromisoformat(str(request[key])) for key in ("check_in", "check_out")), language
    )
    options = []
    for line in lines:
        place = f" ({line['destination']})" if line.get("destination") else ""
        price = t["total"].format(price=_money(line["selling_total_eur"], language))
        confirm = "" if line.get("availability") == "available" else f" ({t['confirm']})"
        options.append(f"- {line['name']}{place}: {price}{confirm}")
    intro = t["intro"].format(party=party, start=start, end=end)
    return "\n\n".join([t["hello"], intro + "\n" + "\n".join(options), t["terms"], t["bye"]])


def questions_reply(language: str, questions: list[str]) -> str:
    """One message asking for everything that is missing."""
    t = _TEXT[language]
    asked = "\n".join(f"- {q}" for q in questions)
    return "\n\n".join([t["hello"], f"{t['ask']}\n{asked}", t["bye"]])

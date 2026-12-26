"""Customer words -> destinations in OUR price list. Plain Python, no model.

The email says "Rodi" or "Grecia"; the price list says "Rhodes" (GR). Without this step the
search had no filter and offered Santorini and Mallorca for a Rhodes request.
"""

import re

# Italian/English names the price list does not use. Extend when the golden set shows a miss.
ALIASES = {
    "rodi": "Rhodes",
    "creta": "Crete",
    "maiorca": "Mallorca",
    "marrakesh": "Marrakech",
    "fiordi norvegesi": "Norwegian fjords",
    "fiordi": "Norwegian fjords",
    "fjords": "Norwegian fjords",
    "costa del sol": "Costa del Sol",
    "dalmazia": "Dalmatia",
    "sardegna": "Sardinia",
    "sicilia": "Sicily",
    "roma": "Rome",
    "firenze": "Florence",
    "venezia": "Venice",
    "milano": "Milan",
    "napoli": "Naples",
    "dolomiti": "Dolomites",
    "amalfi": "Amalfi Coast",
    "costiera amalfitana": "Amalfi Coast",
    "spalato": "Split",
    "barcellona": "Barcelona",
}
COUNTRIES = {
    "grecia": "GR", "greece": "GR", "croazia": "HR", "croatia": "HR", "spagna": "ES",
    "spain": "ES", "marocco": "MA", "morocco": "MA", "islanda": "IS", "iceland": "IS",
    "norvegia": "NO", "norway": "NO", "italia": "IT", "italy": "IT", "tunisia": "TN",
}  # fmt: skip


REGIONS = dict.fromkeys(("toscana", "tuscany"), ("Chianti", "Val d'Orcia", "Lucca", "Florence"))


def _mentions(text: str, word: str) -> bool:
    return re.search(rf"\b{re.escape(word)}\b", text) is not None


def resolve(text: str, offers: list[dict]) -> list[str]:
    """Every destination in the price list that this text names, in price-list order.

    A place ("Rodi") gives that place. A country ("Grecia") gives all places in that country.
    Unknown text (Giappone) gives []: the caller must treat [] as "we do not sell this".
    """
    text = text.lower()
    wanted: set[str] = set()
    for alias, name in ALIASES.items():
        if _mentions(text, alias):
            wanted.add(name)
    for name in {o["destination"] for o in offers}:
        if _mentions(text, name.lower()):
            wanted.add(name)
    for region, places in REGIONS.items():
        if _mentions(text, region):
            wanted |= set(places)
    for word, code in COUNTRIES.items():
        if _mentions(text, word):
            wanted |= {o["destination"] for o in offers if o["country"] == code}
    seen: list[str] = []
    for o in offers:
        if o["destination"] in wanted and o["destination"] not in seen:
            seen.append(o["destination"])
    return seen

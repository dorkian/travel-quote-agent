"""What a child costs, per supplier. Plain code and a CSV file: never the model.

A rule is used only if it is confirmed in data/child_rules.csv. Without one the child is charged
the adult price and the draft line says so: an agent can lower a price, but a price that was too
low may already have been promised to a customer.
"""

import csv
from functools import cache
from pathlib import Path

RULES = Path(__file__).parents[2] / "data" / "child_rules.csv"


@cache
def read_rules(path: Path = RULES) -> dict[tuple[str, str], tuple[int, int]]:
    """(supplier, kind) -> (under_age, percent of the adult price a child below that age pays)."""
    with path.open(newline="", encoding="utf-8") as f:
        return {
            (r["supplier"], r["kind"]): (int(r["under_age"]), int(r["child_pays_percent"]))
            for r in csv.DictReader(f)
        }


def child_shares(offer: dict, children_ages: list[int]) -> tuple[list[int], str | None]:
    """Percent of the adult price for each child, and a note for the agent (None without kids)."""
    if not children_ages:
        return [], None
    rule = read_rules().get((offer.get("supplier"), offer.get("kind")))
    if rule is None:
        ages = ", ".join(map(str, children_ages))
        return [100] * len(children_ages), (
            f"child rate not confirmed: ages {ages} charged as adults"
        )
    under_age, percent = rule
    shares = [percent if age < under_age else 100 for age in children_ages]
    note = "; ".join(
        f"age {age}: {'free' if share == 0 else f'{share}% of adult price'}"
        for age, share in zip(children_ages, shares, strict=True)
    )
    return shares, note

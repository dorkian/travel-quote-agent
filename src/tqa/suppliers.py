"""MOCK supplier availability API. Fictional: it exists so we can practise failure handling.

Real suppliers differ: only `portal` offers have an API; `phone` and `email` need a person.
"""

from datetime import date


class SupplierTimeout(TimeoutError):
    """The supplier did not answer in time."""


def mock_check_availability(offer_id: str, check_in: date, check_out: date) -> bool:
    """True = rooms free. False = sold out. Raises SupplierTimeout when the supplier is slow.

    Fake rules, fixed so tests and demos repeat: offers whose id ends in 4 always time out;
    offers whose id ends in 3 are sold out in August.
    """
    if offer_id.endswith("4"):
        raise SupplierTimeout(f"{offer_id}: no answer in 5 s")
    return not (offer_id.endswith("3") and check_in.month == 8)

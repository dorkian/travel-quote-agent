"""Children are priced by supplier rule, or at the adult price with a warning."""

from tqa.children import child_shares
from tqa.graph import net_total

HOTEL = {
    "supplier": "Sol y Mar Hoteles",
    "kind": "hotel_stay",
    "price_unit": "per_person_per_night",
    "net_price_eur_pp": 100,
    "min_nights": 3,
}
OTHER = {**HOTEL, "supplier": "Penisola Viaggi"}
PACKAGE = {**HOTEL, "kind": "package", "price_unit": "per_person_package"}


def test_a_child_under_12_is_free_at_sol_y_mar():
    assert net_total(HOTEL, adults=2, nights=7, children_ages=[0, 11]) == 1400


def test_a_12_year_old_pays_the_adult_price():
    assert net_total(HOTEL, adults=2, nights=7, children_ages=[12]) == 2100


def test_without_a_rule_every_child_pays_the_adult_price_and_it_says_so():
    assert net_total(OTHER, adults=2, nights=7, children_ages=[8, 10]) == 2800
    assert "not confirmed" in child_shares(OTHER, [8, 10])[1]


def test_the_hotel_rule_is_not_applied_to_a_flight_package():
    assert net_total(PACKAGE, adults=2, nights=7, children_ages=[5]) == 300
    assert "not confirmed" in child_shares(PACKAGE, [5])[1]


def test_no_children_means_no_note():
    assert child_shares(HOTEL, []) == ([], None)

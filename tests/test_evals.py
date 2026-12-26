"""The eval checks themselves must be right, or the score means nothing."""

from datetime import date

from tqa.evals import budget_errors, price_errors, season_errors, valid_in

OFFERS = {
    "A-1": {"offer_id": "A-1", "min_nights": 3, "net_price_eur_pp": 80,
            "price_unit": "per_person_per_night", "valid_months": "May-Jun;Sep"},
    "A-2": {"offer_id": "A-2", "min_nights": 7, "net_price_eur_pp": 700,
            "price_unit": "per_person_package", "valid_months": "Nov-Mar"},
}  # fmt: skip


def line(offer_id, total):
    return {"offer_id": offer_id, "net_total_eur": total}


# ---- every price comes from the list -------------------------------------------------------
def test_a_correct_price_has_no_errors():
    assert price_errors([line("A-1", 800)], OFFERS, adults=2, nights=5) == []


def test_an_offer_that_is_not_in_the_list_is_reported():
    errors = price_errors([line("Z-9", 800)], OFFERS, adults=2, nights=5)
    assert len(errors) == 1 and "Z-9" in errors[0]


def test_a_price_that_differs_from_the_list_is_reported():
    errors = price_errors([line("A-1", 799)], OFFERS, adults=2, nights=5)
    assert len(errors) == 1 and "A-1" in errors[0]


def test_a_priced_line_for_a_too_short_stay_is_reported():
    errors = price_errors([line("A-1", 320)], OFFERS, adults=2, nights=2)
    assert len(errors) == 1


def test_all_bad_lines_are_reported_not_just_the_first():
    errors = price_errors([line("Z-9", 1), line("A-1", 1)], OFFERS, adults=2, nights=5)
    assert len(errors) == 2


# ---- the other checks --------------------------------------------------------------------------
def test_month_ranges_including_one_that_wraps_the_year():
    assert valid_in("May-Jun;Sep", 6) and valid_in("May-Jun;Sep", 9)
    assert not valid_in("May-Jun;Sep", 7)
    assert valid_in("Nov-Mar", 1) and not valid_in("Nov-Mar", 4)


def test_an_offer_out_of_season_is_reported():
    assert season_errors([line("A-1", 800)], OFFERS, date(2027, 7, 1))
    assert season_errors([line("A-1", 800)], OFFERS, date(2027, 6, 1)) == []


def test_a_net_price_above_the_budget_is_reported():
    assert budget_errors([line("A-1", 800)], 700)
    assert budget_errors([line("A-1", 800)], 800) == []
    assert budget_errors([line("A-1", 800)], None) == []

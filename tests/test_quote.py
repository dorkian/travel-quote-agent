"""The customer gets the selling price and never the net price, the supplier or our notes."""

import pytest

from tqa.graph import apply_decision
from tqa.quote import internal_notes, questions_reply, quote_reply, selling_price

REQUEST = {
    "language": "en",
    "adults": 2,
    "children_ages": [8, 10],
    "check_in": "2027-06-08",
    "check_out": "2027-06-15",
}
LINE = {
    "offer_id": "S7-003",
    "name": "Hotel Baia Aretusa 4*",
    "destination": "Sicily",
    "net_total_eur": 2296,
    "selling_total_eur": 2641,
    "availability": "unknown",
    "child_note": "child rate not confirmed: ages 8, 10 charged as adults",
}


def test_the_margin_is_added_and_rounded_up():
    assert selling_price(2296, markup_percent=15) == 2641  # 2640.40


def test_the_reply_shows_the_selling_price_and_the_trip():
    text = quote_reply(REQUEST, [LINE])
    assert "€2,641 in total (availability to be confirmed)" in text
    assert "2 adults and 2 children, from 8 June 2027 to 15 June 2027" in text


def test_nothing_internal_reaches_the_customer():
    text = quote_reply(REQUEST, [LINE])
    for secret in ("2296", "2,296", "S7-003", "rate not confirmed", "margin", "net"):
        assert secret not in text


def test_an_italian_customer_gets_italian():
    text = quote_reply({**REQUEST, "language": "it", "children_ages": []}, [LINE])
    assert (
        "per 2 adulti, dall'8 giugno 2027 al 15 giugno 2027" in text and "2.641 € in totale" in text
    )


def test_questions_go_out_in_one_message():
    text = questions_reply("en", ["Where?", "When?"])
    assert "- Where?\n- When?" in text


def test_the_agent_is_warned_about_big_and_over_budget_quotes():
    assert len(internal_notes(3500, budget_eur=3000)) == 2
    assert internal_notes(900, budget_eur=None) == []


def test_a_price_below_cost_cannot_be_approved():
    cheap = {**LINE, "selling_total_eur": 2000}
    with pytest.raises(ValueError, match="below the net"):
        apply_decision([LINE], {"action": "edit", "lines": [cheap]})

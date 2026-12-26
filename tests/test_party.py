"""Who is travelling: read from the email, checked in plain code."""

import pytest

from tqa.extract import fill_destination
from tqa.request import Kind, TravelRequest, check_party


def req(**changes) -> TravelRequest:
    return TravelRequest(**{"kind": Kind.QUOTE_REQUEST, "language": "en", "adults": 2, **changes})


@pytest.mark.parametrize(
    "body, ages",
    [
        ("2 adults and 2 kids (6 and 9 years old)", [6, 9]),
        ("siamo 2 adulti e 2 bambini, 6 e 9 anni", [6, 9]),
        ("kids aged 3 and 11", [3, 11]),
        ("our 4-year-old son", [4]),
        ("1 infant (8 months), and 1 teenager (14 years old)", [0, 14]),
        ("un neonato di 6 mesi", [0]),
    ],
)
def test_written_ages_are_used(body, ages):
    assert check_party(req(), body).children_ages == ages


def test_invented_ages_are_dropped_so_the_customer_is_asked():
    assert check_party(req(children_ages=[0, 0]), "2 adults and 2 kids").children_ages is None


def test_an_18_year_old_child_is_a_third_adult():
    checked = check_party(req(), "Siamo 2 adulti e 1 ragazzo di 18 anni")
    assert checked.adults == 3 and checked.children_ages == []


def test_an_adult_is_not_counted_twice():
    assert check_party(req(adults=3), "2 adults and our son, 18 years old").adults == 3


@pytest.mark.parametrize("body", ["we leave in 2 months", "our dog is 3 years old"])
def test_other_numbers_are_not_children(body):
    assert check_party(req(), body).children_ages is None


def test_a_lost_destination_is_found_in_the_text():
    found = fill_destination(req(), "Subject: x\n\nal mare in Italia")
    assert "Chianti" in found.destination


def test_the_sender_line_is_not_a_destination():
    assert fill_destination(req(), "From: Anna Lucca\nSubject: x\n\nhello").destination is None

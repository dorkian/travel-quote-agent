"""Never ask a customer something they already told us."""

import pytest

from tqa.request import Kind, TravelRequest, fill_no_children, questions_for


def req(language="en") -> TravelRequest:
    return TravelRequest(
        kind=Kind.QUOTE_REQUEST, language=language, destination="Rome", adults=2,
        check_in="2027-06-08", check_out="2027-06-15",
    )  # fmt: skip


@pytest.mark.parametrize(
    "language, body, question",
    [
        ("en", "2 adults and 2 kids", "How old are the 2 children?"),
        ("en", "my wife, me and a toddler", "How old is the child?"),
        ("it", "Siamo 2 adulti e 2 bambini", "Che età hanno i 2 bambini?"),
        ("it", "con nostro figlio e una bimba", "Quanti anni ha il bambino?"),
    ],
)
def test_counted_children_are_only_asked_their_ages(language, body, question):
    assert questions_for(req(language), body) == [question]


def test_without_a_number_we_still_ask_whether_there_are_children():
    assert questions_for(req(), "My family and I") == [
        "Are there any children? If so, how old are they?"
    ]


@pytest.mark.parametrize("body", ["Siamo un gruppo di 6 adulti", "We are a group of 8 adults"])
def test_a_group_of_adults_has_no_children(body):
    assert fill_no_children(req(), body).children_ages == []


def test_a_group_of_adults_that_brings_a_child_is_still_asked():
    assert fill_no_children(req(), "group of 6 adults and 1 baby").children_ages is None

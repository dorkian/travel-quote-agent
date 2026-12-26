"""A model picks a day when the customer named only a week. Plain code catches it."""

from datetime import date

import pytest

from tqa.request import Kind, TravelRequest, drop_invented_dates, fill_no_children

REQ = TravelRequest(
    kind=Kind.QUOTE_REQUEST, language="en", check_in=date(2027, 1, 2), check_out=date(2027, 1, 9)
)
HEADER = "Date: 2026-12-02 22:09\nSubject: x\n\n"


@pytest.mark.parametrize("body", ["second week of January 2027", "in January", "next winter"])
def test_dates_the_customer_never_wrote_are_dropped(body):
    checked = drop_invented_dates(REQ, HEADER + body)
    assert checked.check_in is None and checked.check_out is None


@pytest.mark.parametrize("body", ["2-9 January", "from the 2nd of January", "02/01/2027"])
def test_dates_the_customer_wrote_are_kept(body):
    assert drop_invented_dates(REQ, HEADER + body) == REQ


@pytest.mark.parametrize(
    "body", ["We have no kids", "No children.", "niente bambini", "senza figli"]
)
def test_a_plain_no_children_fills_the_gap(body):
    assert fill_no_children(REQ, body).children_ages == []


@pytest.mark.parametrize("body", ["2 kids", "no children under 5 please", "we do not know yet"])
def test_other_sentences_leave_the_question_open(body):
    assert fill_no_children(REQ, body).children_ages is None


def test_ages_the_model_read_are_never_removed():
    with_kids = REQ.model_copy(update={"children_ages": [6]})
    assert fill_no_children(with_kids, "no kids menu needed").children_ages == [6]

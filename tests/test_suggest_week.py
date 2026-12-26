"""A week with no days becomes a question the customer can answer with "yes"."""

from datetime import date

import pytest

from tqa.request import Kind, TravelRequest, questions_for, suggest_week

HEADER = "Date: 2026-12-26 10:00\nSubject: x\n\n"


@pytest.mark.parametrize(
    "text, start, end",
    [
        ("second week of January 2027", date(2027, 1, 11), date(2027, 1, 17)),
        ("the First week in June 2027", date(2027, 6, 7), date(2027, 6, 13)),
        ("last week of August 2027", date(2027, 8, 23), date(2027, 8, 29)),
        ("la prima settimana di luglio 2027", date(2027, 7, 5), date(2027, 7, 11)),
        ("third week of March", date(2027, 3, 15), date(2027, 3, 21)),  # year from the Date line
    ],
)
def test_the_week_is_worked_out(text, start, end):
    assert suggest_week(HEADER + text) == (start, end)


@pytest.mark.parametrize("text", ["sometime in January", "next week", "8-15 June"])
def test_nothing_is_suggested_without_a_named_week(text):
    assert suggest_week(HEADER + text) is None


@pytest.mark.parametrize(
    "language, expected",
    [("en", "Do you mean 11-17 January 2027?"), ("it", "11-17 gennaio 2027?")],
)
def test_the_customer_is_asked_in_their_language(language, expected):
    req = TravelRequest(kind=Kind.QUOTE_REQUEST, language=language, destination="Rome",
                        adults=2, children_ages=[])  # fmt: skip
    questions = questions_for(req, HEADER + "second week of January 2027")
    assert len(questions) == 1 and expected in questions[0]

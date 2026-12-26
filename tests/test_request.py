"""The code that checks what the model returned. No LLM, no database."""

from datetime import date

from tqa.request import Kind, TravelRequest, problems, questions_for


def make(**changes) -> TravelRequest:
    """A complete, valid request; each test changes one thing."""
    base = {
        "kind": Kind.QUOTE_REQUEST,
        "language": "en",
        "destination": "Rhodes",
        "check_in": date(2027, 6, 10),
        "check_out": date(2027, 6, 17),
        "adults": 2,
        "children_ages": [],
        "budget_eur": 3000,
    }
    return TravelRequest(**{**base, **changes})


# ---- problems(): the answer is wrong, the model should fix it -------------------------------


def test_a_complete_request_has_no_problems():
    assert problems(make()) == []


def test_leaving_before_arriving_is_a_problem():  # email 16: "dal 20 al 15 luglio"
    found = problems(make(check_in=date(2027, 7, 20), check_out=date(2027, 7, 15)))
    assert len(found) == 1


def test_leaving_the_same_day_is_a_problem():
    assert problems(make(check_out=date(2027, 6, 10)))


def test_zero_adults_is_a_problem():
    assert problems(make(adults=0))


def test_a_child_older_than_17_is_a_problem():
    assert problems(make(children_ages=[5, 18]))


def test_a_negative_age_is_a_problem():
    assert problems(make(children_ages=[-1]))


def test_a_budget_of_zero_or_less_is_a_problem():
    assert problems(make(budget_eur=0))


def test_every_problem_is_reported_not_just_the_first():
    found = problems(make(adults=0, budget_eur=-5))
    assert len(found) == 2


def test_missing_values_are_not_problems():  # unknown is not wrong: we ask, we do not repair
    vague = make(destination=None, check_in=None, check_out=None, adults=None, budget_eur=None)
    assert problems(vague) == []


def test_only_one_date_given_is_not_a_problem():
    assert problems(make(check_out=None)) == []


# ---- questions_for(): the answer is incomplete, the customer should fill it in --------------


def test_a_complete_request_needs_no_questions():
    assert questions_for(make()) == []


def test_every_missing_detail_is_asked_in_one_go():  # spec section 4: ONE message, all details
    vague = make(destination=None, check_in=None, check_out=None, adults=None, children_ages=None)
    assert len(questions_for(vague)) == 4  # where, when (once, not twice), who, children


def test_no_children_is_an_answer_unknown_children_is_a_question():
    assert questions_for(make(children_ages=[])) == []
    assert len(questions_for(make(children_ages=None))) == 1


def test_questions_use_the_customers_language():
    it = questions_for(make(language="it", destination=None))
    en = questions_for(make(language="en", destination=None))
    assert it != en
    assert "?" in it[0] and "?" in en[0]


def test_budget_is_never_asked():  # optional: a missing budget must not block a draft
    assert questions_for(make(budget_eur=None)) == []

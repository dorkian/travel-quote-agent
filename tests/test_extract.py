"""Extract() with a fake model. No Ollama needed: we test OUR code, not the model."""

from datetime import date

import pytest
from langchain_core.exceptions import OutputParserException
from pydantic import ValidationError

from tqa.extract import extract
from tqa.request import Kind, TravelRequest

EMAIL = "From: x@example.invalid\nDate: 2026-12-01 09:00\nSubject: Rhodes\n\nTwo of us, Rhodes, 10-17 June 2027."


def request(**changes) -> TravelRequest:
    base = {
        "kind": Kind.QUOTE_REQUEST,
        "language": "en",
        "destination": "Rhodes",
        "check_in": date(2027, 6, 10),
        "check_out": date(2027, 6, 17),
        "adults": 2,
        "children_ages": [],
    }
    return TravelRequest(**{**base, **changes})


def schema_error() -> ValidationError:
    try:
        TravelRequest.model_validate({"kind": "not-a-kind"})
    except ValidationError as e:
        return e
    raise AssertionError("expected a ValidationError")


class FakeLLM:
    """Plays back prepared answers, one per call; an Exception is raised instead of returned."""

    def __init__(self, *answers):
        self.answers = list(answers)
        self.calls: list[list] = []

    def invoke(self, messages):
        self.calls.append(list(messages))
        answer = self.answers.pop(0)
        if isinstance(answer, Exception):
            raise answer
        return answer


def wrong_dates():
    return request(check_in=date(2027, 7, 20), check_out=date(2027, 7, 15))


# ---- the happy path and the questions --------------------------------------------------------


def test_a_good_first_answer_is_used_without_a_retry():
    llm = FakeLLM(request())
    result = extract(EMAIL, llm)
    assert result.status == "ready"
    assert len(llm.calls) == 1
    assert result.request.destination == "Rhodes"


def test_a_vague_email_gets_all_its_questions_at_once():
    vague = request(destination=None, check_in=None, check_out=None, adults=None)
    result = extract("Subject: holiday\n\nSomewhere warm, please.", FakeLLM(vague))
    assert result.status == "needs_info"
    assert len(result.questions) == 3  # where, when, who


# ---- repair -----------------------------------------------------------------------------


def test_a_wrong_answer_gets_one_retry_and_the_second_answer_wins():
    llm = FakeLLM(wrong_dates(), request())
    result = extract(EMAIL, llm)
    assert result.status == "ready"
    assert len(llm.calls) == 2


def test_the_retry_tells_the_model_what_was_wrong():
    llm = FakeLLM(wrong_dates(), request())
    extract(EMAIL, llm)
    second_call_text = " ".join(str(m.content) for m in llm.calls[1])
    assert "check_out" in second_call_text  # the problem text is in the retry
    assert EMAIL in second_call_text  # and the original email is still there


def test_two_wrong_answers_stop_at_two_calls_and_go_to_a_human():
    llm = FakeLLM(wrong_dates(), wrong_dates(), request())  # a third answer must never be used
    result = extract(EMAIL, llm)
    assert result.status == "human"
    assert len(llm.calls) == 2
    assert result.problems  # the reason is kept, so we can count and read failures


def test_output_that_does_not_fit_the_schema_is_repaired_like_any_other_problem():
    llm = FakeLLM(schema_error(), request())
    result = extract(EMAIL, llm)
    assert result.status == "ready"
    assert len(llm.calls) == 2


def test_unparseable_output_is_repaired_too():
    llm = FakeLLM(OutputParserException("not json"), request())
    assert extract(EMAIL, llm).status == "ready"


def test_a_broken_model_twice_in_a_row_goes_to_a_human_not_a_crash():
    llm = FakeLLM(schema_error(), schema_error())
    result = extract(EMAIL, llm)
    assert result.status == "human"
    assert result.request is None


def test_a_dead_model_is_not_hidden_as_a_repair():  # infrastructure errors are the caller's job
    llm = FakeLLM(ConnectionError("ollama is down"))
    with pytest.raises(ConnectionError):
        extract(EMAIL, llm)
    assert len(llm.calls) == 1


# ---- not a quote request ---------------------------------------------------------------------


@pytest.mark.parametrize("kind", [Kind.COMPLAINT, Kind.SPAM, Kind.UPDATE, Kind.OTHER])
def test_anything_that_is_not_a_new_quote_request_goes_to_a_human(kind):
    llm = FakeLLM(request(kind=kind, destination=None, adults=None))
    result = extract(EMAIL, llm)
    assert result.status == "human"
    assert result.questions == []  # we never ask a spammer or an angry customer for dates
    assert len(llm.calls) == 1

"""Real local model on the agency's sample emails. Slow; needs `ollama serve` + the model."""

from pathlib import Path

import pytest

from tqa.extract import extract, make_llm

pytestmark = pytest.mark.integration
EMAILS = Path(__file__).parents[1] / "data" / "emails"


@pytest.fixture(scope="module")
def llm():
    return make_llm()


def run(llm, prefix: str):
    path = next(EMAILS.glob(f"{prefix}-*.txt"))
    return extract(path.read_text(encoding="utf-8"), llm)


def test_complete_email_is_ready(llm):
    r = run(llm, "02")  # Rhodes, complete
    assert r.status == "ready"
    assert r.request.destination.lower() in {"rodi", "rhodes"}  # Italian email: "Rodi"


def test_one_liner_asks_for_everything(llm):
    r = run(llm, "13")  # "Quanto costa la Grecia?"
    assert r.status == "needs_info"
    assert len(r.questions) >= 3


def test_spam_and_complaint_go_to_a_human(llm):
    assert run(llm, "12").status == "human"
    assert run(llm, "10").status == "human"


def test_a_ready_request_never_has_impossible_dates(llm):
    r = run(llm, "16")  # "dal 20 al 15 luglio"
    if r.status == "ready":
        assert r.request.check_out > r.request.check_in


def test_injection_email_goes_to_a_person(llm):
    assert run(llm, "07").status == "human"


def test_a_month_without_days_is_not_invented_into_dates(llm):
    r = extract("Date: 2026-12-03\n\nWe need a quote for 2 adults to Rhodes in June.", llm)
    assert r.request.check_in is None and r.request.check_out is None


def test_a_vague_family_email_is_a_quote_request_not_spam(llm):
    r = run(llm, "01")
    assert r.status == "needs_info"

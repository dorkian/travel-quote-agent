"""What we extract from an email, and the plain-Python checks on it. No LLM in this file.

Two different things can be wrong with an extraction, and they are handled differently:
  * a PROBLEM  = the model said something impossible (leaves before it arrives). The model
                 is asked to fix it once.
  * a QUESTION = the email simply does not say (no dates). The model cannot fix that, only the
                 customer can, so we ask the customer. We never guess.
"""

from datetime import date
from enum import StrEnum
from typing import Literal

from pydantic import BaseModel, Field


class Kind(StrEnum):
    QUOTE_REQUEST = "quote_request"
    UPDATE = "update"
    COMPLAINT = "complaint"
    SPAM = "spam"
    OTHER = "other"


class TravelRequest(BaseModel):
    """The form the model fills in. The descriptions are part of the prompt: the model sees them."""

    kind: Kind = Field(
        description="quote_request = a NEW request for a trip price. update = a reply that adds "
        "or changes details of an earlier request. complaint = unhappy about a past quote or "
        "trip. spam = advertising or unrelated. other = anything else."
    )
    language: Literal["it", "en"] = Field(description="Language the customer wrote in.")
    destination: str | None = Field(
        default=None, description="Place or country. null if the email does not name one."
    )
    check_in: date | None = Field(
        default=None, description="First day of the trip, YYYY-MM-DD. null if not stated."
    )
    check_out: date | None = Field(
        default=None, description="Last day of the trip, YYYY-MM-DD. null if not stated."
    )
    adults: int | None = Field(default=None, description="Number of adults. null if not stated.")
    children_ages: list[int] | None = Field(
        default=None,
        description="Ages of the children. [] if the email says there are no children. "
        "null if the email does not say either way.",
    )
    budget_eur: int | None = Field(
        default=None, description="Total budget in euro. null if not stated."
    )


def problems(req: TravelRequest) -> list[str]:
    """Everything impossible about a request, one short sentence each. [] means it is sound.

    None is not a problem: an unknown value becomes a question to the customer, not an error.
    """
    issues = []
    if req.check_out is not None and req.check_in is not None and req.check_out <= req.check_in:
        issues.append("The check_out date is not after the check_in date.")

    if req.adults is not None and req.adults < 1:
        issues.append("The number of adults is below 1.")
    if req.children_ages is not None:
        for age in req.children_ages:
            if age < 0 or age > 17:
                issues.append("A child's age is outside the valid range (0-17).")
    if req.budget_eur is not None and req.budget_eur <= 0:
        issues.append("The budget in euros is 0 or negative.")
    return issues


# Fields a draft cannot be written without. Budget is optional: it never blocks a draft.
_ASK = {
    "it": {
        "destination": "Dove vorreste andare?",
        "dates": "In quali date (giorno di arrivo e di partenza)?",
        "adults": "Quanti adulti viaggiano?",
        "children": "Ci sono bambini? Se sì, che età hanno?",
    },
    "en": {
        "destination": "Where would you like to go?",
        "dates": "On which dates (arrival and departure day)?",
        "adults": "How many adults are travelling?",
        "children": "Are there any children? If so, how old are they?",
    },
}


def questions_for(req: TravelRequest) -> list[str]:
    """One question per missing detail, in the customer's language, all in one go."""
    ask = _ASK[req.language]
    questions = []
    if req.destination is None:
        questions.append(ask["destination"])
    if req.check_in is None or req.check_out is None:
        questions.append(ask["dates"])  # one question, even if both are missing
    if req.adults is None:
        questions.append(ask["adults"])
    if req.children_ages is None:  # [] is an answer ("no children"); None is a gap
        questions.append(ask["children"])
    return questions

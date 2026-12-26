"""What we extract from an email, and the plain-Python checks on it. No LLM in this file.

Two different things can be wrong with an extraction, and they are handled differently:
  * a PROBLEM  = the model said something impossible (leaves before it arrives). The model
                 is asked to fix it once.
  * a QUESTION = the email simply does not say (no dates). The model cannot fix that, only the
                 customer can, so we ask the customer. We never guess.
"""

import re
from datetime import date, timedelta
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
        description="Ages of the children. [] if the email says there are none, for example 'no kids', "
        "'no children', 'just the two of us', 'niente bambini', 'senza figli'. "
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


def drop_invented_dates(req: TravelRequest, email: str) -> TravelRequest:
    """ "Second week of January" has no day in it, yet a model will happily pick one.

    If the arrival day is not written as a number in the message body, we do not have dates.
    Erring this way costs one extra question; the other way quotes the wrong week.
    """
    if req.check_in is None:
        return req
    body = email.partition("\n\n")[2] or email  # the Date header is full of numbers
    if re.search(rf"(?<!\d)0?{req.check_in.day}(?!\d)", body):
        return req
    return req.model_copy(update={"check_in": None, "check_out": None})


_NO_CHILDREN = re.compile(
    r"\b(?:no\s+(?:kids|children)(?!\s+(?:under|over|below))|(?:niente|senza|no)\s+(?:bambini|figli)"
    r"|non\s+abbiamo\s+(?:bambini|figli))\b",
    re.IGNORECASE,
)


_NUMBER_WORDS = {"a": 1, "an": 1, "one": 1, "two": 2, "three": 3, "four": 4,
                 "un": 1, "una": 1, "uno": 1, "due": 2, "tre": 3, "quattro": 4}  # fmt: skip
_COUNTED_CHILDREN = re.compile(
    rf"\b(\d{{1,2}}|{'|'.join(_NUMBER_WORDS)})\s+(?:small\s+|young\s+)?"
    r"(?:kids?|children|child|toddlers?|bab(?:y|ies)|infants?|teen(?:ager)?s?|bambin\w|bimb\w|neonat\w|figli\w?)\b",
    re.IGNORECASE,
)
_ADULT_GROUP = re.compile(r"\b(?:group of|gruppo di)\s+\d+\s+(?:adults|adulti)\b", re.IGNORECASE)


def children_count(email: str) -> int:
    """How many children the email counts ("2 kids", "una bimba"). 0 = it gives no number."""
    return sum(_NUMBER_WORDS.get(n.lower()) or int(n) for n in _COUNTED_CHILDREN.findall(email))


def ages_question(language: str, count: int) -> str:
    if language == "it":
        return "Quanti anni ha il bambino?" if count == 1 else f"Che età hanno i {count} bambini?"
    return "How old is the child?" if count == 1 else f"How old are the {count} children?"


def fill_no_children(req: TravelRequest, email: str) -> TravelRequest:
    """The small model misses a plain "we have no kids". Only fills a gap, never removes ages."""
    adults_only = _ADULT_GROUP.search(email) and not re.search(_CHILD_WORD, email, re.IGNORECASE)
    if req.children_ages is None and (_NO_CHILDREN.search(email) or adults_only):
        return req.model_copy(update={"children_ages": []})
    return req


_AGE_LIST = r"(\d{1,2}(?:\s*(?:,|\band\b|\be\b|&)\s*\d{1,2})*)"
_YEARS = [
    rf"{_AGE_LIST}\s*-?\s*(?:years?\b|yrs?\b|anni\b|anno\b)",  # "6 e 9 anni", "4-year-old"
    rf"\bage[sd]\s+{_AGE_LIST}",  # "aged 6 and 9"
]
_BABY = r"(?:infant|baby|toddler|neonat\w|bimb\w|bambin\w)"
_MONTHS = [
    rf"\b{_BABY}\W+(?:\w+\W+){{0,3}}?(\d{{1,2}})\s*(?:months?|mesi)\b",
    r"\b(\d{1,2})[\s-]*month[\s-]*old\b",
]
_CHILD_WORD = r"\b(?:kids?|child(?:ren)?|infant|baby|toddler|teen\w*|son|daughter|bambin\w|neonat\w|bimb\w|ragazz\w|figli\w?)\b"
_GROWN_CHILD = (
    r"\b(?:kid|child|son|daughter|boy|girl|ragazz[oa]|figli[oa])\W+(?:\w+\W+){0,4}?"
    r"(?:1[89]|2\d)\s*(?:years|anni)"
)


def _minor_ages(text: str) -> list[int]:
    """Ages under 18 that are written in the email. A baby given in months counts in full years."""
    ages = [int(n) // 12 for p in _MONTHS for n in re.findall(p, text, re.IGNORECASE)]
    for pattern in _YEARS:
        for found in re.findall(pattern, text, re.IGNORECASE):
            ages += [int(n) for n in re.findall(r"\d+", found)]
    return sorted(a for a in ages if a < 18)


def check_party(req: TravelRequest, email: str) -> TravelRequest:
    """Ages come from the email, never from the model's imagination.

    * ages written in the email replace whatever the model said
    * an age that is nowhere in the email is dropped, so the customer is asked
    * a "kid" of 18 or more is an adult
    """
    body = email.partition("\n\n")[2] or email
    changes: dict = {}
    grown = len(re.findall(_GROWN_CHILD, body, re.IGNORECASE))
    stated_adults = re.search(r"\b(\d+)\s+(?:adults|adulti)\b", body, re.IGNORECASE)
    minors = _minor_ages(body) if re.search(_CHILD_WORD, body, re.IGNORECASE) else []
    if grown and stated_adults and req.adults == int(stated_adults[1]):
        changes["adults"] = req.adults + grown  # the model left them out of both lists
        changes["children_ages"] = minors
    elif minors:
        changes["children_ages"] = minors
    elif req.children_ages:
        changes["children_ages"] = None
    return req.model_copy(update=changes)


_MONTH_NAMES = {
    "en": ["january", "february", "march", "april", "may", "june", "july", "august",
           "september", "october", "november", "december"],
    "it": ["gennaio", "febbraio", "marzo", "aprile", "maggio", "giugno", "luglio", "agosto",
           "settembre", "ottobre", "novembre", "dicembre"],
}  # fmt: skip
_WHICH = {"first": 0, "second": 1, "third": 2, "fourth": 3, "last": -1,
          "prima": 0, "seconda": 1, "terza": 2, "quarta": 3, "ultima": -1}  # fmt: skip
_WEEK = re.compile(
    rf"\b({'|'.join(_WHICH)})\s+(?:week\s+(?:of|in)|settimana\s+(?:di|d'))\s*"
    rf"({'|'.join(_MONTH_NAMES['en'] + _MONTH_NAMES['it'])})\b(?:\s+(20\d\d))?",
    re.IGNORECASE,
)


def suggest_week(email: str) -> tuple[date, date] | None:
    """ "Second week of January" -> the second Monday-to-Sunday week that lies inside January.

    Only a SUGGESTION to put to the customer: nothing is priced from it. Without a year we take
    the next such month after the email was sent.
    """
    found = _WEEK.search(email)
    if not found:
        return None
    which, name, year = found[1].lower(), found[2].lower(), found[3]
    names = _MONTH_NAMES["en"] if name in _MONTH_NAMES["en"] else _MONTH_NAMES["it"]
    month = names.index(name) + 1
    if year is None:
        sent = re.search(r"^Date:\s*(\d{4})-(\d{2})", email, re.MULTILINE)
        if not sent:
            return None
        year = int(sent[1]) + (month < int(sent[2]))
    first = date(int(year), month, 1)
    monday = first + timedelta(days=-first.weekday() % 7)
    weeks = [monday + timedelta(weeks=i) for i in range(5)]
    full = [(start, start + timedelta(days=6)) for start in weeks
            if (start + timedelta(days=6)).month == month]  # fmt: skip
    return full[_WHICH[which]]


def date_suggestion(language: str, week: tuple[date, date]) -> str:
    start, end = week
    month = _MONTH_NAMES[language][start.month - 1]
    days = f"{start.day}-{end.day}"
    if language == "it":
        return f"Intendete il periodo {days} {month} {start.year}? Se no, quali giorni?"
    return f"Do you mean {days} {month.title()} {start.year}? If not, which days?"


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


def questions_for(req: TravelRequest, email: str = "") -> list[str]:
    """One question per missing detail, in the customer's language, all in one go."""
    ask = _ASK[req.language]
    questions = []
    if req.destination is None:
        questions.append(ask["destination"])
    if req.check_in is None or req.check_out is None:
        week = suggest_week(email)  # one question, even if both dates are missing
        questions.append(date_suggestion(req.language, week) if week else ask["dates"])
    if req.adults is None:
        questions.append(ask["adults"])
    if req.children_ages is None:  # [] is an answer ("no children"); None is a gap
        count = children_count(email)  # they told us how many: only the ages are missing
        questions.append(ages_question(req.language, count) if count else ask["children"])
    return questions

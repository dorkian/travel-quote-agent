"""The graph's shape, with a fake model, fake price list and fake supplier API."""

from datetime import date

import httpx
import pytest
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.types import Command

from tqa.graph import (
    apply_decision,
    availability_for,
    build_graph,
    net_total,
    route_after_extract,
)
from tqa.request import Kind, TravelRequest
from tqa.search import Hit

OFFERS = {
    "A-1": {"offer_id": "A-1", "name": "Hotel Sole", "min_nights": 3, "net_price_eur_pp": 80,
            "price_unit": "per_person_per_night", "availability_source": "portal", "valid_months": "Jan-Dec"},
    "A-2": {"offer_id": "A-2", "name": "Week package", "min_nights": 7, "net_price_eur_pp": 700,
            "price_unit": "per_person_package", "availability_source": "phone", "valid_months": "Jan-Dec"},
    "A-3": {"offer_id": "A-3", "name": "Sold out inn", "min_nights": 1, "net_price_eur_pp": 50,
            "price_unit": "per_person_per_night", "availability_source": "portal", "valid_months": "Jan-Dec"},
}  # fmt: skip
CI, CO = date(2027, 6, 10), date(2027, 6, 17)


# ---- where does each status go? --------------------------------------------------------
@pytest.mark.parametrize(
    "status, expected",
    [("ready", "retrieve"), ("needs_info", "ask_customer"), ("human", "hand_to_agent")],
)
def test_each_status_has_its_own_road(status, expected):
    assert route_after_extract({"status": status}) == expected


def test_an_unknown_status_goes_to_a_person_never_forward():
    assert route_after_extract({"status": "banana"}) == "hand_to_agent"
    assert route_after_extract({}) == "hand_to_agent"


# ---- price arithmetic ------------------------------------------------------------------
def test_hotel_price_is_per_person_per_night():
    assert net_total(OFFERS["A-1"], adults=2, nights=5) == 2 * 5 * 80


def test_package_price_is_per_person_whatever_the_nights():
    assert net_total(OFFERS["A-2"], adults=3, nights=9) == 3 * 700


def test_a_stay_shorter_than_the_minimum_gets_no_price():
    assert net_total(OFFERS["A-1"], adults=2, nights=2) is None


def test_an_unknown_price_unit_is_loud_not_silent():
    with pytest.raises(ValueError):
        net_total({**OFFERS["A-1"], "price_unit": "per_peson_package"}, adults=2, nights=5)


# ---- availability, errors are results --------------------------------------------------
def api_that(answer):
    calls = []

    def api(offer_id, check_in, check_out):
        calls.append(offer_id)
        if isinstance(answer, Exception):
            raise answer
        return answer

    api.calls = calls
    return api


def test_a_free_portal_offer_is_available():
    assert availability_for(OFFERS["A-1"], CI, CO, api_that(True)) == "available"


def test_a_full_portal_offer_is_sold_out():
    assert availability_for(OFFERS["A-1"], CI, CO, api_that(False)) == "sold_out"


def test_a_timeout_is_unknown_not_available_and_not_a_crash():
    assert availability_for(OFFERS["A-1"], CI, CO, api_that(TimeoutError())) == "unknown"


def test_an_offer_without_an_api_is_unknown_and_the_api_is_not_called():
    api = api_that(True)
    assert availability_for(OFFERS["A-2"], CI, CO, api) == "unknown"
    assert api.calls == []


def test_a_real_bug_is_not_swallowed():
    with pytest.raises(ValueError):
        availability_for(OFFERS["A-1"], CI, CO, api_that(ValueError("bug")))


# ---- the human's decision, default deny ------------------------------------------------
LINES = [{"offer_id": "A-1", "name": "Hotel Sole", "net_total_eur": 1120}]


def test_approve_keeps_the_lines_and_approves():
    assert apply_decision(LINES, {"action": "approve"}) == ("approved", LINES)


def test_reject_rejects():
    assert apply_decision(LINES, {"action": "reject"})[0] == "rejected"


def test_an_edit_replaces_the_lines_and_approves():
    edited = [{"offer_id": "A-1", "name": "Hotel Sole", "net_total_eur": 1000}]
    assert apply_decision(LINES, {"action": "edit", "lines": edited}) == ("approved", edited)


def test_an_edited_line_without_its_source_is_refused():
    with pytest.raises(ValueError):
        apply_decision(LINES, {"action": "edit", "lines": [{"name": "x", "net_total_eur": 1}]})


@pytest.mark.parametrize("garbage", [{"action": "yes please"}, {}, "approve", None, 42])
def test_a_garbled_answer_is_never_an_approval(garbage):
    with pytest.raises(ValueError):
        apply_decision(LINES, garbage)


# ---- the whole graph ---------------------------------------------------------------------------
def req(**changes) -> TravelRequest:
    base = {"kind": Kind.QUOTE_REQUEST, "language": "en", "destination": "Rhodes",
            "check_in": CI, "check_out": CO, "adults": 2, "children_ages": []}  # fmt: skip
    return TravelRequest(**{**base, **changes})


class FakeLLM:
    def __init__(self, answer):
        self.answer = answer

    def invoke(self, messages):
        return self.answer


DEFAULT_HITS = [Hit("A-1", "Rhodes", 0.1), Hit("A-2", "Rhodes", 0.2), Hit("A-9", "Rhodes", 0.3)]


def make(answer, hits=None, check=None):
    hits = DEFAULT_HITS if hits is None else hits
    calls = {"retrieve": 0}

    def retrieve(request):
        calls["retrieve"] += 1
        return hits

    graph = build_graph(
        FakeLLM(answer),
        retrieve,
        lambda ids: {i: OFFERS[i] for i in ids if i in OFFERS},
        check or (lambda *a: True),
        checkpointer=InMemorySaver(),
        sleep=lambda seconds: None,
    )
    return graph, calls


CONFIG = {"configurable": {"thread_id": "t1"}}


def run(graph):
    steps = graph.stream({"email": "Rhodes, 10-17 June 2027"}, CONFIG, stream_mode="updates")
    return [next(iter(step)) for step in steps]


def test_a_complete_request_runs_until_the_approval_pause():
    graph, _ = make(req())
    assert run(graph) == ["extract", "retrieve", "availability", "draft", "__interrupt__"]
    assert graph.get_state(CONFIG).next == ("approval",)  # waiting for a person


def test_every_draft_line_cites_its_offer_and_unknown_offers_are_dropped():
    graph, _ = make(req())
    run(graph)
    lines = graph.get_state(CONFIG).values["lines"]
    assert [x["offer_id"] for x in lines] == ["A-1", "A-2"]  # A-9 is not in the database
    assert lines[0]["net_total_eur"] == 2 * 7 * 80
    assert lines[1]["net_total_eur"] == 2 * 700


def test_sold_out_is_dropped():
    graph, _ = make(req(), hits=[Hit("A-1", "Rhodes", 0.1), Hit("A-3", "Rhodes", 0.2)],
                    check=lambda oid, *_: oid != "A-3")  # fmt: skip
    run(graph)
    assert [x["offer_id"] for x in graph.get_state(CONFIG).values["lines"]] == ["A-1"]


def test_a_supplier_that_does_not_answer_is_marked_unknown_in_the_draft():
    def down(*_):
        raise TimeoutError

    graph, _ = make(req(), check=down)
    run(graph)
    assert graph.get_state(CONFIG).values["lines"][0]["availability"] == "unknown"


def test_nothing_in_our_price_list_goes_to_a_person_without_a_draft():
    graph, _ = make(req(destination="Giappone"), hits=[])
    assert run(graph) == ["extract", "retrieve", "hand_to_agent"]
    assert "lines" not in graph.get_state(CONFIG).values


def test_approving_resumes_the_same_run():
    graph, _ = make(req())
    run(graph)
    graph.invoke(Command(resume={"action": "approve"}), CONFIG)
    state = graph.get_state(CONFIG)
    assert state.values["next_step"] == "approved" and state.next == ()


def test_rejecting_ends_the_run_as_rejected():
    graph, _ = make(req())
    run(graph)
    graph.invoke(Command(resume={"action": "reject"}), CONFIG)
    assert graph.get_state(CONFIG).values["next_step"] == "rejected"


def test_missing_details_stop_before_any_search():
    graph, calls = make(req(check_in=None, check_out=None))
    assert run(graph) == ["extract", "ask_customer"]
    assert calls["retrieve"] == 0
    assert graph.get_state(CONFIG).values["questions"]


def test_a_complaint_goes_to_a_person_and_nothing_is_drafted():
    graph, calls = make(req(kind=Kind.COMPLAINT))
    assert run(graph) == ["extract", "hand_to_agent"]
    assert calls["retrieve"] == 0 and "lines" not in graph.get_state(CONFIG).values


def test_an_offer_not_sold_in_that_month_is_left_out(monkeypatch):
    monkeypatch.setitem(OFFERS, "A-1", {**OFFERS["A-1"], "valid_months": "Jul-Aug"})
    graph, _ = make(req())  # travels in June
    run(graph)
    assert [x["offer_id"] for x in graph.get_state(CONFIG).values["lines"]] == ["A-2"]


@pytest.mark.parametrize("error", [ConnectionError("down"), httpx.ConnectError("refused")])
def test_when_the_model_is_down_a_person_reads_the_email(error):
    class Down:
        def invoke(self, messages):
            raise error

    graph = build_graph(
        Down(), None, None, None, checkpointer=InMemorySaver(), sleep=lambda s: None
    )
    graph.invoke({"email": "Rhodes, 10-17 June 2027"}, CONFIG)
    values = graph.get_state(CONFIG).values
    assert values["next_step"] == "human" and "model unavailable" in values["problems"][0]


def test_an_empty_draft_cannot_be_approved_but_can_be_rejected():
    with pytest.raises(ValueError):
        apply_decision([], {"action": "approve"})
    assert apply_decision([], {"action": "reject"}) == ("rejected", [])


def test_when_search_is_down_a_person_takes_over():
    def down(request):
        raise ConnectionError("embeddings unavailable")

    graph = build_graph(
        FakeLLM(req()), down, None, None, checkpointer=InMemorySaver(), sleep=lambda s: None
    )
    graph.invoke({"email": "Rhodes, 10-17 June 2027"}, CONFIG)
    values = graph.get_state(CONFIG).values
    assert values["next_step"] == "human" and "search unavailable" in values["problems"][0]


def test_a_destination_we_do_not_sell_goes_to_a_person_without_questions():
    graph = build_graph(
        FakeLLM(req(destination="Calabria", adults=None)), None, None, None,
        checkpointer=InMemorySaver(), sells=lambda place: False,
    )  # fmt: skip
    graph.invoke({"email": "Rhodes, 10-17 June 2027"}, CONFIG)
    values = graph.get_state(CONFIG).values
    assert values["next_step"] == "human" and values["questions"] == []

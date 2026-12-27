r"""The workflow as a LangGraph state graph.

    extract --(route_after_extract)--> retrieve --(found?)--> availability -> draft -> approval
                                   \--> ask_customer      \--(nothing)--> hand_to_agent
                                    \-> hand_to_agent
    approval PAUSES the run (interrupt) until a person approves, edits or rejects it.

Routing and prices are plain Python. The model only ever reads language (inside `extract`).
State holds plain JSON-like values only, so the Postgres checkpointer can save it.

The draft is INTERNAL (for the agent who approves it): it shows supplier net prices, which must
never go to a customer (spec A2). The customer-facing text comes later, after human approval.
"""

import time
from collections.abc import Callable
from datetime import date
from typing import Any, TypedDict

from langgraph.graph import END, START, StateGraph
from langgraph.types import interrupt

from tqa.children import child_shares
from tqa.extract import extract
from tqa.quote import internal_notes, questions_reply, quote_reply, selling_price
from tqa.request import TravelRequest
from tqa.resilience import TRANSIENT, call_with_retry
from tqa.search import Hit


class State(TypedDict, total=False):
    email: str
    status: str  # ready | needs_info | human (from extract)
    request: dict | None
    questions: list[str]
    problems: list[str]
    offer_ids: list[str]
    availability: dict[str, str]  # offer_id -> available | sold_out | unknown
    lines: list[dict]  # draft lines, each cites its offer_id
    reply: str  # text for the customer; a person sends it
    next_step: str  # approved | rejected | ask_customer | human


def route_after_extract(state: State) -> str:
    """The conditional edge after `extract`. Anything unclear goes to a person, never forward."""
    status = state.get("status")
    return {"ready": "retrieve", "needs_info": "ask_customer", "human": "hand_to_agent"}.get(
        status, "hand_to_agent"
    )


def net_total(
    offer: dict, adults: int, nights: int, children_ages: list[int] | None = None
) -> float | None:
    """Supplier net price for this party and stay, or None if the stay is below the minimum.

    Children are added by the supplier's rule (see tqa.children).
    """
    shares, _ = child_shares(offer, children_ages or [])
    percent = adults * 100 + sum(shares)  # 2 adults and one half-price child = 250
    if nights < offer["min_nights"]:
        return None
    elif offer["price_unit"] == "per_person_per_night":
        return offer["net_price_eur_pp"] * percent * nights / 100
    elif offer["price_unit"] == "per_person_package":
        return offer["net_price_eur_pp"] * percent / 100
    else:
        raise ValueError(f"Unknown price_unit {offer['price_unit']}")


MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]


def valid_in(valid_months: str, month: int) -> bool:
    """ "May-Jun;Sep" style ranges. "Nov-Mar" wraps over the new year."""
    for part in valid_months.split(";"):
        first, _, last = part.strip().partition("-")
        start, end = MONTHS.index(first) + 1, MONTHS.index(last or first) + 1
        if start <= month <= end if start <= end else month >= start or month <= end:
            return True
    return False


def route_after_retrieve(state: State) -> str:
    """Nothing matched our price list (e.g. Japan): a person looks, we never draft from nothing."""
    return "availability" if state.get("offer_ids") else "hand_to_agent"


def availability_for(
    offer: dict, check_in: date, check_out: date, api: Callable[[str, date, date], bool]
) -> str:
    """Is this offer free on these dates? Errors are results: a timeout is "unknown".

    Only portal offers have an API; for the others a person has to ask the supplier.
    """
    source = offer.get("availability_source")
    if source != "portal":
        return "unknown"
    try:
        is_available = api(offer["offer_id"], check_in, check_out)
        return "available" if is_available else "sold_out"
    except TimeoutError:
        return "unknown"


def apply_decision(lines: list[dict], decision: dict) -> tuple[str, list[dict]]:
    """Turn the human's answer into (next_step, lines). The default is DENY, never approve.

    Rejecting is always possible. Approving or editing needs at least one line, and every line
    needs an offer_id: every price has a source.
    """
    if not isinstance(decision, dict):
        raise ValueError("decision must be a dict")  # noqa: TRY004 one error type for any bad decision

    action = decision.get("action")

    def validate_lines(candidate_lines: list[dict]) -> None:
        if not isinstance(candidate_lines, list):
            raise ValueError("lines must be a list")  # noqa: TRY004 same contract
        if not candidate_lines:
            raise ValueError("there is nothing to approve")
        for line in candidate_lines:
            if not isinstance(line, dict) or "offer_id" not in line:
                raise ValueError("every price needs its source")
            selling, net = line.get("selling_total_eur"), line.get("net_total_eur")
            if selling is not None and net is not None and selling < net:
                raise ValueError("a selling price is below the net price")

    if action == "reject":
        return "rejected", lines
    if action == "approve":
        validate_lines(lines)
        return "approved", lines
    if action == "edit":
        edited_lines = decision.get("lines")
        validate_lines(edited_lines)
        return "approved", edited_lines
    raise ValueError(f"unknown action {action}")


def build_graph(
    llm,
    retrieve: Callable[[TravelRequest], list[Hit]],
    load_offers: Callable[[list[str]], dict[str, dict]],
    check_api: Callable[[str, date, date], bool],
    checkpointer=None,
    sleep: Callable[[float], None] = time.sleep,
    sells: Callable[[str], bool] = lambda destination: True,
):
    """Wire the nodes. Everything outside the graph is passed in, so tests need no database."""

    def extract_node(state: State) -> dict[str, Any]:
        try:
            r = call_with_retry(lambda: extract(state["email"], llm), sleep=sleep)
        except TRANSIENT as e:  # degrade: no model means a person reads the email
            return {"status": "human", "problems": [f"model unavailable: {type(e).__name__}"]}
        destination = r.request.destination if r.request else None
        if r.status != "human" and destination and not sells(destination):
            # asking a customer for dates to a place we do not sell wastes their time
            return {
                "status": "human",
                "problems": [f"we do not sell: {destination}"],
                "request": r.request.model_dump(mode="json"),
                "questions": [],
            }
        return {
            "status": r.status,
            "request": r.request.model_dump(mode="json") if r.request else None,
            "questions": r.questions,
            "problems": r.problems,
        }

    def retrieve_node(state: State) -> dict[str, Any]:
        request = TravelRequest(**state["request"])
        try:  # search embeds the query with the same local model server, so it can be down too
            hits = call_with_retry(lambda: retrieve(request), sleep=sleep)
        except TRANSIENT as e:
            return {"offer_ids": [], "problems": [f"search unavailable: {type(e).__name__}"]}
        return {"offer_ids": list(dict.fromkeys(h.offer_id for h in hits))}

    def availability_node(state: State) -> dict[str, Any]:
        req = TravelRequest(**state["request"])
        offers = load_offers(state["offer_ids"])

        def check(*args):
            return call_with_retry(lambda: check_api(*args), sleep=sleep)

        return {
            "availability": {
                oid: availability_for(offers[oid], req.check_in, req.check_out, check)
                for oid in state["offer_ids"]
                if oid in offers
            }
        }

    def draft_node(state: State) -> dict[str, Any]:
        req = TravelRequest(**state["request"])
        nights = (req.check_out - req.check_in).days
        # prices are read from the database NOW, never from the embedded text (they may have changed)
        offers = load_offers(state["offer_ids"])
        lines = []
        for offer_id in state["offer_ids"]:
            offer = offers.get(offer_id)
            status = state["availability"].get(offer_id, "unknown")
            if (
                offer is None
                or status == "sold_out"
                or not valid_in(offer["valid_months"], req.check_in.month)
            ):
                continue
            ages = req.children_ages or []
            total = net_total(offer, req.adults, nights, ages)
            if total is not None:
                selling = selling_price(total)
                lines.append(
                    {
                        "offer_id": offer_id,
                        "name": offer["name"],
                        "destination": offer.get("destination"),  # ours, never the email's words
                        "net_total_eur": total,
                        "selling_total_eur": selling,
                        "notes": internal_notes(selling, req.budget_eur),
                        "adults": req.adults,
                        "children": len(ages),
                        "child_note": child_shares(offer, ages)[1],
                        "availability": status,  # "unknown" = a person must ask the supplier
                    }
                )
        return {"lines": lines, "reply": quote_reply(state["request"], lines)}

    def approval_node(state: State) -> dict[str, Any]:
        # On resume LangGraph re-runs this node from the top: nothing above interrupt() may have
        # a side effect (no email, no write).
        decision = interrupt({"lines": state["lines"], "reply": state.get("reply", "")})
        next_step, lines = apply_decision(state["lines"], decision)
        # rebuilt from the approved lines, so an edited price is the price in the text
        reply = quote_reply(state["request"], lines) if next_step == "approved" else ""
        return {"next_step": next_step, "lines": lines, "reply": reply}

    def ask_customer_node(state: State) -> dict[str, Any]:
        language = (state.get("request") or {}).get("language", "en")
        reply = questions_reply(language, state.get("questions", []))
        return {"next_step": "ask_customer", "reply": reply}

    def hand_to_agent_node(state: State) -> dict[str, Any]:
        return {"next_step": "human"}

    g = StateGraph(State)
    g.add_node("extract", extract_node)
    g.add_node("retrieve", retrieve_node)
    g.add_node("availability", availability_node)
    g.add_node("draft", draft_node)
    g.add_node("approval", approval_node)
    g.add_node("ask_customer", ask_customer_node)
    g.add_node("hand_to_agent", hand_to_agent_node)
    g.add_edge(START, "extract")
    g.add_conditional_edges(
        "extract", route_after_extract, ["retrieve", "ask_customer", "hand_to_agent"]
    )
    g.add_conditional_edges("retrieve", route_after_retrieve, ["availability", "hand_to_agent"])
    g.add_edge("availability", "draft")
    g.add_edge("draft", "approval")
    for last in ("approval", "ask_customer", "hand_to_agent"):
        g.add_edge(last, END)
    return g.compile(checkpointer=checkpointer)

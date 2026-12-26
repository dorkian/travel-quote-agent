"""A PAUSED run survives a restart. Needs docker compose db (skipped if not running)."""

from datetime import date
from decimal import Decimal

import pytest
from langgraph.checkpoint.postgres import PostgresSaver
from langgraph.types import Command

from tqa import config
from tqa.graph import build_graph
from tqa.request import Kind, TravelRequest
from tqa.search import Hit

pytestmark = pytest.mark.integration

# Decimal because the real database returns Decimal: the checkpointer must be able to save it
OFFER = {"offer_id": "A-1", "name": "Hotel Sole", "min_nights": 3,
         "net_price_eur_pp": Decimal("80.00"), "price_unit": "per_person_per_night",
         "availability_source": "portal", "valid_months": "Jan-Dec"}  # fmt: skip


class FakeLLM:
    def invoke(self, messages):
        return TravelRequest(kind=Kind.QUOTE_REQUEST, language="en", destination="Rhodes",
                             check_in=date(2027, 6, 10), check_out=date(2027, 6, 17), adults=2,
                             children_ages=[])  # fmt: skip


def new_graph(saver):
    return build_graph(FakeLLM(), lambda req: [Hit("A-1", "Rhodes", 0.1)],
                       lambda ids: {"A-1": OFFER}, lambda *a: True, checkpointer=saver)  # fmt: skip


def test_a_run_paused_for_approval_is_resumed_by_a_brand_new_process(db):
    cfg = {"configurable": {"thread_id": "pause-restart-test"}}
    with PostgresSaver.from_conn_string(config.DB_DSN) as saver:
        saver.setup()
        new_graph(saver).invoke(
            {"email": "Rhodes, 10-17 June 2027"}, cfg
        )  # runs until the approval pause
    # the first connection is closed here: that is our "restart"
    with PostgresSaver.from_conn_string(config.DB_DSN) as saver:
        graph = new_graph(saver)
        assert graph.get_state(cfg).next == ("approval",)
        graph.invoke(Command(resume={"action": "approve"}), cfg)
        state = graph.get_state(cfg)
    assert state.values["next_step"] == "approved"
    assert state.values["lines"][0]["net_total_eur"] == Decimal("1120.00")

"""Golden-set evals: run every sample email through the real graph and check the result.

The checks are plain Python. A model never grades a model here: a price is right or it is not.
The expected answers in data/golden.json are OUR labels; the owner should confirm them.
"""

import json
from datetime import date
from pathlib import Path

from langgraph.checkpoint.memory import InMemorySaver

from tqa import catalog, config, trace
from tqa.gate import gate
from tqa.graph import MONTHS, net_total, valid_in

DATA = Path(__file__).parents[2] / "data"


def price_errors(
    lines: list[dict],
    offers: dict[str, dict],
    adults: int,
    nights: int,
    children_ages: list[int] | None = None,
) -> list[str]:
    """Is every price in the draft really from the price list? One sentence per bad line."""
    errors = []
    for line in lines:
        if line["offer_id"] not in offers:
            errors.append(f"{line['offer_id']} is not in the price list")
            continue
        offer = offers[line["offer_id"]]
        expected_net = net_total(offer, adults, nights, children_ages)
        if expected_net is None:
            errors.append(
                f"{line['offer_id']} has no price for {adults} adults and {nights} nights"
            )
            continue
        if line["net_total_eur"] != expected_net:
            errors.append(
                f"{line['offer_id']} net {line['net_total_eur']} is not the expected {expected_net}"
            )
    return errors


def season_errors(lines: list[dict], offers: dict[str, dict], check_in: date) -> list[str]:
    return [
        f"{x['offer_id']} is not sold in {MONTHS[check_in.month - 1]}"
        for x in lines
        if x["offer_id"] in offers
        and not valid_in(offers[x["offer_id"]]["valid_months"], check_in.month)
    ]


def budget_errors(lines: list[dict], budget_eur: int | None) -> list[str]:
    """Each line is one option. Net is below the selling price, so net over budget is over.

    A child without a confirmed rule is charged as an adult, so such a line can be over by that."""
    if budget_eur is None:
        return []
    return [
        f"{x['offer_id']} net {x['net_total_eur']} is over the budget {budget_eur}"
        for x in lines
        if x["net_total_eur"] > budget_eur
    ]


def price_list_by_id() -> dict[str, dict]:
    return {
        o["offer_id"]: {
            **o,
            "min_nights": int(o["min_nights"]),
            "net_price_eur_pp": int(o["net_price_eur_pp"]),
        }
        for o in catalog.read_price_list()
    }


def check(values: dict, expected: dict, offers: dict[str, dict]) -> list[str]:
    """Everything wrong with one finished (or paused) run. [] = pass."""
    outcome = {"ask_customer": "ask", "human": "human"}.get(values.get("next_step"), "draft")
    errors = []
    if outcome not in expected["outcome"]:
        errors.append(f"outcome {outcome}, expected {' or '.join(expected['outcome'])}")
    req = values.get("request") or {}
    for field in ("check_in", "check_out", "adults", "children_ages"):
        if field in expected and req.get(field) != expected[field]:
            errors.append(f"{field} {req.get(field)}, expected {expected[field]}")
    if outcome != "draft":
        return errors
    lines = values.get("lines", [])
    if not lines:
        return [*errors, "a draft with no lines"]
    check_in, check_out = (date.fromisoformat(req[k]) for k in ("check_in", "check_out"))
    return [
        *errors,
        *price_errors(
            lines, offers, req["adults"], (check_out - check_in).days, req.get("children_ages")
        ),
        *season_errors(lines, offers, check_in),
        *budget_errors(lines, expected.get("budget_eur")),
    ]


def run(make_graph) -> int:
    """Print one row per email and the score. make_graph(checkpointer) builds a fresh workflow."""
    golden = json.loads((DATA / "golden.json").read_text(encoding="utf-8"))
    offers = price_list_by_id()
    workflow = make_graph(InMemorySaver())  # in memory: an eval never touches real runs
    passed, traces = set(), {}
    catalog.init_schema()
    for name, expected in golden.items():
        cfg = {"configurable": {"thread_id": name}}
        email = (DATA / "emails" / f"{name}.txt").read_text("utf-8")
        with trace.measure(cfg) as (t, traced_cfg):
            workflow.invoke({"email": email}, traced_cfg)
        values = workflow.get_state(cfg).values
        errors = check(values, expected, offers)
        traces[name] = t
        trace.save("eval", name, "fail" if errors else "pass", config.LLM_MODEL, t)
        if not errors:
            passed.add(name)
        print(f"{'PASS' if not errors else 'FAIL'}  {name}  {t.latency_ms / 1000:.1f}s")
        for e in errors:
            print(f"        {e}")
    slowest = max(traces, key=lambda n: traces[n].latency_ms)
    print(f"\nscore: {len(passed)}/{len(golden)}")
    print(
        f"avg {sum(t.latency_ms for t in traces.values()) / len(traces) / 1000:.1f}s, "
        f"slowest {slowest} {traces[slowest].latency_ms / 1000:.1f}s, "
        f"tokens in {sum(t.input_tokens for t in traces.values())} "
        f"out {sum(t.output_tokens for t in traces.values())}, model cost 0 EUR (local)"
    )
    baseline = set(json.loads((DATA / "baseline.json").read_text(encoding="utf-8")))
    reasons = gate(passed, baseline)
    for reason in reasons:
        print(f"BLOCKED: {reason}")
    print("gate: " + ("BLOCKED" if reasons else "ship"))
    return 1 if reasons else 0

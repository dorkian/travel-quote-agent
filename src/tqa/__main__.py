"""`uv run python -m tqa ingest` then `uv run python -m tqa search "query" [--dest X]`.
`uv run python -m tqa extract data/emails/13-*.txt [more files]` shows what the agent understood.
`uv run python -m tqa graph data/emails/02-*.txt` runs the workflow until a person must approve.
`uv run python -m tqa approve data/emails/02-*.txt [approve|reject]` resumes it.
`uv run python -m tqa eval` scores all sample emails against data/golden.json.
"""

import sys
from pathlib import Path

from langgraph.checkpoint.postgres import PostgresSaver
from langgraph.types import Command

from tqa import (
    catalog,
    config,
    destinations,
    evals,
    extract,
    graph,
    index,
    search,
    suppliers,
    trace,
)


def _graph(saver):
    store = index.make_store()
    price_list = catalog.read_price_list()

    def retrieve(req):
        hits = []
        for place in destinations.resolve(req.destination or "", price_list):
            query = f"{place} holiday for {req.adults} adults"
            hits += search.search_offers(store, query, destination=place, k=2)
        return sorted(hits, key=lambda h: h.distance)

    return graph.build_graph(
        extract.make_llm(),
        retrieve,
        catalog.get_offers,
        suppliers.mock_check_availability,
        checkpointer=saver,
    )


def _cfg(path: str) -> dict:
    return {"configurable": {"thread_id": Path(path).stem}}  # one run per email file


def _show(steps) -> None:
    for step in steps:
        for node, update in step.items():
            if node == "__interrupt__":
                print("  ⏸  waiting for a person: `python -m tqa approve <file> [approve|reject]`")
                continue
            print(f"  -> {node}")
            for oid, status in (update.get("availability") or {}).items():
                print(f"       {oid}: {status}")
            for line in update.get("lines", []):
                print(
                    f"       {line['offer_id']}  {line['name']}  net {line['net_total_eur']} EUR"
                    f"  [{line['availability']}]"
                )
            for q in update.get("questions", []):
                print(f"       ask: {q}")


def main(argv: list[str]) -> int:
    if argv[:1] == ["ingest"]:
        offers = catalog.read_price_list()
        catalog.init_schema()
        n = catalog.load_offers(offers)
        m = index.index_offers(offers, index.make_store())
        print(f"loaded {n} offers into Postgres, embedded {m} chunks into pgvector")
        return 0
    if argv[:1] == ["search"] and len(argv) >= 2:
        dest = argv[argv.index("--dest") + 1] if "--dest" in argv else None
        for h in search.search_offers(index.make_store(), argv[1], destination=dest):
            print(f"{h.distance:.3f}  {h.offer_id}  {h.destination}")
        return 0
    if argv[:1] == ["extract"] and len(argv) >= 2:
        llm = extract.make_llm()
        for path in argv[1:]:
            r = extract.extract(Path(path).read_text(encoding="utf-8"), llm)
            print(f"\n== {Path(path).name}: {r.status.upper()}")
            if r.request:
                print(r.request.model_dump_json(exclude_none=True))
            for q in r.questions:
                print(f"  ask: {q}")
            for p in r.problems:
                print(f"  problem: {p}")
        return 0
    if argv[:1] == ["eval"]:
        return evals.run(_graph)
    if argv[:1] == ["graph"] and len(argv) >= 2:
        with PostgresSaver.from_conn_string(config.DB_DSN) as saver:
            saver.setup()
            g = _graph(saver)
            for path in argv[1:]:
                print(f"\n== {Path(path).name}")
                email = Path(path).read_text(encoding="utf-8")
                with trace.measure(_cfg(path)) as (t, cfg):
                    _show(g.stream({"email": email}, cfg, stream_mode="updates"))
                status = g.get_state(_cfg(path)).values.get("next_step") or "waiting_approval"
                catalog.init_schema()
                trace.save("graph", Path(path).stem, status, config.LLM_MODEL, t)
                print(f"  {t.latency_ms / 1000:.1f}s, tokens {t.input_tokens}+{t.output_tokens}")
        return 0
    if argv[:1] == ["approve"] and len(argv) >= 2:
        # argv: approve <email file> [approve|reject]   (a separate process = a real "restart")
        action = argv[2] if len(argv) > 2 else "approve"
        with PostgresSaver.from_conn_string(config.DB_DSN) as saver:
            g = _graph(saver)
            print(f"\n== {Path(argv[1]).name}: {action}")
            _show(
                g.stream(Command(resume={"action": action}), _cfg(argv[1]), stream_mode="updates")
            )
            print("  final:", g.get_state(_cfg(argv[1])).values.get("next_step"))
        return 0
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

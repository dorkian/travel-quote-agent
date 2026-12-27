"""`uv run python -m tqa ingest` then `uv run python -m tqa search "query" [--dest X]`.
`uv run python -m tqa extract data/emails/13-*.txt [more files]` shows what the agent understood.
`uv run python -m tqa graph data/emails/02-*.txt` runs the workflow until a person must approve.
`uv run python -m tqa approve data/emails/02-*.txt [approve|reject]` resumes it.
`uv run python -m tqa eval` scores all sample emails against data/golden.json.
`uv run --env-file .env python -m tqa fetch` runs unread mail of a test account (reads only).
`uv run python -m tqa report` writes reports/report.md from the fetched runs.
"""

import imaplib
import os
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
    mailbox,
    report,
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
        sells=lambda place: bool(destinations.resolve(place, price_list)),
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
                    f"  sell {line.get('selling_total_eur')} EUR  [{line['availability']}]"
                )
                if line.get("child_note"):
                    print(
                        f"         {line['adults']} adults + {line['children']} children, "
                        f"{line['child_note']}"
                    )
                for note in line.get("notes", []):
                    print(f"         ! {note}")
            for q in update.get("questions", []):
                print(f"       ask: {q}")
            if node != "extract" and update.get("reply"):
                print("       --- reply to the customer (not sent) ---")
                print("".join(f"       {row}\n" for row in update["reply"].splitlines()), end="")


def _run_email(g, source: str, case: str, text: str) -> None:
    """Start one run, show its steps and save its trace."""
    with trace.measure(_cfg(case)) as (t, cfg):
        _show(g.stream({"email": text}, cfg, stream_mode="updates"))
    status = g.get_state(_cfg(case)).values.get("next_step") or "waiting_approval"
    catalog.init_schema()
    result = g.get_state(_cfg(case)).values
    trace.save(source, case, status, config.LLM_MODEL, t, text=text, result=_without_email(result))
    print(f"  {t.latency_ms / 1000:.1f}s, tokens {t.input_tokens}+{t.output_tokens}")


def _without_email(values: dict) -> dict:
    return {k: v for k, v in values.items() if k != "email"}


def _record(mail, status: str, result: dict) -> None:
    """A row for an email that never finished a run."""
    trace.save(
        "fetch", mail.thread_id, status, config.LLM_MODEL, trace.Trace(),
        text=mail.text, result=result,
    )  # fmt: skip


def _fetch() -> int:
    user, password = os.environ.get("TQA_IMAP_USER"), os.environ.get("TQA_IMAP_PASSWORD")
    if not user or not password:
        print("set TQA_IMAP_USER and TQA_IMAP_PASSWORD in .env (a TEST account), then run:")
        print("  uv run --env-file .env python -m tqa fetch")
        return 2
    try:
        mails = mailbox.fetch_unread(user, password.replace(" ", ""))
    except imaplib.IMAP4.error as e:
        print(f"the mail server refused: {e}")
        return 1
    print(f"{len(mails)} unread")
    with PostgresSaver.from_conn_string(config.DB_DSN) as saver:
        saver.setup()
        catalog.init_schema()
        g = _graph(saver)
        for mail in mails:
            print(f"\n== {mail.thread_id}  {mail.subject}")
            state = g.get_state(_cfg(mail.thread_id))
            if state.next == ("approval",) or state.values.get("next_step"):
                print("  already processed")
            elif mail.hold:
                print(f"  -> hand to agent: {mail.hold}")
                _record(mail, "held", {"problems": [mail.hold]})
            else:
                try:
                    _run_email(g, "fetch", mail.thread_id, mail.text)
                except Exception as e:  # noqa: BLE001 one bad email must not stop the batch; recorded
                    print(f"  ERROR {type(e).__name__}: {e}")
                    _record(mail, "error", {"error": f"{type(e).__name__}: {e}"})
    return 0


def main(argv: list[str]) -> int:
    if argv[:1] == ["fetch"]:
        return _fetch()
    if argv[:1] == ["report"]:
        print(f"{report.write()} emails written to {report.REPORT}")
        return 0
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
                _run_email(g, "graph", Path(path).stem, email)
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

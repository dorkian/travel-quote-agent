"""Turns the `runs` table into one readable file: each email, what the model said, what we did."""

import json
from pathlib import Path

import psycopg
import psycopg.rows

from tqa.config import DB_DSN

REPORT = Path(__file__).parents[2] / "reports" / "report.md"
# What the workflow produced, in reading order
SHOWN = (
    "model_answers",
    "request",
    "questions",
    "availability",
    "lines",
    "reply",
    "problems",
    "error",
)


def _fenced(text: str) -> str:
    """Email text is untrusted: keep it inside a code block so nothing in it renders."""
    fence = "~~~"
    while fence in text:
        fence += "~"
    return f"{fence}text\n{text.rstrip()}\n{fence}"


def render(rows: list[dict]) -> str:
    counts: dict[str, int] = {}
    for r in rows:
        counts[r["status"]] = counts.get(r["status"], 0) + 1
    out = ["# Run report", "", f"{len(rows)} runs: " + ", ".join(
        f"{n} {status}" for status, n in sorted(counts.items())), ""]  # fmt: skip
    for i, r in enumerate(rows, 1):
        out += [
            f"## {i}. {r['case_id']} : {r['status']}",
            "",
            f"{r['latency_ms'] / 1000:.1f}s, tokens {r['input_tokens']}+{r['output_tokens']}",
            "",
            "**Input**",
            _fenced(r["input"] or "(not stored: set TQA_TRACE_CONTENT=1)"),
            "",
        ]
        result = {k: v for k in SHOWN if (v := (r["output"] or {}).get(k))}
        if result:
            out += ["**Response**", _fenced(json.dumps(result, indent=2, ensure_ascii=False)), ""]
        out += ["**Verdict** (right / wrong, why): ", ""]
    return "\n".join(out)


def write(source: str = "fetch", dsn: str = DB_DSN, path: Path = REPORT) -> int:
    """The latest run of every email from this source. Returns how many."""
    with psycopg.connect(dsn, row_factory=psycopg.rows.dict_row) as conn:
        rows = conn.execute(
            "SELECT * FROM (SELECT DISTINCT ON (case_id) * FROM runs WHERE source = %s "
            "ORDER BY case_id, id DESC) latest ORDER BY id",
            (source,),
        ).fetchall()
    path.parent.mkdir(exist_ok=True)
    path.write_text(render(rows), encoding="utf-8")
    return len(rows)

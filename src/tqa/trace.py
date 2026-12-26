"""One row per run: how long, how many tokens, how it ended.

The email text and the response are customer data, so they are stored only when
TQA_TRACE_CONTENT=1 is set (use it with a test account).
"""

import json
import os
import time
from contextlib import contextmanager
from dataclasses import dataclass, field

import psycopg
from langchain_core.callbacks import BaseCallbackHandler, UsageMetadataCallbackHandler

from tqa.config import DB_DSN


@dataclass
class Trace:
    latency_ms: int = 0
    input_tokens: int = 0
    output_tokens: int = 0
    model_answers: list[str] = field(default_factory=list)  # raw, before our code corrects them


def keeps_content() -> bool:
    return os.environ.get("TQA_TRACE_CONTENT") == "1"


class _Answers(BaseCallbackHandler):
    def __init__(self, into: list[str]):
        self.into = into

    def on_llm_end(self, response, **kwargs):
        self.into.extend(g.text for batch in response.generations for g in batch)


@contextmanager
def measure(config: dict):
    """Time a graph run and count its tokens: `with measure(config) as (trace, config): ...`"""
    usage, trace = UsageMetadataCallbackHandler(), Trace()
    start = time.perf_counter()
    try:
        yield trace, {**config, "callbacks": [usage, _Answers(trace.model_answers)]}
    finally:
        trace.latency_ms = round((time.perf_counter() - start) * 1000)
        for tokens in usage.usage_metadata.values():
            trace.input_tokens += tokens["input_tokens"]
            trace.output_tokens += tokens["output_tokens"]


def save(
    source: str,
    case: str,
    status: str,
    model: str,
    trace: Trace,
    dsn: str = DB_DSN,
    *,
    text: str | None = None,
    result: dict | None = None,
) -> None:
    output = None
    if keeps_content():
        output = json.dumps({**(result or {}), "model_answers": trace.model_answers}, default=str)
    with psycopg.connect(dsn) as conn:
        conn.execute(
            "INSERT INTO runs (source, case_id, status, model, input_tokens, output_tokens, "
            "latency_ms, input, output) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)",
            (source, case, status, model, trace.input_tokens, trace.output_tokens,
             trace.latency_ms, text if keeps_content() else None, output),
        )  # fmt: skip

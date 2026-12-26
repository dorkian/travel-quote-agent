"""One row per run: how long, how many tokens, how it ended. Never the email text (customer data)."""

import time
from contextlib import contextmanager
from dataclasses import dataclass

import psycopg
from langchain_core.callbacks import UsageMetadataCallbackHandler

from tqa.config import DB_DSN


@dataclass
class Trace:
    latency_ms: int = 0
    input_tokens: int = 0
    output_tokens: int = 0


@contextmanager
def measure(config: dict):
    """Time a graph run and count its tokens: `with measure(config) as (trace, config): ...`"""
    usage, trace = UsageMetadataCallbackHandler(), Trace()
    start = time.perf_counter()
    try:
        yield trace, {**config, "callbacks": [usage]}
    finally:
        trace.latency_ms = round((time.perf_counter() - start) * 1000)
        for tokens in usage.usage_metadata.values():
            trace.input_tokens += tokens["input_tokens"]
            trace.output_tokens += tokens["output_tokens"]


def save(source: str, case: str, status: str, model: str, trace: Trace, dsn: str = DB_DSN) -> None:
    with psycopg.connect(dsn) as conn:
        conn.execute(
            "INSERT INTO runs (source, case_id, status, model, input_tokens, output_tokens, "
            "latency_ms) VALUES (%s, %s, %s, %s, %s, %s, %s)",
            (source, case, status, model, trace.input_tokens, trace.output_tokens,
             trace.latency_ms),
        )  # fmt: skip

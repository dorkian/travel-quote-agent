"""Retries for outages. Only for calls that are safe to repeat (reading, asking), never for sends."""

import time
from collections.abc import Callable

import httpx

# Outages worth a second try. Anything else is a bug or a bad input: repeating it changes nothing.
# httpx.TransportError: the model client lets these through when it streams (found by a real outage)
TRANSIENT = (TimeoutError, ConnectionError, httpx.TransportError)


def call_with_retry[T](
    call: Callable[[], T], *, attempts: int = 3, sleep: Callable[[float], None] = time.sleep
) -> T:
    """Return call(). On a TRANSIENT error wait 1 s, 2 s, 4 s... and try again.

    After the last attempt the error goes to the caller. Other errors are never retried.
    """
    for attempt in range(attempts):
        try:
            return call()
        except TRANSIENT:
            if attempt < attempts - 1:
                sleep(2**attempt)
            else:
                raise

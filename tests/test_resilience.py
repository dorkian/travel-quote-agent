"""A hiccup is retried, an outage is handed to a person, a bug stays loud."""

import pytest

from tqa.resilience import call_with_retry


def flaky(*outcomes):
    """A call that raises or returns the next item each time it is called."""
    left, calls = list(outcomes), []

    def call():
        calls.append(1)
        item = left.pop(0)
        if isinstance(item, Exception):
            raise item
        return item

    call.calls = calls
    return call


def test_a_call_that_works_is_made_once_without_waiting():
    waits, call = [], flaky("ok")
    assert call_with_retry(call, sleep=waits.append) == "ok"
    assert len(call.calls) == 1 and waits == []


def test_a_hiccup_is_retried_with_growing_pauses():
    waits = []
    call = flaky(TimeoutError(), ConnectionError(), "ok")
    assert call_with_retry(call, sleep=waits.append) == "ok"
    assert waits == [1, 2]


def test_after_the_last_attempt_the_error_comes_out_and_there_is_no_useless_pause():
    waits, call = [], flaky(TimeoutError(), TimeoutError(), TimeoutError())
    with pytest.raises(TimeoutError):
        call_with_retry(call, sleep=waits.append)
    assert len(call.calls) == 3 and waits == [1, 2]


def test_the_number_of_attempts_can_be_chosen():
    call = flaky(TimeoutError())
    with pytest.raises(TimeoutError):
        call_with_retry(call, attempts=1, sleep=lambda s: None)
    assert len(call.calls) == 1


def test_a_bug_is_not_retried():
    call = flaky(ValueError("bug"), "ok")
    with pytest.raises(ValueError):
        call_with_retry(call, sleep=lambda s: None)
    assert len(call.calls) == 1

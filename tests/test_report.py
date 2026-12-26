"""The report is what a person reads after a stress test."""

from tqa.report import render
from tqa.trace import keeps_content

ROW = {"case_id": "mail-1", "status": "ask_customer", "latency_ms": 4100, "input_tokens": 280,
       "output_tokens": 44, "input": "Hi ~~~ <script>x</script>",
       "output": {"questions": ["When?"], "model_answers": ['{"adults": 2}']}}  # fmt: skip


def test_each_run_shows_input_and_response():
    text = render([ROW])
    assert "1 runs: 1 ask_customer" in text
    assert "When?" in text and "adults" in text and "Verdict" in text


def test_an_email_cannot_break_out_of_its_code_block():
    assert "~~~~text\nHi ~~~" in render([ROW])


def test_content_is_off_unless_asked_for(monkeypatch):
    monkeypatch.delenv("TQA_TRACE_CONTENT", raising=False)
    assert not keeps_content()
    assert "not stored" in render([{**ROW, "input": None, "output": None}])

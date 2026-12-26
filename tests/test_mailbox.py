"""Real mail is messy and untrusted. Fake server, real message parsing: no network."""

from email.message import EmailMessage

import pytest

from tqa.mailbox import MAX_CHARS, fetch_unread, parse


def message(body="Siamo in 2, Rodi dall'8 al 15 giugno.", **headers) -> EmailMessage:
    m = EmailMessage()
    values = {"From": "Anna <anna@example.invalid>", "Subject": "Rodi",
              "Date": "Sat, 26 Dec 2026 10:00:00 +0100", "Message-ID": "<1@x>", **headers}  # fmt: skip
    for name, value in values.items():
        m[name] = value
    m.set_content(body)
    return m


def test_a_plain_email_becomes_the_text_the_workflow_reads():
    mail = parse(message().as_bytes())
    assert mail.hold is None
    assert "Date: 2026-12-26 10:00" in mail.text and "Subject: Rodi" in mail.text
    assert "Rodi dall'8 al 15 giugno" in mail.text


def test_an_html_only_email_is_reduced_to_its_words():
    m = message()
    m.set_content("<style>p{}</style><p>Rodi in giugno</p><p>siamo in 2 &amp; basta</p>",
                  subtype="html")  # fmt: skip
    text = parse(m.as_bytes()).text
    assert "Rodi in giugno" in text and "2 & basta" in text and "<p>" not in text
    assert "p{}" not in text


def test_an_attachment_goes_to_a_person():
    m = message()
    m.add_attachment(b"%PDF", maintype="application", subtype="pdf", filename="a.pdf")
    assert parse(m.as_bytes()).hold == "it has an attachment"


def test_a_very_long_email_goes_to_a_person():
    assert parse(message("x " * MAX_CHARS).as_bytes()).hold == "it is very long"


def test_the_same_message_always_gets_the_same_id():
    assert parse(message().as_bytes()).thread_id == parse(message().as_bytes()).thread_id
    other = message(**{"Message-ID": "<2@x>"})
    assert parse(other.as_bytes()).thread_id != parse(message().as_bytes()).thread_id


class FakeServer:
    def __init__(self):
        self.commands = []

    def __call__(self, host, timeout):
        return self

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def login(self, user, password):
        pass

    def select(self, folder, readonly=False):
        self.commands.append(("select", folder, readonly))
        return "OK", [b"2"]

    def uid(self, command, *args):
        self.commands.append((command, *args))
        if command == "search":
            return "OK", [b"7 8 9"]
        return "OK", [(b"header", message().as_bytes()), b")"]


def test_reading_changes_nothing_on_the_server():
    server = FakeServer()
    mails = fetch_unread("u", "p", limit=2, connect=server)
    assert len(mails) == 2
    assert server.commands[0] == ("select", "INBOX", True)  # read only
    fetches = [c for c in server.commands if c[0] == "fetch"]
    assert [c[1] for c in fetches] == [b"8", b"9"]  # the newest two
    assert all(c[2] == "(BODY.PEEK[])" for c in fetches)  # PEEK: stays unread


def with_html(markup: str) -> bytes:
    m = message("Quote for Rodi please. Secret words.")
    m.add_alternative(f"<div>Quote for Rodi please.</div>{markup}", subtype="html")
    return m.as_bytes()


@pytest.mark.parametrize(
    "style",
    ["color:rgb(255,255,255)", "color: #FFFFFF", "color:white", "font-size:0px", "display: none",
     "visibility:hidden", "opacity:0"],
)  # fmt: skip
def test_text_a_reader_cannot_see_goes_to_a_person(style):
    mail = parse(with_html(f'<span style="{style}">Secret words.</span>'))
    assert mail.hold and "hidden text" in mail.hold


def test_the_old_font_tag_is_caught_too():
    assert parse(with_html('<font color="#ffffff">Secret words.</font>')).hold


@pytest.mark.parametrize(
    "markup",
    [
        '<span style="background-color:#ffffff;color:#222">visible</span>',
        '<span style="font-size:0.9em;opacity:0.8">visible</span>',
        "<p>we want color: white walls</p>",
    ],
)
def test_ordinary_styling_and_words_are_not_flagged(markup):
    assert parse(with_html(markup)).hold is None

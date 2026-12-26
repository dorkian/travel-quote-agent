"""Read unread mail over IMAP and turn each message into the text the workflow reads.

Read only: the folder is opened read-only and messages are fetched with PEEK, so nothing is marked
as read, moved, deleted or sent. An app password still grants full account access, so use a
dedicated TEST account. A real deployment should use the Gmail API with a read-only scope.

Mail is untrusted input: anything we cannot read cleanly goes to a person, not to the model.
"""

import email
import hashlib
import html
import imaplib
import re
from dataclasses import dataclass
from email import policy
from email.message import EmailMessage

HOST = "imap.gmail.com"
MAX_CHARS = 8000  # a longer body is not a quote request, and would crowd out the instructions


# Styling that shows a reader nothing while software still reads the words
_HIDDEN = re.compile(
    r"(?<![-\w])color\s*:\s*(?:white\b|#fff(?:fff)?\b|rgb\(\s*255\s*,\s*255\s*,\s*255\s*\))"
    r"|<font[^>]+color\s*=\s*[\"']?(?:white\b|#fff)"
    r"|(?:font-size|opacity)\s*:\s*0(?![.\d])"
    r"|display\s*:\s*none|visibility\s*:\s*hidden",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class Mail:
    thread_id: str  # stable for the same message, so a run is never started twice
    subject: str
    text: str
    hold: str | None = None  # why a person must read it instead of the model


def _printable(value: str) -> str:
    """Headers are shown in a terminal: drop control characters."""
    return "".join(c for c in value if c.isprintable())


def _has_hidden_text(message: EmailMessage) -> bool:
    """Check the HTML copy even when we read the plain one: only HTML shows what was hidden."""
    part = message.get_body(preferencelist=("html",))
    if part is None:
        return False
    tags = re.findall(r"<[^>]+>", part.get_content())  # styling lives in tags, not in the words
    return any(_HIDDEN.search(tag) for tag in tags)


def _body(message: EmailMessage) -> str:
    part = message.get_body(preferencelist=("plain", "html"))
    if part is None:
        return ""
    content = part.get_content()
    if part.get_content_type() == "text/html":
        content = re.sub(r"(?is)<(script|style)\b.*?</\1>", " ", content)
        content = re.sub(r"(?i)<br\s*/?>|</(p|div|li|tr)>", "\n", content)
        content = html.unescape(re.sub(r"<[^>]+>", " ", content))
    return content.strip()


def parse(raw: bytes) -> Mail:
    message = email.message_from_bytes(raw, policy=policy.default)
    key = str(message["Message-ID"] or "").encode() or raw
    thread_id = "mail-" + hashlib.sha256(key).hexdigest()[:12]
    subject = _printable(str(message["Subject"] or ""))
    try:
        body = _body(message)
        hidden = _has_hidden_text(message)
    except (LookupError, ValueError):  # unknown charset or broken encoding
        return Mail(thread_id, subject, "", "the body cannot be decoded")
    header = message["Date"]
    sent = getattr(header, "datetime", None)
    date_line = f"Date: {sent:%Y-%m-%d %H:%M}\n" if sent else ""
    text = f"From: {message['From']}\n{date_line}Subject: {subject}\n\n{body}\n"
    if hidden:
        return Mail(thread_id, subject, text, "it has hidden text (possible injection)")
    if any(True for _ in message.iter_attachments()):
        return Mail(thread_id, subject, text, "it has an attachment")
    if not body:
        return Mail(thread_id, subject, text, "it has no readable text")
    if len(body) > MAX_CHARS:
        return Mail(thread_id, subject, text, "it is very long")
    return Mail(thread_id, subject, text)


def fetch_unread(user: str, password: str, limit: int = 50, connect=imaplib.IMAP4_SSL):
    """The newest `limit` unread messages of the inbox, without changing anything."""
    with connect(HOST, timeout=30) as conn:
        conn.login(user, password)
        status, _ = conn.select("INBOX", readonly=True)
        if status != "OK":
            raise RuntimeError("cannot open the inbox")
        _, found = conn.uid("search", None, "UNSEEN")
        mails = []
        for uid in found[0].split()[-limit:]:
            _, data = conn.uid("fetch", uid, "(BODY.PEEK[])")
            mails.append(parse(data[0][1]))
    return mails

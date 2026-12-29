"""Sends emails through Resend's API or your own Gmail (SMTP with an app password)."""

import base64
import hashlib
import re
import smtplib
import ssl
from email.message import EmailMessage
from email.utils import formataddr

import httpx

from app.core.config import Settings

EMAIL = re.compile(r"^[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}$")


class Unconfirmed(Exception):
    """The connection broke while sending: the email may or may not have gone out."""


class EmailNotConfigured(Exception):
    pass


def build_message(s: Settings, to: str, subject: str, body: str, pdf: bytes, filename: str, reply_to: str = "") -> EmailMessage:
    if not EMAIL.match(to):
        raise ValueError(f"not a valid email address: {to!r}")
    msg = EmailMessage()
    msg["From"] = formataddr((s.sender_name, s.from_address))
    msg["To"] = to
    msg["Subject"] = " ".join(subject.split())
    msg["Reply-To"] = reply_to if EMAIL.match(reply_to) else s.from_address
    msg.set_content(body)
    msg.add_attachment(pdf, maintype="application", subtype="pdf", filename=filename)
    return msg


def build_text_message(s: Settings, to: str, subject: str, body: str) -> EmailMessage:
    """A plain email without attachments (the daily digest to yourself)."""
    if not EMAIL.match(to or ""):
        raise ValueError(f"not a valid email address: {to!r}")
    msg = EmailMessage()
    msg["From"] = formataddr(("ApplyPilot", s.from_address))
    msg["To"] = to
    msg["Subject"] = subject
    msg.set_content(body)
    return msg


def _send_resend(s: Settings, msg: EmailMessage, client: httpx.Client | None = None) -> None:
    body = msg.get_body(("plain",)).get_content()
    data = {"from": str(msg["From"]), "to": [str(msg["To"])], "subject": str(msg["Subject"]), "text": body}
    if msg["Reply-To"]:
        data["reply_to"] = str(msg["Reply-To"])
    files = [{"filename": a.get_filename(), "content": base64.b64encode(a.get_content()).decode()} for a in msg.iter_attachments()]
    if files:
        data["attachments"] = files
    # The same email has the same key, so Resend delivers it once even if this request is ever repeated.
    key = hashlib.sha256("\n".join([data["from"], data["to"][0], data["subject"], body]).encode()).hexdigest()
    try:
        r = (client or httpx).post("https://api.resend.com/emails", json=data, timeout=20,
                                   headers={"Authorization": f"Bearer {s.resend_api_key}", "Idempotency-Key": key})
    except (httpx.ConnectError, httpx.ConnectTimeout) as e:
        raise ConnectionError("could not reach Resend") from e  # nothing was handed over
    except httpx.HTTPError as e:
        raise Unconfirmed(f"the connection to Resend broke while sending ({type(e).__name__})") from e
    if r.status_code >= 500 or r.status_code == 409:  # 409: this email was already handed over earlier
        raise Unconfirmed(f"Resend did not confirm the email (HTTP {r.status_code})")
    if r.status_code >= 400:
        try:
            why = str(r.json().get("message") or "")
        except ValueError:
            why = ""
        raise RuntimeError(f"Resend refused the email: {why or f'HTTP {r.status_code}'}")


def send(s: Settings, msg: EmailMessage) -> None:
    if not s.can_notify:
        raise EmailNotConfigured(s.email_help)
    if s.resend_api_key:
        return _send_resend(s, msg)
    smtp = smtplib.SMTP_SSL(s.smtp_host, s.smtp_port, context=ssl.create_default_context(), timeout=20)
    try:
        smtp.login(s.smtp_user, s.smtp_password)
        try:
            smtp.send_message(msg)
        except (OSError, smtplib.SMTPServerDisconnected) as e:
            if isinstance(e, smtplib.SMTPException) and not isinstance(e, smtplib.SMTPServerDisconnected):
                raise  # the server answered with a refusal: definitely not sent
            raise Unconfirmed(f"the connection to Gmail broke while sending ({type(e).__name__})") from e
    finally:
        smtp.close()

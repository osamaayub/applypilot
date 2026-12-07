"""Sends an application email from your own Gmail (SMTP with an app password), resume PDF attached."""

import re
import smtplib
import ssl
from email.message import EmailMessage

from app.core.config import Settings

EMAIL = re.compile(r"^[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}$")


class EmailNotConfigured(Exception):
    pass


def build_message(s: Settings, to: str, subject: str, body: str, pdf: bytes, filename: str) -> EmailMessage:
    if not EMAIL.match(to):
        raise ValueError(f"not a valid email address: {to!r}")
    msg = EmailMessage()
    msg["From"] = f"{s.sender_name} <{s.smtp_user}>"
    msg["To"] = to
    msg["Subject"] = subject
    msg["Reply-To"] = s.smtp_user or ""
    msg.set_content(body)
    msg.add_attachment(pdf, maintype="application", subtype="pdf", filename=filename)
    return msg


def build_text_message(s: Settings, to: str, subject: str, body: str) -> EmailMessage:
    """A plain email without attachments (the daily digest to yourself)."""
    if not EMAIL.match(to or ""):
        raise ValueError(f"not a valid email address: {to!r}")
    msg = EmailMessage()
    msg["From"] = f"ApplyPilot <{s.smtp_user}>"
    msg["To"] = to
    msg["Subject"] = subject
    msg.set_content(body)
    return msg


def send(s: Settings, msg: EmailMessage) -> None:
    if not s.email_ready:
        raise EmailNotConfigured("SMTP_USER and SMTP_PASSWORD are not set, so the agent cannot send email")
    with smtplib.SMTP_SSL(s.smtp_host, s.smtp_port, context=ssl.create_default_context(), timeout=20) as smtp:
        smtp.login(s.smtp_user, s.smtp_password)
        smtp.send_message(msg)

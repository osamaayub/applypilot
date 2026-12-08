"""Shared helpers for job sources: ids, HTML to text, finding an application email, dates, HTTP."""

import hashlib
import html
import re
from datetime import datetime, timezone

import httpx

UA = {"User-Agent": "ApplyPilot/1.0 (personal job search agent; github.com/osamaayub/applypilot)"}
TIMEOUT = httpx.Timeout(12.0, connect=6.0)
EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")


def job_id(source: str, external: str) -> str:
    return hashlib.sha1(f"{source}:{external}".encode()).hexdigest()[:16]


def to_text(raw: str | None) -> str:
    """HTML (sometimes escaped twice) to readable plain text."""
    t = html.unescape(html.unescape(raw or ""))
    t = re.sub(r"<(br|/p|/li|/h\d|/div)[^>]*>", "\n", t, flags=re.I)
    t = re.sub(r"<li[^>]*>", "- ", t, flags=re.I)
    t = re.sub(r"<[^>]+>", "", t)
    t = re.sub(r"[ \t]+", " ", t)
    return re.sub(r"\n\s*\n+", "\n\n", t).strip()


# Mailboxes that exist to receive applications. An address like this counts even without "send your CV" next to it.
HIRING_BOXES = ("careers", "career", "jobs", "job", "hr", "hiring", "recruit", "recruiting", "recruitment", "recruiter", "talent",
                "apply", "applications", "people", "work", "join", "joinus", "cv", "resume", "resumes")
NOT_HIRING = ("noreply", "no-reply", "donotreply", "support", "privacy", "abuse", "security", "legal", "billing", "sales",
              "press", "media", "accessibility", "unsubscribe", "example")
NOT_FOR_APPLYING = ("accommodation", "disabilit", "privacy", "data protection", "gdpr", "fraud", "scam", "unsubscribe",
                    "if you have questions", "for questions", "report ")
_OBFUSCATED = re.compile(r"([A-Za-z0-9._%+-]+)\s*[\[(]\s*at\s*[\])]\s*([A-Za-z0-9-]+(?:\s*[\[(]\s*dot\s*[\])]\s*[A-Za-z0-9-]+)+)", re.I)


def _deobfuscate(text: str) -> str:
    """name [at] company [dot] com -> name@company.com"""
    return _OBFUSCATED.sub(lambda m: m.group(1) + "@" + re.sub(r"\s*[\[(]\s*dot\s*[\])]\s*", ".", m.group(2), flags=re.I), text)


def is_hiring_box(addr: str) -> bool:
    local = addr.split("@")[0].lower()
    return any(local == b or local.startswith(b + ".") or local.startswith(b + "-") or local.startswith(b + "_") or local == b + "s"
               for b in HIRING_BOXES)


def apply_email(text: str) -> str:
    """An address the posting asks you to send a CV to, if there is one."""
    text = _deobfuscate(text)
    for m in EMAIL.finditer(text):
        around = text[max(0, m.start() - 160): m.end() + 40].lower()
        addr = m.group(0).rstrip(".")
        if any(b in addr.lower() for b in NOT_HIRING):
            continue
        # "If you need an accommodation ... contact careers@..." is not where applications go
        if any(w in around for w in NOT_FOR_APPLYING):
            continue
        asked = any(w in around for w in ("send", "apply", " cv", "resume", "résumé", "application", "email us", "e-mail us", "reach out"))
        if asked or is_hiring_box(addr):
            return addr
    return ""


def parse_date(value) -> datetime | None:
    try:
        if value is None or value == "":
            return None
        if isinstance(value, (int, float)):
            return datetime.fromtimestamp(value / 1000 if value > 10**11 else value, tz=timezone.utc)
        return datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except (ValueError, OSError):
        try:
            from email.utils import parsedate_to_datetime

            return parsedate_to_datetime(str(value))
        except (TypeError, ValueError):
            return None


def get(client: httpx.Client, url: str, **kw):
    r = client.get(url, headers=UA, timeout=TIMEOUT, follow_redirects=True, **kw)
    r.raise_for_status()
    return r

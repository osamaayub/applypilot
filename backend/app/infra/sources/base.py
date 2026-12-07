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


def apply_email(text: str) -> str:
    """An address the posting asks you to send a CV to, if there is one."""
    for m in EMAIL.finditer(text):
        around = text[max(0, m.start() - 160): m.end() + 40].lower()
        addr = m.group(0).rstrip(".")
        if any(w in around for w in ("send", "apply", " cv", "resume", "résumé", "application")) and not addr.lower().startswith(("noreply", "no-reply")):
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

"""Find a company's published hiring email (careers@, jobs@, hr@ ...) on its own website.

Used for good matches whose posting has no email. Only the company's own domain is read, at most a few
pages, and only addresses on that domain that are clearly hiring mailboxes are accepted."""

import logging
import re
from urllib.parse import urlparse

import httpx

from app.infra.sources.base import EMAIL, NOT_HIRING, UA, _deobfuscate, is_hiring_box, to_text

log = logging.getLogger("applypilot.careers")

# Job boards and ATS hosts: their domain is not the employer's.
NOT_EMPLOYER = ("remoteok", "remotive", "arbeitnow", "weworkremotely", "himalayas", "jobicy", "greenhouse", "lever.co", "ashbyhq",
                "workable", "linkedin", "indeed", "upwork", "glassdoor", "wellfound", "angel.co", "rozee", "bayt", "smartrecruiters",
                "bamboohr", "breezy", "recruitee", "teamtailor", "personio", "jobvite", "icims", "myworkdayjobs", "google.com", "forms.gle")
PAGES = ("/careers", "/jobs", "/join-us", "/contact", "")


def employer_domain(*urls: str) -> str:
    for u in urls:
        host = (urlparse(u if "://" in u else f"https://{u}").hostname or "").lower() if u else ""
        if host and not any(b in host for b in NOT_EMPLOYER):
            parts = host.split(".")
            return ".".join(parts[-3:] if len(parts) > 2 and len(parts[-2]) <= 3 else parts[-2:])  # acme.com.pk, acme.co.uk
    return ""


def pick(text: str, domain: str) -> str:
    """The best hiring mailbox on the employer's own domain found in the text, or ''."""
    found = []
    for m in EMAIL.finditer(_deobfuscate(text)):
        addr = m.group(0).rstrip(".").lower()
        host = addr.split("@")[1]
        if (host == domain or host.endswith("." + domain)) and is_hiring_box(addr) and not any(b in addr for b in NOT_HIRING):
            found.append(addr)
    order = ("careers", "jobs", "hr", "hiring", "recruit", "talent", "apply")
    found.sort(key=lambda a: next((i for i, w in enumerate(order) if a.startswith(w)), len(order)))
    return found[0] if found else ""


def find_hiring_email(client: httpx.Client, domain: str, budget_pages: int = 4) -> str:
    if not domain:
        return ""
    for path in PAGES[:budget_pages]:
        try:
            r = client.get(f"https://{domain}{path}", headers=UA, timeout=httpx.Timeout(6.0, connect=4.0), follow_redirects=True)
        except httpx.HTTPError:
            continue
        if r.status_code != 200 or "html" not in r.headers.get("content-type", ""):
            continue
        # mailto: links first (they are the intended contact), then visible text
        mailtos = " ".join(re.findall(r'mailto:([^"\'?>\s]+)', r.text))
        if addr := pick(mailtos + " " + to_text(r.text[:300_000]), domain):
            return addr
    return ""


def homepage_text(client: httpx.Client, website: str, limit: int = 4000) -> str:
    """Readable text of a company's homepage, for open applications."""
    if not website:
        return ""
    url = website if "://" in website else f"https://{website}"
    try:
        r = client.get(url, headers=UA, timeout=httpx.Timeout(8.0, connect=4.0), follow_redirects=True)
        if r.status_code == 200 and "html" in r.headers.get("content-type", ""):
            body = re.sub(r"(?is)<(script|style|noscript|svg)[^>]*>.*?</\1>", " ", r.text[:400_000])
            return to_text(body)[:limit]
    except httpx.HTTPError as e:
        log.info("could not read %s: %s", url, e)
    return ""

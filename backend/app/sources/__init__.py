"""Job sources. Each fetcher reads a public, documented feed and returns normalized Jobs.

LinkedIn, Indeed and Upwork are not here on purpose: their terms forbid automated reading, so those jobs
come in through POST /api/jobs/import (paste the link and the text)."""

import hashlib
import html
import logging
import re
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from xml.etree import ElementTree

import httpx

from app.models import Job, Preferences

log = logging.getLogger("applypilot.sources")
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


def _dt(value) -> datetime | None:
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


def _get(client: httpx.Client, url: str, **kw):
    r = client.get(url, headers=UA, timeout=TIMEOUT, follow_redirects=True, **kw)
    r.raise_for_status()
    return r


def remoteok(client: httpx.Client) -> list[Job]:
    data = _get(client, "https://remoteok.com/api").json()
    jobs = []
    for j in data[1:]:  # item 0 is the legal notice
        desc = to_text(j.get("description"))
        jobs.append(Job(id=job_id("remoteok", str(j.get("id"))), source="RemoteOK", title=j.get("position") or "", company=j.get("company") or "",
                        location=j.get("location") or "Remote", remote=True, url=j.get("url") or "", apply_url=j.get("apply_url") or j.get("url") or "",
                        apply_email=apply_email(desc), description=desc + ("\nTags: " + ", ".join(j.get("tags") or []) if j.get("tags") else ""),
                        posted_at=_dt(j.get("date"))))
    return jobs


def remotive(client: httpx.Client) -> list[Job]:
    data = _get(client, "https://remotive.com/api/remote-jobs", params={"category": "software-dev", "limit": 200}).json()
    jobs = []
    for j in data.get("jobs", []):
        desc = to_text(j.get("description"))
        jobs.append(Job(id=job_id("remotive", str(j["id"])), source="Remotive", title=j.get("title") or "", company=j.get("company_name") or "",
                        location=j.get("candidate_required_location") or "Remote", remote=True, url=j.get("url") or "", apply_url=j.get("url") or "",
                        apply_email=apply_email(desc), description=desc, posted_at=_dt(j.get("publication_date"))))
    return jobs


def arbeitnow(client: httpx.Client) -> list[Job]:
    data = _get(client, "https://www.arbeitnow.com/api/job-board-api").json()
    jobs = []
    for j in data.get("data", []):
        desc = to_text(j.get("description"))
        jobs.append(Job(id=job_id("arbeitnow", j.get("slug") or j.get("url")), source="Arbeitnow", title=j.get("title") or "", company=j.get("company_name") or "",
                        location=j.get("location") or "", remote=bool(j.get("remote")), url=j.get("url") or "", apply_url=j.get("url") or "",
                        apply_email=apply_email(desc), description=desc, posted_at=_dt(j.get("created_at"))))
    return jobs


WWR_FEEDS = [
    "https://weworkremotely.com/categories/remote-full-stack-programming-jobs.rss",
    "https://weworkremotely.com/categories/remote-front-end-programming-jobs.rss",
    "https://weworkremotely.com/categories/remote-back-end-programming-jobs.rss",
]


def weworkremotely(client: httpx.Client) -> list[Job]:
    jobs, seen = [], set()  # a job can be listed in several category feeds
    for feed in WWR_FEEDS:
        root = ElementTree.fromstring(_get(client, feed).content)
        for item in root.iter("item"):
            title = item.findtext("title") or ""
            company, _, role = title.partition(": ")
            desc = to_text(item.findtext("description"))
            link = item.findtext("link") or ""
            if link in seen:
                continue
            seen.add(link)
            jobs.append(Job(id=job_id("wwr", link), source="We Work Remotely", title=role or title, company=company if role else "",
                            location=item.findtext("region") or "Remote", remote=True, url=link, apply_url=link,
                            apply_email=apply_email(desc), description=desc, posted_at=_dt(item.findtext("pubDate"))))
    return jobs


def greenhouse(client: httpx.Client, token: str) -> list[Job]:
    data = _get(client, f"https://boards-api.greenhouse.io/v1/boards/{token}/jobs", params={"content": "true"}).json()
    jobs = []
    for j in data.get("jobs", []):
        loc = (j.get("location") or {}).get("name", "")
        desc = to_text(j.get("content"))
        jobs.append(Job(id=job_id("greenhouse", f"{token}:{j['id']}"), source=f"Greenhouse ({token})", title=j.get("title") or "", company=token,
                        location=loc, remote="remote" in loc.lower(), url=j.get("absolute_url") or "", apply_url=j.get("absolute_url") or "",
                        apply_email=apply_email(desc), description=desc, posted_at=_dt(j.get("updated_at"))))
    return jobs


def lever(client: httpx.Client, company: str) -> list[Job]:
    data = _get(client, f"https://api.lever.co/v0/postings/{company}", params={"mode": "json"}).json()
    jobs = []
    for j in data:
        cats = j.get("categories") or {}
        lists = "\n".join(f"{x.get('text', '')}\n{to_text(x.get('content'))}" for x in j.get("lists") or [])
        desc = (j.get("descriptionPlain") or "") + "\n" + lists
        jobs.append(Job(id=job_id("lever", f"{company}:{j['id']}"), source=f"Lever ({company})", title=j.get("text") or "", company=company,
                        location=cats.get("location") or "", remote=(j.get("workplaceType") == "remote"), url=j.get("hostedUrl") or "",
                        apply_url=j.get("applyUrl") or j.get("hostedUrl") or "", apply_email=apply_email(desc), description=desc.strip(),
                        posted_at=_dt(j.get("createdAt"))))
    return jobs


def ashby(client: httpx.Client, org: str) -> list[Job]:
    data = _get(client, f"https://api.ashbyhq.com/posting-api/job-board/{org}").json()
    jobs = []
    for j in data.get("jobs", []):
        desc = j.get("descriptionPlain") or to_text(j.get("descriptionHtml"))
        jobs.append(Job(id=job_id("ashby", f"{org}:{j['id']}"), source=f"Ashby ({org})", title=j.get("title") or "", company=org,
                        location=j.get("location") or "", remote=bool(j.get("isRemote")), url=j.get("jobUrl") or "",
                        apply_url=j.get("applyUrl") or j.get("jobUrl") or "", apply_email=apply_email(desc), description=desc,
                        posted_at=_dt(j.get("publishedAt"))))
    return jobs


def fetch_all(prefs: Preferences, client: httpx.Client | None = None) -> tuple[list[Job], dict[str, str]]:
    """All sources in parallel. One broken source never stops the others; its error is reported."""
    own = client is None
    client = client or httpx.Client()
    tasks: dict[str, Callable[[], list[Job]]] = {
        "RemoteOK": lambda: remoteok(client),
        "Remotive": lambda: remotive(client),
        "Arbeitnow": lambda: arbeitnow(client),
        "We Work Remotely": lambda: weworkremotely(client),
    }
    for t in prefs.companies_greenhouse:
        tasks[f"Greenhouse ({t})"] = lambda t=t: greenhouse(client, t)
    for t in prefs.companies_lever:
        tasks[f"Lever ({t})"] = lambda t=t: lever(client, t)
    for t in prefs.companies_ashby:
        tasks[f"Ashby ({t})"] = lambda t=t: ashby(client, t)
    jobs: list[Job] = []
    report: dict[str, str] = {}
    try:
        with ThreadPoolExecutor(max_workers=8) as ex:
            futures = {name: ex.submit(fn) for name, fn in tasks.items()}
            for name, fut in futures.items():
                try:
                    got = fut.result(timeout=25)
                    jobs += got
                    report[name] = f"{len(got)} jobs"
                except Exception as e:  # noqa: BLE001 - report and carry on
                    log.warning("source %s failed: %s", name, e)
                    report[name] = f"error: {type(e).__name__}"
    finally:
        if own:
            client.close()
    return jobs, report

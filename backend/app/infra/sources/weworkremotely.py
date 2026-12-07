"""We Work Remotely RSS feeds (full-stack, front-end, back-end)."""

from xml.etree import ElementTree

import httpx

from app.domain.models import Job
from app.infra.sources.base import apply_email, get, job_id, parse_date, to_text


FEEDS = [
    "https://weworkremotely.com/categories/remote-full-stack-programming-jobs.rss",
    "https://weworkremotely.com/categories/remote-front-end-programming-jobs.rss",
    "https://weworkremotely.com/categories/remote-back-end-programming-jobs.rss",
]


def fetch(client: httpx.Client) -> list[Job]:
    jobs, seen = [], set()  # a job can be listed in several category feeds
    for feed in FEEDS:
        root = ElementTree.fromstring(get(client, feed).content)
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
                            apply_email=apply_email(desc), description=desc, posted_at=parse_date(item.findtext("pubDate"))))
    return jobs

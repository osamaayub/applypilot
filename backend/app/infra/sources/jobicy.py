"""Jobicy public remote-jobs API (free, no key; polled once a day as they ask)."""

import httpx

from app.domain.models import Job
from app.infra.sources.base import apply_email, get, job_id, parse_date, to_text


def fetch(client: httpx.Client) -> list[Job]:
    data = get(client, "https://jobicy.com/api/v2/remote-jobs", params={"count": 100, "industry": "engineering"}).json()
    jobs = []
    for j in data.get("jobs", []):
        desc = to_text(j.get("jobDescription") or j.get("jobExcerpt"))
        url = j.get("url") or ""
        jobs.append(Job(id=job_id("jobicy", str(j.get("id") or url)), source="Jobicy", title=j.get("jobTitle") or "", company=j.get("companyName") or "",
                        location=" ".join(str(j.get("jobGeo") or "Anywhere").split()), remote=True, url=url, apply_url=url,
                        apply_email=apply_email(desc), description=desc, posted_at=parse_date(j.get("pubDate"))))
    return jobs

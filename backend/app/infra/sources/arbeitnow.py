"""Arbeitnow public job board API."""

import httpx

from app.domain.models import Job
from app.infra.sources.base import apply_email, get, job_id, parse_date, to_text


def fetch(client: httpx.Client) -> list[Job]:
    data = get(client, "https://www.arbeitnow.com/api/job-board-api").json()
    jobs = []
    for j in data.get("data", []):
        desc = to_text(j.get("description"))
        jobs.append(Job(id=job_id("arbeitnow", j.get("slug") or j.get("url")), source="Arbeitnow", title=j.get("title") or "", company=j.get("company_name") or "",
                        location=j.get("location") or "", remote=bool(j.get("remote")), url=j.get("url") or "", apply_url=j.get("url") or "",
                        apply_email=apply_email(desc), description=desc, posted_at=parse_date(j.get("created_at"))))
    return jobs

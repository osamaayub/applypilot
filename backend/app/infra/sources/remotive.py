"""Remotive public API, software-development category."""

import httpx

from app.domain.models import Job
from app.infra.sources.base import apply_email, get, job_id, parse_date, to_text


def fetch(client: httpx.Client) -> list[Job]:
    data = get(client, "https://remotive.com/api/remote-jobs", params={"category": "software-dev", "limit": 200}).json()
    jobs = []
    for j in data.get("jobs", []):
        desc = to_text(j.get("description"))
        jobs.append(Job(id=job_id("remotive", str(j["id"])), source="Remotive", title=j.get("title") or "", company=j.get("company_name") or "",
                        location=j.get("candidate_required_location") or "Remote", remote=True, url=j.get("url") or "", apply_url=j.get("url") or "",
                        apply_email=apply_email(desc), description=desc, posted_at=parse_date(j.get("publication_date"))))
    return jobs

"""Himalayas public jobs API (free, no key; they ask for a link back, which the job URL gives).
We use the search endpoint with worldwide=true, so every result is open to someone in Pakistan."""

import httpx

from app.domain.models import Job
from app.infra.sources.base import apply_email, get, job_id, parse_date, to_text

QUERIES = ("react", "next.js", "node.js", "full stack", "frontend", "javascript")


def fetch(client: httpx.Client) -> list[Job]:
    jobs, seen = [], set()
    for q in QUERIES:
        data = get(client, "https://himalayas.app/jobs/api/search", params={"q": q, "worldwide": "true", "limit": 20}).json()
        for j in data.get("jobs", []):
            guid = j.get("guid") or j.get("applicationLink") or ""
            if not guid or guid in seen:
                continue
            seen.add(guid)
            desc = to_text(j.get("description") or j.get("excerpt"))
            where = ", ".join(j.get("locationRestrictions") or []) or "Worldwide"
            jobs.append(Job(id=job_id("himalayas", guid), source="Himalayas", title=j.get("title") or "", company=j.get("companyName") or "",
                            location=where, remote=True, url=guid, apply_url=j.get("applicationLink") or guid,
                            apply_email=apply_email(desc), description=desc, posted_at=parse_date(j.get("pubDate"))))
    return jobs

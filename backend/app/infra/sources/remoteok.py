"""RemoteOK public API (https://remoteok.com/api)."""

import httpx

from app.domain.models import Job
from app.infra.sources.base import apply_email, get, job_id, parse_date, to_text


def fetch(client: httpx.Client) -> list[Job]:
    data = get(client, "https://remoteok.com/api").json()
    jobs = []
    for j in data[1:]:  # item 0 is the legal notice
        desc = to_text(j.get("description"))
        jobs.append(Job(id=job_id("remoteok", str(j.get("id"))), source="RemoteOK", title=j.get("position") or "", company=j.get("company") or "",
                        location=j.get("location") or "Remote", remote=True, url=j.get("url") or "", apply_url=j.get("apply_url") or j.get("url") or "",
                        apply_email=apply_email(desc), description=desc + ("\nTags: " + ", ".join(j.get("tags") or []) if j.get("tags") else ""),
                        posted_at=parse_date(j.get("date"))))
    return jobs

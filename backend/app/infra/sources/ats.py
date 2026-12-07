"""Company job boards on Greenhouse, Lever and Ashby (public posting APIs, read-only)."""

import httpx

from app.domain.models import Job
from app.infra.sources.base import apply_email, get, job_id, parse_date, to_text


def greenhouse(client: httpx.Client, token: str) -> list[Job]:
    data = get(client, f"https://boards-api.greenhouse.io/v1/boards/{token}/jobs", params={"content": "true"}).json()
    jobs = []
    for j in data.get("jobs", []):
        loc = (j.get("location") or {}).get("name", "")
        desc = to_text(j.get("content"))
        jobs.append(Job(id=job_id("greenhouse", f"{token}:{j['id']}"), source=f"Greenhouse ({token})", title=j.get("title") or "", company=token,
                        location=loc, remote="remote" in loc.lower(), url=j.get("absolute_url") or "", apply_url=j.get("absolute_url") or "",
                        apply_email=apply_email(desc), description=desc, posted_at=parse_date(j.get("updated_at"))))
    return jobs


def lever(client: httpx.Client, company: str) -> list[Job]:
    data = get(client, f"https://api.lever.co/v0/postings/{company}", params={"mode": "json"}).json()
    jobs = []
    for j in data:
        cats = j.get("categories") or {}
        lists = "\n".join(f"{x.get('text', '')}\n{to_text(x.get('content'))}" for x in j.get("lists") or [])
        desc = (j.get("descriptionPlain") or "") + "\n" + lists
        jobs.append(Job(id=job_id("lever", f"{company}:{j['id']}"), source=f"Lever ({company})", title=j.get("text") or "", company=company,
                        location=cats.get("location") or "", remote=(j.get("workplaceType") == "remote"), url=j.get("hostedUrl") or "",
                        apply_url=j.get("applyUrl") or j.get("hostedUrl") or "", apply_email=apply_email(desc), description=desc.strip(),
                        posted_at=parse_date(j.get("createdAt"))))
    return jobs


def ashby(client: httpx.Client, org: str) -> list[Job]:
    data = get(client, f"https://api.ashbyhq.com/posting-api/job-board/{org}").json()
    jobs = []
    for j in data.get("jobs", []):
        desc = j.get("descriptionPlain") or to_text(j.get("descriptionHtml"))
        jobs.append(Job(id=job_id("ashby", f"{org}:{j['id']}"), source=f"Ashby ({org})", title=j.get("title") or "", company=org,
                        location=j.get("location") or "", remote=bool(j.get("isRemote")), url=j.get("jobUrl") or "",
                        apply_url=j.get("applyUrl") or j.get("jobUrl") or "", apply_email=apply_email(desc), description=desc,
                        posted_at=parse_date(j.get("publishedAt"))))
    return jobs

"""Cheap, deterministic filtering before any AI call: is the job in Islamabad or open to someone in Pakistan,
is it the right kind of role, and how much of the resume's stack does it mention?"""

import re

from app.domain.honesty import _tech_in, resume_tech
from app.domain.models import Job, Preferences, Resume

OK_REGIONS = ("pakistan", "islamabad", "rawalpindi", "anywhere", "worldwide", "global", "asia", "apac", "emea",
              "south asia", "middle east", "gmt+5", "utc+5", "pkt")
# A remote job that names any of these (and none of OK_REGIONS) is not open to someone in Pakistan.
RESTRICTED = ("us only", "usa only", "u.s. only", "united states", "usa", "us-based", "u.s.", "north america", "canada",
              "united kingdom", "uk only", "uk-based", "europe", "eu only", "european union", "germany", "france", "spain",
              "netherlands", "poland", "portugal", "ireland", "italy", "sweden", "switzerland", "austria", "belgium",
              "latam", "latin america", "brazil", "mexico", "argentina", "colombia", "australia", "new zealand",
              "india only", "philippines", "japan", "singapore only", "americas", "cet", "est", "pst")


def _has(text: str, words: tuple[str, ...] | list[str]) -> bool:
    return any(re.search(r"(?<![a-z])" + re.escape(w) + r"(?![a-z])", text) for w in words)


def location_ok(job: Job, prefs: Preferences) -> bool:
    loc = job.location.lower().strip()
    head = (job.title + " " + job.description[:600]).lower()
    if _has(loc, prefs.locations) or _has(loc, ("pakistan",)):
        return True
    if not (job.remote and prefs.remote):
        return False
    if loc in ("", "remote", "remote job", "anywhere", "worldwide", "global"):
        # no region in the location field: still reject if the opening lines restrict it
        return not (_has(head, RESTRICTED) and not _has(head, OK_REGIONS))
    if _has(loc, OK_REGIONS):
        return True
    return not _has(loc, RESTRICTED)


def role_ok(job: Job, prefs: Preferences) -> bool:
    title = job.title.lower()
    if _has(title, prefs.exclude) or _has(job.description[:1500].lower(), [e for e in prefs.exclude if "years" in e or "citizen" in e or "clearance" in e]):
        return False
    return any(t in title for t in prefs.titles)


def quick_score(job: Job, resume: Resume) -> int:
    """0-100: share of the job's technologies that the resume has, plus a bonus for a matching title."""
    mine = resume_tech(resume)
    theirs = _tech_in(job.title + " " + job.description)
    if not theirs:
        overlap = 0.4  # no stack named: neither good nor bad
    else:
        overlap = len(theirs & mine) / len(theirs)
    title_bonus = 0.15 if any(w in job.title.lower() for w in ("react", "next", "node", "full", "mern", "frontend", "front-end", "javascript", "typescript")) else 0
    return min(100, round(100 * (overlap * 0.85 + title_bonus)))


def select(jobs: list[Job], prefs: Preferences, resume: Resume) -> list[Job]:
    seen: set[str] = set()
    out = []
    for j in jobs:
        key = f"{j.company.lower().strip()}|{j.title.lower().strip()}"
        if not j.url or j.id in seen or key in seen:
            continue
        seen |= {j.id, key}
        if location_ok(j, prefs) and role_ok(j, prefs):
            out.append(j.model_copy(update={"quick_score": quick_score(j, resume)}))
    return sorted(out, key=lambda j: j.quick_score, reverse=True)

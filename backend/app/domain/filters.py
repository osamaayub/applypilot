"""Cheap, deterministic filtering before any AI call: is the job in Islamabad or open to someone in Pakistan,
is it the right kind of role, and how much of the resume's stack does it mention?"""

import re
from datetime import datetime, timedelta, timezone

from app.domain.honesty import _tech_in, resume_tech
from app.domain.models import Job, Preferences, Resume

OPEN_TO_ALL = ("anywhere", "worldwide", "global", "globally", "international")
MY_REGIONS = ("pakistan", "islamabad", "rawalpindi", "asia", "apac", "emea", "south asia", "middle east", "gmt+5", "utc+5", "pkt")
OK_REGIONS = MY_REGIONS + OPEN_TO_ALL
# A remote job that names any of these (and none of OK_REGIONS) is not open to someone in Pakistan.
RESTRICTED = ("us only", "usa only", "u.s. only", "united states", "usa", "us-based", "u.s.", "north america", "canada",
              "united kingdom", "uk only", "uk-based", "europe", "eu only", "european union", "germany", "france", "spain",
              "netherlands", "poland", "portugal", "ireland", "italy", "sweden", "switzerland", "austria", "belgium",
              "latam", "latin america", "brazil", "mexico", "argentina", "colombia", "australia", "new zealand",
              "india only", "philippines", "japan", "singapore only", "americas", "cet", "est", "pst")

# Words in a location field that say how you work, not where.
_NOT_A_PLACE = re.compile(r"\b(?:100%|fully|full|remote(?:ly)?|job|jobs|work|working|from|home|wfh|first|friendly|only|position|ok|time|flexible)\b|[^a-z]")
# "US only", "must be based in the UK", "authorized to work in the United States": final, even if the text also says "global".
_PLACE = (r"(?:US|U\.S\.A?\.?|USA|UK|EU|(?i:united states|united kingdom|european union|europe|canada|north america|america|latin america|latam|"
          r"australia|new zealand|india|germany|france|spain|netherlands|poland|portugal|ireland|brazil|mexico|argentina|colombia|philippines|japan))")
_ONLY_THERE = re.compile(
    _PLACE + r"(?:[ -](?i:based|residents?|citizens?|candidates?|applicants?))*[ -](?i:only)\b"
    r"|(?i:must|need to|required to|have to)\s+(?i:be\s+)?(?i:currently\s+|physically\s+)?(?i:based|located|resid(?:e|ing)|liv(?:e|ing))\s+(?i:in|within)\s+(?i:the\s+)?" + _PLACE +
    r"|(?i:authori[sz]ed|eligible|legally able|right)\s+(?i:to work)\s+(?i:in|within)\s+(?i:the\s+)?" + _PLACE)


def _has(text: str, words: tuple[str, ...] | list[str]) -> bool:
    """Whole-word match against lower-cased text; the words may be typed in any case."""
    return any(re.search(r"(?<![a-z])" + re.escape(w.strip().lower()) + r"(?![a-z])", text) for w in words if w.strip())


def _closed_to_me(text: str) -> bool:
    """The text limits applicants to another region, and doesn't name mine right after it ("Europe or Asia")."""
    return any(not _has(text[m.start(): m.end() + 60].lower(), MY_REGIONS) for m in _ONLY_THERE.finditer(text))


def job_key(company: str, title: str) -> str:
    """The same role at the same company, whichever board it came from. Empty when the company is unknown."""
    c = re.sub(r"[^a-z0-9]+", " ", re.sub(r"\b(?:inc|llc|ltd|limited|gmbh|corp|pvt|private)\b\.?", " ", company.lower())).strip()
    t = re.sub(r"[^a-z0-9+#]+", " ", title.lower()).strip()
    return f"{c}|{t}" if c and t else ""


def is_stale(job: Job, prefs: Preferences) -> bool:
    seen = job.posted_at or job.created_at
    if not seen:
        return False
    if seen.tzinfo is None:
        seen = seen.replace(tzinfo=timezone.utc)
    return datetime.now(timezone.utc) - seen > timedelta(days=prefs.max_job_age_days)


def location_ok(job: Job, prefs: Preferences) -> bool:
    loc = job.location.lower().strip()
    head = (job.title + " " + job.description[:600]).lower()
    if _has(loc, prefs.locations) or _has(loc, ("pakistan",)):
        return True
    if not (job.remote and prefs.remote):
        return False
    if _closed_to_me(job.title + ". " + job.description):
        return False
    if _has(loc, MY_REGIONS):
        return True
    if _has(loc, OPEN_TO_ALL):  # "Anywhere in the US" is not anywhere
        return not (re.search(r"\b(?:anywhere|remote)\s+(?:in|within)\b", loc) and _has(loc, RESTRICTED + ("us", "uk", "eu")))
    if not _NOT_A_PLACE.sub("", loc):
        # no region in the location field: still reject if the opening lines restrict it
        return not (_has(head, RESTRICTED) and not _has(head, OK_REGIONS))
    return False  # it names a place, and not one that includes Pakistan


def role_ok(job: Job, prefs: Preferences) -> bool:
    title = job.title.lower()
    if _has(title, prefs.exclude) or _has(job.description[:1500].lower(), [e for e in prefs.exclude if any(w in e.lower() for w in ("years", "citizen", "clearance"))]):
        return False
    return any(t.strip().lower() in title for t in prefs.titles if t.strip())


def fits(job: Job, prefs: Preferences) -> bool:
    return location_ok(job, prefs) and role_ok(job, prefs) and not is_stale(job, prefs)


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
        key = job_key(j.company, j.title) or j.id
        if not j.url or j.id in seen or key in seen:
            continue
        if fits(j, prefs):  # only a copy that fits hides the others: the US copy must not hide the worldwide one
            seen |= {j.id, key}
            out.append(j.model_copy(update={"quick_score": quick_score(j, resume)}))
    return sorted(out, key=lambda j: j.quick_score, reverse=True)

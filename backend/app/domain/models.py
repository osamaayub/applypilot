"""Data shapes shared by the API, the agent and the store."""

import re
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field, field_validator


# ---------- resume ----------
class Entry(BaseModel):
    title: str
    org: str = ""
    location: str = ""
    dates: str = ""
    bullets: list[str] = []


class SkillGroup(BaseModel):
    group: str
    items: list[str]


class Resume(BaseModel):
    name: str
    headline: str = ""
    contact: list[str] = []
    summary: str = ""
    skills: list[SkillGroup] = []
    experience: list[Entry] = []
    projects: list[Entry] = []
    education: list[Entry] = []

    def email(self) -> str:
        """The candidate's own address, where replies should go."""
        found = re.search(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}", " ".join(self.contact))
        return found.group(0) if found else ""

    def bullets(self) -> list[tuple[str, str]]:
        """Every bullet with a stable id: e0.1 = experience 0, bullet 1; p2.0 = project 2, bullet 0."""
        out = []
        for prefix, entries in (("e", self.experience), ("p", self.projects)):
            for i, e in enumerate(entries):
                for j, b in enumerate(e.bullets):
                    out.append((f"{prefix}{i}.{j}", b))
        return out

    def as_text(self) -> str:
        lines = [self.name, self.headline, self.summary, ""]
        lines += [f"{g.group}: {', '.join(g.items)}" for g in self.skills]
        for label, entries in (("EXPERIENCE", self.experience), ("PROJECTS", self.projects), ("EDUCATION", self.education)):
            lines.append(f"\n{label}")
            for e in entries:
                lines.append(" | ".join(x for x in (e.title, e.org, e.location, e.dates) if x))
                lines += [f"- {b}" for b in e.bullets]
        return "\n".join(lines)


# ---------- preferences ----------
class TargetCompany(BaseModel):
    """A company you want to send an open application to (it doesn't need to have a posted opening)."""
    name: str = Field(min_length=1, max_length=120)
    email: str = Field(pattern=r"^[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}$", max_length=200)
    website: str = Field(default="", max_length=300)


class Preferences(BaseModel):
    titles: list[str] = ["full stack", "full-stack", "fullstack", "frontend", "front end", "front-end", "react", "next.js",
                         "node", "javascript", "typescript", "software engineer", "web developer", "mern", "ai engineer"]
    locations: list[str] = ["islamabad", "rawalpindi"]  # on-site/hybrid places that are fine
    remote: bool = True
    exclude: list[str] = ["senior staff", "principal", "director", "head of", "10+ years", "8+ years", "us citizens", "security clearance"]
    companies_greenhouse: list[str] = []  # board tokens, e.g. "vercel"
    companies_lever: list[str] = []
    companies_ashby: list[str] = []
    min_score_to_prepare: int = Field(default=55, ge=0, le=100)
    autopilot: bool = False  # send email applications automatically
    min_score_to_apply: int = Field(default=65, ge=0, le=100)
    daily_apply_cap: int = Field(default=5, ge=0, le=20)
    find_hiring_emails: bool = True  # look up careers@/jobs@ on the employer's own site for good matches without an email
    target_companies: list[TargetCompany] = Field(default_factory=list, max_length=300)
    open_applications_per_day: int = Field(default=2, ge=0, le=10)  # counts toward daily_apply_cap
    open_application_role: str = Field(default="Full-Stack Developer", min_length=2, max_length=80)
    max_job_age_days: int = Field(default=30, ge=1, le=365)  # older postings are not prepared or auto-applied


class Profile(BaseModel):
    resume: Resume
    preferences: Preferences = Preferences()


# ---------- jobs ----------
def _storable(v: str) -> str:
    """Postgres text can't hold NUL bytes or lone surrogates."""
    return v.replace("\x00", "").encode("utf-8", "ignore").decode("utf-8")


# filtered: saved, but not a fit. sending: handed to SMTP; if it stays there, we don't know whether it went out.
Status = Literal["new", "skipped", "prepared", "sending", "applied", "failed", "filtered"]


class Job(BaseModel):
    id: str
    source: str
    title: str
    company: str
    location: str = ""
    remote: bool = False
    url: str
    apply_url: str = ""
    apply_email: str = ""
    email_source: str = ""  # "posting", "careers page", "company list" or "you"
    description: str = ""
    posted_at: datetime | None = None
    quick_score: int = 0
    status: Status = "new"
    created_at: datetime | None = None

    @field_validator("title", "company", "location", mode="before")
    @classmethod
    def _one_line(cls, v):
        """Postings contain line breaks and control characters that break email headers and Postgres."""
        return re.sub(r"[\s\x00-\x1f\x7f]+", " ", _storable(v)).strip() if isinstance(v, str) else v

    @field_validator("description", "url", "apply_url", "apply_email", mode="before")
    @classmethod
    def _clean(cls, v):
        return _storable(v) if isinstance(v, str) else v


class Requirement(BaseModel):
    skill: str
    importance: Literal["must", "nice"]
    verdict: Literal["yes", "partial", "no"]
    quote: str | None = None
    verified: bool = False


class Paragraph(BaseModel):
    text: str


class TailoredBullet(BaseModel):
    id: str
    text: str
    kept_original: bool = False  # True when the rewrite failed the honesty check


class Tailored(BaseModel):
    headline: str
    summary: str
    skills: list[SkillGroup]
    bullets: list[TailoredBullet]  # in the new order inside each entry
    notes: list[str] = []  # what the checks changed back, shown to the user


class Application(BaseModel):
    job_id: str
    score: int
    capped: bool = False
    requirements: list[Requirement]
    cover_letter: str
    tailored: Tailored
    resume: Resume | None = None  # the resume this was written from; bullet ids only make sense against it
    status: Literal["prepared", "sending", "applied", "failed"] = "prepared"
    channel: Literal["", "email", "manual"] = ""
    error: str = ""
    applied_at: datetime | None = None
    sending_at: datetime | None = None
    created_at: datetime | None = None


class ImportRequest(BaseModel):
    title: str = Field(min_length=2, max_length=200)
    company: str = Field(min_length=1, max_length=200)
    url: str = Field(default="", max_length=1000)
    location: str = Field(default="", max_length=200)
    apply_email: str = Field(default="", max_length=200)
    description: str = Field(min_length=50, max_length=20_000)

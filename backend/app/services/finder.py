"""Step 1: find jobs. Read every source, keep the ones that fit, store the new ones."""

from app.domain.filters import quick_score, select
from app.domain.models import Job
from app.infra.sources import job_id
from app.services.context import Context
from app.services.profiles import Profiles


class Finder:
    def __init__(self, ctx: Context, profiles: Profiles) -> None:
        self.ctx, self.profiles = ctx, profiles

    def refresh(self) -> dict:
        p = self.profiles.get()
        found, report = self.ctx.fetch(p.preferences)
        kept = select(found, p.preferences, p.resume)
        new = self.ctx.store.upsert_jobs(kept)
        self.ctx.store.log("refresh", f"Read {len(found)} jobs, {len(kept)} fit Islamabad/remote and your roles, {new} new.")
        return {"found": len(found), "kept": len(kept), "new": new, "sources": report}

    def import_job(self, title: str, company: str, url: str, location: str, apply_email: str, description: str) -> Job:
        resume = self.profiles.get().resume
        j = Job(id=job_id("import", url or f"{company}:{title}"), source="Imported", title=title, company=company, location=location or "",
                remote="remote" in (location or "").lower(), url=url or "", apply_url=url or "", apply_email=apply_email, description=description)
        j = j.model_copy(update={"quick_score": quick_score(j, resume)})
        self.ctx.store.upsert_jobs([j])
        self.ctx.store.log("import", f"Imported {title} at {company}.")
        return self.ctx.store.get_job(j.id) or j

"""Step 1: find jobs. Read every source and store every job. The ones that fit Islamabad/remote and your
roles are "new" (the agent works on them); the rest are saved as "filtered" and kept for 30 days."""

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
        seen = {j.id for j in kept} | {f"{j.company}|{j.title}".lower() for j in kept}  # copies of a fit job on other boards
        rest = []
        for j in found:
            key = f"{j.company}|{j.title}".lower()
            if j.id not in seen and key not in seen:
                seen |= {j.id, key}
                rest.append(j.model_copy(update={"status": "filtered", "quick_score": quick_score(j, p.resume)}))
        new = self.ctx.store.upsert_jobs(kept)
        fixed = 0
        for j in kept:  # email rules improve over time: re-check jobs nobody has acted on yet
            old = self.ctx.store.get_job(j.id)
            if old and old.status == "new" and old.email_source in ("", "posting") and old.apply_email != j.apply_email:
                self.ctx.store.set_apply_email(j.id, j.apply_email, "posting" if j.apply_email else "")
                fixed += 1
        saved = self.ctx.store.upsert_jobs(rest)
        pruned = self.ctx.store.prune_filtered()
        self.ctx.store.log("refresh", f"Read {len(found)} jobs: {len(kept)} fit Islamabad/remote and your roles ({new} new); "
                                      f"{saved} more saved as filtered out.")
        return {"found": len(found), "kept": len(kept), "new": new, "filtered_saved": saved, "pruned": pruned,
                "emails_rechecked": fixed, "sources": report}

    def import_job(self, title: str, company: str, url: str, location: str, apply_email: str, description: str) -> Job:
        resume = self.profiles.get().resume
        j = Job(id=job_id("import", url or f"{company}:{title}"), source="Imported", title=title, company=company, location=location or "",
                remote="remote" in (location or "").lower(), url=url or "", apply_url=url or "", apply_email=apply_email, description=description)
        j = j.model_copy(update={"quick_score": quick_score(j, resume)})
        self.ctx.store.upsert_jobs([j])
        self.ctx.store.log("import", f"Imported {title} at {company}.")
        return self.ctx.store.get_job(j.id) or j

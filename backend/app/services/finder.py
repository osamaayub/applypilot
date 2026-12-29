"""Step 1: find jobs. Read every source and store every job. The ones that fit Islamabad/remote and your
roles are "new" (the agent works on them); the rest are saved as "filtered" and kept for 30 days."""

from datetime import datetime, timedelta, timezone

from app.domain.filters import fits, job_key, quick_score, select
from app.domain.models import Job
from app.infra.sources import job_id
from app.services.context import Context
from app.services.profiles import Profiles

OWN_CHOICE = ("Imported", "Open application")  # you picked these: the filters never touch them


class Finder:
    def __init__(self, ctx: Context, profiles: Profiles) -> None:
        self.ctx, self.profiles = ctx, profiles

    def refresh(self) -> dict:
        p = self.profiles.get()
        found, report = self.ctx.fetch(p.preferences)
        kept = select(found, p.preferences, p.resume)
        known = self.ctx.store.known_keys()
        is_copy = lambda j: bool(known.get(job_key(j.company, j.title), set()) - {j.id})  # noqa: E731 - saved earlier from another board
        kept = [j for j in kept if not is_copy(j)]
        seen = {j.id for j in kept} | {job_key(j.company, j.title) for j in kept} | set(known)  # copies of a fit job on other boards
        rest = []
        for j in found:
            key = job_key(j.company, j.title) or j.id
            if j.id not in seen and key not in seen:
                seen |= {j.id, key}
                rest.append(j.model_copy(update={"status": "filtered", "quick_score": quick_score(j, p.resume)}))
        new = self.ctx.store.upsert_jobs(kept)
        fixed = 0
        saved_new = {j.id: j for j in self.ctx.store.list_jobs("new", 2000)}
        for j in kept:  # email rules improve over time: re-check jobs nobody has acted on yet
            old = saved_new.get(j.id)
            if old and old.email_source in ("", "posting") and old.apply_email != j.apply_email:
                self.ctx.store.set_apply_email(j.id, j.apply_email, "posting" if j.apply_email else "")
                fixed += 1
        saved = self.ctx.store.upsert_jobs(rest)
        back, out = self._refilter(p)
        pruned = self.ctx.store.prune_filtered()
        self.ctx.store.log("refresh", f"Read {len(found)} jobs: {len(kept)} fit Islamabad/remote and your roles ({new + back} new); "
                                      f"{saved} more saved as filtered out.")
        return {"found": len(found), "kept": len(kept), "new": new + back, "no_longer_fit": out, "filtered_saved": saved, "pruned": pruned,
                "emails_rechecked": fixed, "sources": report}

    def _refilter(self, p) -> tuple[int, int]:
        """Your preferences, the rules and a job's age change: judge saved jobs again. Returns (now fit, no longer fit)."""
        store, rows, back, out = self.ctx.store, [], 0, 0
        keys = store.known_keys()
        # Most filtered jobs have the wrong title or place: rule those out without loading their descriptions.
        since = datetime.now(timezone.utc) - timedelta(days=p.preferences.max_job_age_days)
        maybe = [store.get_job(j.id) for j in store.filtered_headers(since) if fits(j, p.preferences)][:300]
        for j in store.list_jobs("new", 2000) + [j for j in maybe if j]:
            if j.source in OWN_CHOICE:
                continue
            key = job_key(j.company, j.title)
            ok = fits(j, p.preferences) and not (key and keys.get(key, set()) - {j.id})
            if j.status == "new" and not fits(j, p.preferences):
                status, out = "filtered", out + 1
            elif j.status == "filtered" and ok:
                status, back = "new", back + 1
                keys.setdefault(key, set()).add(j.id)
            else:
                status = j.status
            score = quick_score(j, p.resume)
            if (status, score) != (j.status, j.quick_score):
                rows.append((j.id, status, score))
        store.set_fit(rows)
        return back, out

    def import_job(self, title: str, company: str, url: str, location: str, apply_email: str, description: str) -> Job:
        resume = self.profiles.get().resume
        j = Job(id=job_id("import", url or f"{company}:{title}"), source="Imported", title=title, company=company, location=location or "",
                remote="remote" in (location or "").lower(), url=url or "", apply_url=url or "", apply_email=apply_email, email_source="you" if apply_email else "", description=description)
        j = j.model_copy(update={"quick_score": quick_score(j, resume)})
        self.ctx.store.upsert_jobs([j])
        self.ctx.store.log("import", f"Imported {title} at {company}.")
        return self.ctx.store.get_job(j.id) or j

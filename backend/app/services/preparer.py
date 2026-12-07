"""Step 2: prepare. Three AI calls (match, cover letter, tailoring), every result checked in code
(app.domain.honesty) before it is stored. Also renders the tailored resume PDF."""

import logging
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone

from app.core.security import untrusted
from app.domain import honesty
from app.domain.models import Application, Job, Resume, SkillGroup, Tailored, TailoredBullet
from app.infra import pdf
from app.infra.careers import employer_domain
from app.services.context import AgentError, Context
from app.services.profiles import Profiles

log = logging.getLogger("applypilot.prepare")


class Preparer:
    def __init__(self, ctx: Context, profiles: Profiles) -> None:
        self.ctx, self.profiles = ctx, profiles

    def prepare(self, job_id: str) -> Application:
        if not self.ctx.chains:
            raise AgentError("AI is not configured: add GROQ_API_KEY in Vercel (applypilot-api)")
        job = self.ctx.store.get_job(job_id)
        if not job:
            raise AgentError("job not found")
        resume = self.profiles.get().resume
        job_text = untrusted(f"{job.title} at {job.company} ({job.location})\n\n{job.description[:7000]}", "job")
        resume_text = resume.as_text()

        m = self.ctx.chains["match"].invoke({"job": job_text, "resume": resume_text})
        reqs = honesty.verify_requirements(m.requirements, resume)
        score, capped = honesty.score(reqs)

        bullets = resume.bullets()
        skills = "\n".join(f"{g.group}: {', '.join(g.items)}" for g in resume.skills)
        with ThreadPoolExecutor(max_workers=2) as ex:
            f_letter = ex.submit(self.ctx.chains["letter"].invoke, {"company": job.company, "title": job.title, "job": job_text, "resume": resume_text})
            f_tailor = ex.submit(self.ctx.chains["tailor"].invoke, {"job": job_text, "headline": resume.headline, "summary": resume.summary,
                                                                "skills": skills, "bullets": "\n".join(f"{i}: {b}" for i, b in bullets)})
            letter_out, tailor_out = f_letter.result(), f_tailor.result()

        body, letter_notes = honesty.clean_letter("\n".join(letter_out.paragraphs), resume, job.description)
        tailored = self._check_tailoring(resume, tailor_out)
        tailored.notes = letter_notes + tailored.notes
        app = Application(job_id=job.id, score=score, capped=capped, requirements=reqs, cover_letter=self._letter(resume, job, body),
                          tailored=tailored, created_at=datetime.now(timezone.utc))
        self.ctx.store.save_application(app)
        self.ctx.store.log("prepare", f"{job.title} at {job.company}: score {score}" + (" (capped: a must-have is missing)" if capped else ""))
        return app

    def _letter(self, resume: Resume, job: Job, body: str) -> str:
        contact = [c for c in resume.contact if "@" in c or c.strip().startswith("+")]
        team = f"Dear Hiring Team at {job.company}," if job.company else "Dear Hiring Team,"
        return f"{team}\n\n{body}\n\nBest regards,\n{resume.name}\n" + " | ".join(contact)

    def _check_tailoring(self, resume: Resume, out) -> Tailored:
        allowed = honesty.resume_tech(resume)
        resume_nums = honesty.numbers(resume.as_text())
        notes: list[str] = []
        original = dict(resume.bullets())

        bullets: list[TailoredBullet] = []
        seen = set()
        for b in out.bullets:
            if b.id not in original or b.id in seen:
                continue
            seen.add(b.id)
            ok, why = honesty.check_bullet(original[b.id], b.text, allowed)
            if not ok:
                notes.append(f"Kept your original wording for one bullet ({why}).")
            bullets.append(TailoredBullet(id=b.id, text=b.text.strip() if ok else original[b.id], kept_original=not ok))
        bullets += [TailoredBullet(id=i, text=t, kept_original=True) for i, t in original.items() if i not in seen]

        given = {g.group: g.items for g in out.skills}
        skills = []
        for g in resume.skills:
            order = [x for x in given.get(g.group, []) if x in g.items]
            skills.append(SkillGroup(group=g.group, items=list(dict.fromkeys(order + g.items))))

        def fact_ok(text: str) -> bool:
            return bool(text.strip()) and not (honesty.numbers(text) - resume_nums) and not honesty.new_tech(text, allowed)

        headline = out.headline.strip() if fact_ok(out.headline) else resume.headline
        summary = out.summary.strip() if fact_ok(out.summary) else resume.summary
        if headline == resume.headline and out.headline.strip() != resume.headline:
            notes.append("Kept your original headline (the rewrite named something not in your resume).")
        if summary == resume.summary and out.summary.strip() != resume.summary:
            notes.append("Kept your original summary (the rewrite added a claim not in your resume).")
        return Tailored(headline=headline, summary=summary, skills=skills, bullets=bullets, notes=notes)

    def resume_pdf(self, job_id: str | None) -> bytes:
        resume = self.profiles.get().resume
        app = self.ctx.store.get_application(job_id) if job_id else None
        return pdf.render(pdf.apply_tailoring(resume, app.tailored if app else None))

    def update_letter(self, job_id: str, text: str) -> Application:
        app = self.ctx.store.get_application(job_id)
        if not app:
            raise AgentError("prepare this job first")
        resume = self.profiles.get().resume
        job = self.ctx.store.get_job(job_id)
        _, notes = honesty.clean_letter(text, resume, job.description if job else "")
        app = app.model_copy(update={"cover_letter": text.strip(), "tailored": app.tailored.model_copy(update={"notes": notes})})
        self.ctx.store.save_application(app)
        return app

    def daily_prepare(self, max_jobs: int = 4) -> dict:
        start, p = time.monotonic(), self.profiles.get()
        done, errors, found = [], [], 0
        for job in self.ctx.store.list_jobs(status="new", limit=50):
            if len(done) >= max_jobs or time.monotonic() - start > self.ctx.settings.time_budget_s - 15:
                break
            if job.quick_score < 35:
                continue
            try:
                a = self.prepare(job.id)
                done.append(a.score)
                if a.score < p.preferences.min_score_to_prepare:
                    self.ctx.store.set_job_status(job.id, "skipped")
                elif a.score >= p.preferences.min_score_to_apply and not job.apply_email and p.preferences.find_hiring_emails:
                    if self.find_email(job):
                        found += 1
            except Exception as e:  # noqa: BLE001 - one bad job must not stop the run
                errors.append(f"{job.title}: {type(e).__name__}")
                log.warning("prepare %s failed: %s", job.id, e)
        return {"prepared": len(done), "scores": done, "emails_found": found, "errors": errors}

    def find_email(self, job: Job) -> str:
        """A good match whose posting has no email: look for careers@/jobs@ on the employer's own website."""
        domain = employer_domain(job.apply_url, job.url)
        if not domain:
            return ""
        try:
            email = self.ctx.lookup_email(domain)
        except Exception as e:  # noqa: BLE001
            log.info("email lookup for %s failed: %s", domain, e)
            return ""
        if email:
            self.ctx.store.set_apply_email(job.id, email, "careers page")
            self.ctx.store.log("prepare", f"Found {job.company}'s hiring email on their website: {email}")
        return email

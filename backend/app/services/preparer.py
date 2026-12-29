"""Step 2: prepare. Three AI calls (match, cover letter, tailoring), every result checked in code
(app.domain.honesty) before it is stored. Also renders the tailored resume PDF."""

import logging
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone

from app.core.security import untrusted
from app.domain import honesty
from app.domain.filters import is_stale
from app.domain.models import Application, Job, Resume, SkillGroup, Tailored, TailoredBullet
from app.infra import pdf
from app.infra.careers import domain_in_text, employer_domain
from app.infra.llm import invoke
from app.services.context import AgentError, Context
from app.services.profiles import Profiles

MIN_LETTER_WORDS = 25  # fewer than this after the checks: use the letter written in code
LOOKUP_S = 24  # longest a hiring-email lookup can take

log = logging.getLogger("applypilot.prepare")


class Preparer:
    def __init__(self, ctx: Context, profiles: Profiles) -> None:
        self.ctx, self.profiles = ctx, profiles

    def _deadline(self, start: float) -> float:
        """A local model has no function limit to respect."""
        return float("inf") if self.ctx.settings.llm_provider == "ollama" else start + self.ctx.settings.hard_limit_s

    def prepare(self, job_id: str, deadline: float | None = None) -> Application:
        deadline = deadline or self._deadline(time.monotonic())
        if not self.ctx.chains:
            raise AgentError("AI is not configured: add GROQ_API_KEY in Vercel (applypilot-api)")
        job = self.ctx.store.get_job(job_id)
        if not job:
            raise AgentError("job not found")
        self._check_editable(self.ctx.store.get_application(job_id))
        resume = self.profiles.get().resume
        job_text = untrusted(f"{job.title} at {job.company} ({job.location})\n\n{job.description[:7000]}", "job")
        resume_text = resume.as_text()

        m = invoke(self.ctx.chains["match"], {"job": job_text, "resume": resume_text}, deadline)
        reqs = honesty.verify_requirements(m.requirements, resume)
        score, capped = honesty.score(reqs)

        bullets = resume.bullets()
        skills = "\n".join(f"{g.group}: {', '.join(g.items)}" for g in resume.skills)
        with ThreadPoolExecutor(max_workers=2) as ex:
            f_letter = ex.submit(invoke, self.ctx.chains["letter"], {"job": job_text, "resume": resume_text}, deadline)
            f_tailor = ex.submit(invoke, self.ctx.chains["tailor"], {"job": job_text, "headline": resume.headline, "summary": resume.summary,
                                                                "skills": skills, "bullets": "\n".join(f"{i}: {b}" for i, b in bullets)}, deadline)
            letter_out, tailor_out = f_letter.result(), f_tailor.result()

        body, letter_notes = honesty.clean_letter(honesty.plain("\n".join(letter_out.paragraphs)), resume, job.description, job.company)
        if len(body.split()) < MIN_LETTER_WORDS:
            body = self._plain_letter(resume, job)
            letter_notes.append("Too little of the AI's letter was true to your resume, so this one is built from your own words. Please read it.")
        tailored = self._check_tailoring(resume, tailor_out)
        tailored.notes = letter_notes + tailored.notes
        app = Application(job_id=job.id, score=score, capped=capped, requirements=reqs, cover_letter=self._letter(resume, job, body),
                          tailored=tailored, resume=resume, created_at=datetime.now(timezone.utc))
        if not self.ctx.store.save_application(app):
            self._check_editable(self.ctx.store.get_application(job_id))  # it was sent while the AI was writing
        self.ctx.store.log("prepare", f"{job.title} at {job.company}: score {score}" + (" (capped: a must-have is missing)" if capped else ""))
        return app

    @staticmethod
    def _check_editable(app: Application | None) -> None:
        if app and app.status == "applied":
            raise AgentError("you already applied to this job, so its documents can't change")
        if app and app.status == "sending":
            raise AgentError("this application is already being sent, so its documents can't change")

    @staticmethod
    def _plain_letter(resume: Resume, job: Job) -> str:
        """No AI: the resume's own summary and first bullets."""
        role = job.title if job.title.lower().endswith("(open application)") else f"{job.title} role"
        work = "\n".join(f"- {b}" for _, b in resume.bullets()[:3])
        parts = [f"I would like to apply for the {role}" + (f" at {job.company}." if job.company else "."), resume.summary,
                 f"Some of my recent work:\n{work}" if work else "", "My resume is attached. I would be glad to talk about how I can help."]
        return "\n\n".join(x for x in parts if x)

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
            b = b.model_copy(update={"text": honesty.plain(b.text)})
            ok, why = honesty.check_bullet(original[b.id], b.text, allowed)
            if ok and honesty.claims_senior(b.text, resume):
                ok, why = False, "claimed seniority"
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
            return bool(text.strip()) and not (honesty.numbers(text) - resume_nums) and not honesty.new_tech(text, allowed) \
                and not honesty.unsupported_claims(text, resume.as_text())

        out = out.model_copy(update={"headline": honesty.drop_unearned_rank(honesty.plain(out.headline), resume), "summary": honesty.plain(out.summary)})
        headline = out.headline.strip() if fact_ok(out.headline) else resume.headline
        summary = out.summary.strip() if fact_ok(out.summary) and not honesty.claims_senior(out.summary, resume) else resume.summary
        if headline == resume.headline and out.headline.strip() != resume.headline:
            notes.append("Kept your original headline (the rewrite named something not in your resume).")
        if summary == resume.summary and out.summary.strip() != resume.summary:
            notes.append("Kept your original summary (the rewrite added a claim not in your resume).")
        return Tailored(headline=headline, summary=summary, skills=skills, bullets=bullets, notes=notes)

    def resume_pdf(self, job_id: str | None) -> bytes:
        resume = self.profiles.get().resume
        app = self.ctx.store.get_application(job_id) if job_id else None
        if app and app.resume:  # the resume as it was when this was written, so every bullet stays with its own job
            return pdf.render(pdf.apply_tailoring(app.resume, app.tailored))
        # Prepared before snapshots existed: the bullets may no longer line up, so use the untailored resume.
        return pdf.render(resume)

    def update_letter(self, job_id: str, text: str) -> Application:
        app = self.ctx.store.get_application(job_id)
        if not app:
            raise AgentError("prepare this job first")
        self._check_editable(app)
        resume = app.resume or self.profiles.get().resume
        job = self.ctx.store.get_job(job_id)
        _, notes = honesty.clean_letter(text, resume, job.description if job else "", job.company if job else "")
        app = app.model_copy(update={"cover_letter": text.strip(), "tailored": app.tailored.model_copy(update={"notes": notes})})
        if not self.ctx.store.save_application(app):
            self._check_editable(self.ctx.store.get_application(job_id))
        return app

    def daily_prepare(self, max_jobs: int = 4) -> dict:
        start, p = time.monotonic(), self.profiles.get()
        done, errors, found = [], [], 0
        for job in self.ctx.store.list_jobs(status="new", limit=50):
            if len(done) >= max_jobs or time.monotonic() - start > self.ctx.settings.time_budget_s - 15:
                break
            if job.quick_score < 35 or is_stale(job, p.preferences):
                continue
            try:
                a = self.prepare(job.id, self._deadline(start))
                done.append(a.score)
                if a.score < p.preferences.min_score_to_prepare:
                    self.ctx.store.set_job_status(job.id, "skipped")
                elif a.score >= p.preferences.min_score_to_apply and not job.apply_email and p.preferences.find_hiring_emails:
                    if self._deadline(start) - time.monotonic() > LOOKUP_S and self.find_email(job):
                        found += 1
            except Exception as e:  # noqa: BLE001 - one bad job must not stop the run
                errors.append(f"{job.title}: {type(e).__name__}")
                log.warning("prepare %s failed: %s", job.id, e)
        return {"prepared": len(done), "scores": done, "emails_found": found, "errors": errors}

    def find_email(self, job: Job) -> str:
        """A good match whose posting has no email: look for careers@/jobs@ on the employer's own website."""
        domain = employer_domain(job.apply_url, job.url) or domain_in_text(job.description, job.company)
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

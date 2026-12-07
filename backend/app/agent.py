"""The agent: find jobs, prepare honest documents, apply where it's allowed to.

refresh()       read all job sources, keep Islamabad / remote-from-Pakistan roles that fit, store new ones
prepare(id)     match + score, cover letter, tailored resume (three AI calls, all checked in code)
apply(id)       email the application (only for postings that ask for email, only once, within the daily cap)
daily_*()       the same steps for Vercel Cron, each inside the 60-second function limit"""

import json
import logging
import re
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path

from app import honesty, mailer, pdf
from app.config import Settings
from app.filters import select
from app.models import Application, Job, Profile, Resume, SkillGroup, Tailored, TailoredBullet
from app.security import untrusted
from app.sources import fetch_all
from app.store import Store

log = logging.getLogger("applypilot")
# Your real resume lives only in the database (and a gitignored resume_seed.json for local runs).
# The public repo ships an anonymized sample so a fresh deploy has something to show.
_DIR = Path(__file__).parent
SEED = _DIR / "resume_seed.json" if (_DIR / "resume_seed.json").exists() else _DIR / "resume_sample.json"


class AgentError(Exception):
    pass


class Agent:
    def __init__(self, store: Store, chains: dict | None, settings: Settings, fetch=fetch_all, send=mailer.send) -> None:
        self.store, self.chains, self.s, self.fetch, self.send = store, chains, settings, fetch, send

    # ---------- profile ----------
    def profile(self) -> Profile:
        p = self.store.get_profile()
        if p is None:
            p = Profile(resume=Resume.model_validate(json.loads(SEED.read_text())))
            self.store.save_profile(p)
        return p

    # ---------- 1. find ----------
    def refresh(self) -> dict:
        p = self.profile()
        found, report = self.fetch(p.preferences)
        kept = select(found, p.preferences, p.resume)
        new = self.store.upsert_jobs(kept)
        self.store.log("refresh", f"Read {len(found)} jobs, {len(kept)} fit Islamabad/remote and your roles, {new} new.")
        return {"found": len(found), "kept": len(kept), "new": new, "sources": report}

    def import_job(self, title: str, company: str, url: str, location: str, apply_email: str, description: str) -> Job:
        from app.filters import quick_score
        from app.sources import job_id

        p = self.profile()
        j = Job(id=job_id("import", url or f"{company}:{title}"), source="Imported", title=title, company=company, location=location or "",
                remote="remote" in (location or "").lower(), url=url or "", apply_url=url or "", apply_email=apply_email, description=description)
        j = j.model_copy(update={"quick_score": quick_score(j, p.resume)})
        self.store.upsert_jobs([j])
        self.store.log("import", f"Imported {title} at {company}.")
        return self.store.get_job(j.id) or j

    # ---------- 2. prepare ----------
    def prepare(self, job_id: str) -> Application:
        if not self.chains:
            raise AgentError("AI is not configured")
        job = self.store.get_job(job_id)
        if not job:
            raise AgentError("job not found")
        resume = self.profile().resume
        job_text = untrusted(f"{job.title} at {job.company} ({job.location})\n\n{job.description[:7000]}", "job")
        resume_text = resume.as_text()

        m = self.chains["match"].invoke({"job": job_text, "resume": resume_text})
        reqs = honesty.verify_requirements(m.requirements, resume)
        score, capped = honesty.score(reqs)

        bullets = resume.bullets()
        skills = "\n".join(f"{g.group}: {', '.join(g.items)}" for g in resume.skills)
        with ThreadPoolExecutor(max_workers=2) as ex:
            f_letter = ex.submit(self.chains["letter"].invoke, {"company": job.company, "title": job.title, "job": job_text, "resume": resume_text})
            f_tailor = ex.submit(self.chains["tailor"].invoke, {"job": job_text, "headline": resume.headline, "summary": resume.summary,
                                                                "skills": skills, "bullets": "\n".join(f"{i}: {b}" for i, b in bullets)})
            letter_out, tailor_out = f_letter.result(), f_tailor.result()

        body, letter_notes = honesty.clean_letter("\n".join(letter_out.paragraphs), resume, job.description)
        tailored = self._check_tailoring(resume, tailor_out)
        tailored.notes = letter_notes + tailored.notes
        app = Application(job_id=job.id, score=score, capped=capped, requirements=reqs, cover_letter=self._letter(resume, job, body),
                          tailored=tailored, created_at=datetime.now(timezone.utc))
        self.store.save_application(app)
        self.store.log("prepare", f"{job.title} at {job.company}: score {score}" + (" (capped: a must-have is missing)" if capped else ""))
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
        resume = self.profile().resume
        app = self.store.get_application(job_id) if job_id else None
        return pdf.render(pdf.apply_tailoring(resume, app.tailored if app else None))

    # ---------- 3. apply ----------
    def update_letter(self, job_id: str, text: str) -> Application:
        app = self.store.get_application(job_id)
        if not app:
            raise AgentError("prepare this job first")
        resume = self.profile().resume
        job = self.store.get_job(job_id)
        _, notes = honesty.clean_letter(text, resume, job.description if job else "")
        app = app.model_copy(update={"cover_letter": text.strip(), "tailored": app.tailored.model_copy(update={"notes": notes})})
        self.store.save_application(app)
        return app

    def apply(self, job_id: str) -> Application:
        job = self.store.get_job(job_id)
        app = self.store.get_application(job_id)
        if not job or not app:
            raise AgentError("prepare this job first")
        if app.status == "applied":
            return app
        if not job.apply_email:
            raise AgentError("this posting has no application email; use the apply link")
        if not self.s.email_ready:
            raise AgentError("email sending is off: add SMTP_USER and SMTP_PASSWORD (a Gmail app password) in Vercel")
        if not self.store.claim_for_sending(job_id):
            raise AgentError("this application is already being sent")
        resume = self.profile().resume
        filename = re.sub(r"[^A-Za-z0-9]+", "_", resume.name).strip("_") + "_Resume.pdf"
        try:
            sender = self.s if self.s.sender_name else self.s.model_copy(update={"sender_name": resume.name})
            msg = mailer.build_message(sender, job.apply_email, f"Application: {job.title} - {resume.name}", app.cover_letter,
                                       self.resume_pdf(job_id), filename)
            self.send(self.s, msg)
        except Exception as e:  # noqa: BLE001
            failed = app.model_copy(update={"status": "failed", "error": str(e)[:300], "channel": "email"})
            self.store.save_application(failed)
            self.store.log("error", f"Email to {job.company} failed: {e}")
            raise AgentError(f"sending failed: {e}") from e
        done = app.model_copy(update={"status": "applied", "channel": "email", "applied_at": datetime.now(timezone.utc), "error": ""})
        self.store.save_application(done)
        self.store.log("apply", f"Emailed your application for {job.title} to {job.company} ({job.apply_email}).")
        return done

    def mark_applied(self, job_id: str) -> Application:
        app = self.store.get_application(job_id)
        if not app:
            raise AgentError("prepare this job first")
        done = app.model_copy(update={"status": "applied", "channel": "manual", "applied_at": datetime.now(timezone.utc)})
        self.store.save_application(done)
        return done

    def skip(self, job_id: str) -> None:
        self.store.set_job_status(job_id, "skipped")

    # ---------- cron ----------
    def daily_prepare(self, max_jobs: int = 4) -> dict:
        start, p = time.monotonic(), self.profile()
        done, errors = [], []
        for job in self.store.list_jobs(status="new", limit=50):
            if len(done) >= max_jobs or time.monotonic() - start > self.s.time_budget_s - 15:
                break
            if job.quick_score < 35:
                continue
            try:
                a = self.prepare(job.id)
                done.append(a.score)
                if a.score < p.preferences.min_score_to_prepare:
                    self.store.set_job_status(job.id, "skipped")
            except Exception as e:  # noqa: BLE001 - one bad job must not stop the run
                errors.append(f"{job.title}: {type(e).__name__}")
                log.warning("prepare %s failed: %s", job.id, e)
        return {"prepared": len(done), "scores": done, "errors": errors}

    def daily_apply(self) -> dict:
        p = self.profile().preferences
        if not p.autopilot:
            return {"sent": 0, "reason": "autopilot is off"}
        if not self.s.email_ready:
            return {"sent": 0, "reason": "email is not configured"}
        sent, left = [], p.daily_apply_cap - self.store.applied_today()
        for job in self.store.list_jobs(status="prepared", limit=100):
            if left <= 0:
                break
            app = self.store.get_application(job.id)
            if not job.apply_email or not app or app.score < p.min_score_to_apply:
                continue
            try:
                self.apply(job.id)
                sent.append(f"{job.title} at {job.company}")
                left -= 1
            except AgentError as e:
                log.warning("auto-apply %s failed: %s", job.id, e)
        return {"sent": len(sent), "jobs": sent}

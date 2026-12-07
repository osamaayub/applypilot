"""Step 3: apply. Email applications only for postings that ask for email, exactly once (atomic claim in
the store), within the daily cap, from your own Gmail. Everything else is applied to by you, then marked."""

import logging
import re
from datetime import datetime, timezone

from app.domain.models import Application
from app.infra import mailer
from app.services.context import AgentError, Context
from app.services.preparer import Preparer
from app.services.profiles import Profiles

log = logging.getLogger("applypilot.apply")


class Applier:
    def __init__(self, ctx: Context, profiles: Profiles, preparer: Preparer) -> None:
        self.ctx, self.profiles, self.preparer = ctx, profiles, preparer

    def apply(self, job_id: str) -> Application:
        job = self.ctx.store.get_job(job_id)
        app = self.ctx.store.get_application(job_id)
        if not job or not app:
            raise AgentError("prepare this job first")
        if app.status == "applied":
            return app
        if not job.apply_email:
            raise AgentError("this posting has no application email; use the apply link")
        if not self.ctx.settings.email_ready:
            raise AgentError("email sending is off: add SMTP_USER and SMTP_PASSWORD (a Gmail app password) in Vercel")
        if not self.ctx.store.claim_for_sending(job_id):
            raise AgentError("this application is already being sent")
        resume = self.profiles.get().resume
        filename = re.sub(r"[^A-Za-z0-9]+", "_", resume.name).strip("_") + "_Resume.pdf"
        try:
            sender = self.ctx.settings if self.ctx.settings.sender_name else self.ctx.settings.model_copy(update={"sender_name": resume.name})
            msg = mailer.build_message(sender, job.apply_email, f"Application: {job.title} - {resume.name}", app.cover_letter,
                                       self.preparer.resume_pdf(job_id), filename)
            self.ctx.send(sender, msg)
        except Exception as e:  # noqa: BLE001
            failed = app.model_copy(update={"status": "failed", "error": str(e)[:300], "channel": "email"})
            self.ctx.store.save_application(failed)
            self.ctx.store.log("error", f"Email to {job.company} failed: {e}")
            raise AgentError(f"sending failed: {e}") from e
        done = app.model_copy(update={"status": "applied", "channel": "email", "applied_at": datetime.now(timezone.utc), "error": ""})
        self.ctx.store.save_application(done)
        self.ctx.store.log("apply", f"Emailed your application for {job.title} to {job.company} ({job.apply_email}).")
        return done

    def mark_applied(self, job_id: str) -> Application:
        app = self.ctx.store.get_application(job_id)
        if not app:
            raise AgentError("prepare this job first")
        done = app.model_copy(update={"status": "applied", "channel": "manual", "applied_at": datetime.now(timezone.utc)})
        self.ctx.store.save_application(done)
        return done

    def skip(self, job_id: str) -> None:
        self.ctx.store.set_job_status(job_id, "skipped")

    def daily_apply(self) -> dict:
        p = self.profiles.get().preferences
        if not p.autopilot:
            return {"sent": 0, "reason": "autopilot is off"}
        if not self.ctx.settings.email_ready:
            return {"sent": 0, "reason": "email is not configured"}
        sent, left = [], p.daily_apply_cap - self.ctx.store.applied_today()
        for job in self.ctx.store.list_jobs(status="prepared", limit=100):
            if left <= 0:
                break
            app = self.ctx.store.get_application(job.id)
            if not job.apply_email or not app or app.score < p.min_score_to_apply:
                continue
            try:
                self.apply(job.id)
                sent.append(f"{job.title} at {job.company}")
                left -= 1
            except AgentError as e:
                log.warning("auto-apply %s failed: %s", job.id, e)
        return {"sent": len(sent), "jobs": sent}

"""Step 3: apply. Email applications only for postings that ask for email, exactly once (atomic claim in
the store), within the daily cap, from your own address. Everything else is applied to by you, then marked."""

import logging
import re
import time
from datetime import datetime, timedelta, timezone

from app.domain import honesty
from app.domain.filters import is_stale
from app.domain.models import Application
from app.infra import mailer
from app.infra.careers import email_is_employers
from app.services.context import AgentError, Context
from app.services.preparer import Preparer
from app.services.profiles import Profiles

log = logging.getLogger("applypilot.apply")

SENDING_MINUTES = 5  # after this an unfinished send has certainly stopped
UNSURE = ("this application is already being sent, or was interrupted while sending. If it stays like this, look in your "
          "Gmail Sent folder (or Emails at resend.com), then choose \"It was sent\" or \"It was not sent\"")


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
        if app.status == "sending":
            raise AgentError(UNSURE)
        if not job.apply_email:
            raise AgentError("this posting has no application email; use the apply link")
        if not self.ctx.settings.email_ready:
            raise AgentError(self.ctx.settings.email_help)
        if honesty.letter_words(app.cover_letter) < 10:
            raise AgentError("the cover letter is empty: rewrite or edit it first")
        cap = self.profiles.get().preferences.daily_apply_cap
        if self.ctx.store.applied_today() >= cap:
            raise AgentError(f"today's limit of {cap} application(s) is reached; raise it in settings to send more")
        if not self.ctx.store.claim_for_sending(job_id):
            if other := self.ctx.store.duplicate_of(job_id):
                raise AgentError(f"you already applied for this role at {other.company} (found on {other.source})")
            raise AgentError(UNSURE)
        app = self.ctx.store.get_application(job_id)  # again: the letter may have been edited just before the claim
        resume = app.resume or self.profiles.get().resume
        filename = re.sub(r"[^A-Za-z0-9]+", "_", resume.name).strip("_") + "_Resume.pdf"
        try:
            sender = self.ctx.settings if self.ctx.settings.sender_name else self.ctx.settings.model_copy(update={"sender_name": resume.name})
            msg = mailer.build_message(sender, job.apply_email, f"Application: {job.title} - {resume.name}", app.cover_letter,
                                       self.preparer.resume_pdf(job_id), filename, reply_to=resume.email())
            self.ctx.send(sender, msg)
        except mailer.Unconfirmed as e:
            self.ctx.store.save_application(app.model_copy(update={"error": str(e)[:300]}), replacing=("sending",))
            self.ctx.store.log("error", f"Not sure whether the email to {job.company} was sent: check your Gmail Sent folder or Emails at resend.com.")
            raise AgentError(UNSURE) from e
        except Exception as e:  # noqa: BLE001
            failed = app.model_copy(update={"status": "failed", "error": str(e)[:300], "channel": "email"})
            self.ctx.store.save_application(failed, replacing=("sending",))
            self.ctx.store.log("error", f"Email to {job.company} failed: {e}")
            raise AgentError(f"sending failed: {e}") from e
        done = app.model_copy(update={"status": "applied", "channel": "email", "applied_at": datetime.now(timezone.utc), "error": ""})
        try:
            self.ctx.store.save_application(done, replacing=("sending",))
        except Exception as e:  # noqa: BLE001 - it stays "sending", which nothing re-sends
            log.exception("sent %s but could not record it", job_id)
            raise AgentError(f"the email to {job.company} was sent, but saving that failed. Choose \"It was sent\"") from e
        self.ctx.store.log("apply", f"Emailed your application for {job.title} to {job.company} ({job.apply_email}).")
        return done

    def mark_applied(self, job_id: str) -> Application:
        app = self.ctx.store.get_application(job_id)
        if not app:
            raise AgentError("prepare this job first")
        if app.status == "applied":
            return app
        channel = "email" if app.status == "sending" else "manual"  # confirming an email that was interrupted
        done = app.model_copy(update={"status": "applied", "channel": channel, "applied_at": datetime.now(timezone.utc), "error": ""})
        if not self.ctx.store.save_application(done, replacing=("prepared", "failed", "sending")):
            return self.ctx.store.get_application(job_id)
        return done

    def mark_not_sent(self, job_id: str) -> Application:
        """You checked your Sent folder: the interrupted email never went out, so it may be sent again."""
        app = self.ctx.store.get_application(job_id)
        if not app or app.status != "sending":
            raise AgentError("this application is not waiting for confirmation")
        if app.sending_at and datetime.now(timezone.utc) - app.sending_at < timedelta(minutes=SENDING_MINUTES):
            raise AgentError(f"it may still be sending: try again in {SENDING_MINUTES} minutes")
        back = app.model_copy(update={"status": "failed", "channel": "", "error": "The email was not sent."})
        self.ctx.store.save_application(back, replacing=("sending",))
        return back

    def skip(self, job_id: str) -> None:
        app = self.ctx.store.get_application(job_id)
        if app and app.status in ("applied", "sending"):
            raise AgentError("you already applied to this job")
        self.ctx.store.set_job_status(job_id, "skipped")

    def held_back(self) -> list[tuple]:
        """Good matches autopilot won't send by itself: nothing ties the posting's address to the company."""
        p = self.profiles.get().preferences
        out = []
        for job in self.ctx.store.list_jobs(status="prepared", limit=100):
            if job.apply_email and not email_is_employers(job) and not is_stale(job, p):
                app = self.ctx.store.get_application(job.id)
                if app and app.score >= p.min_score_to_apply:
                    out.append((job, app.score))
        return out

    def daily_apply(self) -> dict:
        p = self.profiles.get().preferences
        if not p.autopilot:
            return {"sent": 0, "reason": "autopilot is off"}
        if not self.ctx.settings.email_ready:
            return {"sent": 0, "reason": "email is not configured"}
        start, sent, left = time.monotonic(), [], p.daily_apply_cap - self.ctx.store.applied_today()
        for job in self.ctx.store.list_jobs(status="prepared", limit=100):
            if left <= 0 or time.monotonic() - start > self.ctx.settings.time_budget_s - 15:
                break
            app = self.ctx.store.get_application(job.id)
            if not job.apply_email or not app or app.score < p.min_score_to_apply or is_stale(job, p) or not email_is_employers(job):
                continue
            try:
                self.apply(job.id)
                sent.append(f"{job.title} at {job.company}")
                left -= 1
            except AgentError as e:
                log.warning("auto-apply %s failed: %s", job.id, e)
        return {"sent": len(sent), "jobs": sent, "need_your_ok": len(self.held_back())}

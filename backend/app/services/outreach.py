"""Step 4: open applications and the daily digest.

Open applications: for each company on your list (Settings > Target companies) that hasn't been contacted,
write a letter from your resume and the company's website and email it with your resume. Each company is
contacted once, ever; a try that failed before anything was sent is repeated the next day. Runs only with Autopilot on, and counts toward the same daily cap as job applications.

Digest: once a day, an email to yourself listing the prepared jobs you still need to submit on a website
(LinkedIn, company forms...), with each job's apply link."""

import logging
import time
from datetime import datetime, timezone

from app.domain.models import Job
from app.infra import mailer
from app.infra.sources import job_id
from app.services.applier import Applier
from app.services.context import AgentError, Context
from app.services.preparer import Preparer
from app.services.profiles import Profiles

log = logging.getLogger("applypilot.outreach")
OPEN = "Open application"


class Outreach:
    def __init__(self, ctx: Context, profiles: Profiles, preparer: Preparer, applier: Applier) -> None:
        self.ctx, self.profiles, self.preparer, self.applier = ctx, profiles, preparer, applier

    # ---------- open applications ----------
    def open_applications_today(self) -> int:
        start = datetime.now(timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0)
        n = 0
        for j in self.ctx.store.list_jobs(status="applied", limit=300):
            a = self.ctx.store.get_application(j.id) if j.source == OPEN else None
            n += bool(a and a.applied_at and a.applied_at >= start)
        return n

    def _job_for(self, company, role: str) -> Job:
        about = self.ctx.read_site(company.website) if company.website else ""
        desc = (f"Open application. {company.name} has not posted a specific opening; this is a speculative application "
                f"for a {role} role. Say that it is an open application and ask whether they have, or will have, a fitting role.")
        if about:
            desc += f"\n\nAbout the company, from their website:\n{about}"
        return Job(id=job_id("open", company.email.lower()), source=OPEN, title=f"{role} (open application)", company=company.name,
                   location="", remote=False, url=company.website or f"mailto:{company.email}", apply_url="",
                   apply_email=company.email, email_source="company list", description=desc, quick_score=0)

    def _done(self, company) -> bool:
        """Contacted (or maybe contacted: an interrupted send), or skipped by you."""
        jid = job_id("open", company.email.lower())
        job, app = self.ctx.store.get_job(jid), self.ctx.store.get_application(jid)
        return bool(job and job.status == "skipped") or bool(app and app.status in ("applied", "sending"))

    def daily_open_applications(self) -> dict:
        prof = self.profiles.get()
        p = prof.preferences
        if not p.autopilot:
            return {"sent": 0, "reason": "autopilot is off"}
        if not self.ctx.settings.email_ready:
            return {"sent": 0, "reason": "email is not configured"}
        if not self.ctx.chains:
            return {"sent": 0, "reason": "AI is not configured"}
        start = time.monotonic()
        left = min(p.open_applications_per_day - self.open_applications_today(), p.daily_apply_cap - self.ctx.store.applied_today())
        sent, errors = [], []
        waiting = [c for c in p.target_companies if not self._done(c)]
        waiting.sort(key=lambda c: self.ctx.store.get_job(job_id("open", c.email.lower())) is not None)  # new ones before retries
        for company in waiting:
            if left <= 0 or time.monotonic() - start > self.ctx.settings.time_budget_s - 20:
                break
            jid = job_id("open", company.email.lower())
            try:
                if not self.ctx.store.get_job(jid):
                    self.ctx.store.upsert_jobs([self._job_for(company, p.open_application_role)])
                if not self.ctx.store.get_application(jid):
                    self.preparer.prepare(jid, start + self.ctx.settings.hard_limit_s - 10)  # leave time to send
                self.applier.apply(jid)
                sent.append(company.name)
                left -= 1
            except Exception as e:  # noqa: BLE001 - one company must not stop the others
                errors.append(f"{company.name}: {e}")
                log.warning("open application to %s failed: %s", company.name, e)
        if sent:
            self.ctx.store.log("apply", f"Sent open applications to {', '.join(sent)}.")
        remaining = sum(1 for c in p.target_companies if not self._done(c))
        return {"sent": len(sent), "companies": sent, "errors": errors, "not_contacted_yet": remaining}

    # ---------- the to-do queue and the digest ----------
    def queue(self) -> list[dict]:
        """Prepared jobs that need you: no application email, so you submit them on the website."""
        out = []
        for j in self.ctx.store.list_jobs(status="prepared", limit=100):
            if j.apply_email:
                continue  # the agent can send these itself
            a = self.ctx.store.get_application(j.id)
            if a:
                out.append({"job": j.model_dump(exclude={"description"}), "score": a.score, "capped": a.capped, "cover_letter": a.cover_letter})
        return sorted(out, key=lambda x: x["score"], reverse=True)

    def daily_digest(self) -> dict:
        s = self.ctx.settings
        if not s.can_notify:
            return {"sent": False, "reason": "email is not configured"}
        if self.ctx.store.logged_today("digest"):
            return {"sent": False, "reason": "already sent today"}
        items = [q for q in self.queue() if q["score"] >= self.profiles.get().preferences.min_score_to_prepare]
        held = self.applier.held_back() if self.profiles.get().preferences.autopilot else []
        if not items and not held:
            return {"sent": False, "reason": "nothing waiting"}
        lines = [] if not items else [f"{len(items)} job(s) are ready for you to submit. The cover letter and tailored resume are done; "
                 "open the dashboard's Queue to copy them.", ""]
        for q in items[:15]:
            j = q["job"]
            lines += [f"- {j['title']} at {j['company']} (score {q['score']})", f"  Apply: {j['apply_url'] or j['url']}"]
        if held:
            lines += ["", f"{len(held)} more ask for an email to an address that doesn't match the company's name or website. "
                          "Check the address before you send:"]
            for job, score in held[:15]:
                lines += [f"- {job.title} at {job.company} (score {score}): {job.apply_email}"]
                lines += [f"  {s.app_url.rstrip('/')}/jobs/{job.id}"] if s.app_url else []
        if s.app_url:
            lines += ["", f"Queue: {s.app_url.rstrip('/')}/queue"]
        me = s.notify_email or s.smtp_user or self.profiles.get().resume.email()
        msg = mailer.build_text_message(s, me, f"ApplyPilot: {len(items) + len(held)} job(s) waiting for you", "\n".join(lines))
        try:
            self.ctx.send(s, msg)
        except Exception as e:  # noqa: BLE001
            raise AgentError(f"digest email failed: {e}") from e
        self.ctx.store.log("digest", f"Emailed you a list of {len(items) + len(held)} job(s) to submit.")
        return {"sent": True, "jobs": len(items) + len(held)}

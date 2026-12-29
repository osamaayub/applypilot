"""The agent: one object that wires the services together.

    Finder    find jobs        (sources -> filters -> store)
    Preparer  prepare a job    (AI match, cover letter, tailoring -> honesty checks -> store)
    Applier   apply            (email only when the posting asks for it, exactly once, within the cap)
    Outreach  open applications to your company list, the to-do queue and its daily digest

Routes and crons talk to this facade; each service can also be used and tested on its own."""

from app.core.config import Settings
from app.infra import mailer
from app.infra.sources import fetch_all
from app.infra.store import Store
from app.services.applier import Applier
from app.services.context import AgentError, Context
from app.services.finder import Finder
from app.services.outreach import Outreach
from app.services.preparer import Preparer
from app.services.profiles import Profiles

__all__ = ["Agent", "AgentError"]


class Agent:
    def __init__(self, store: Store, chains: dict | None, settings: Settings, fetch=fetch_all, send=mailer.send) -> None:
        self.ctx = Context(store=store, chains=chains, settings=settings, fetch=fetch, send=send)
        self.profiles = Profiles(self.ctx)
        self.finder = Finder(self.ctx, self.profiles)
        self.preparer = Preparer(self.ctx, self.profiles)
        self.applier = Applier(self.ctx, self.profiles, self.preparer)
        self.outreach = Outreach(self.ctx, self.profiles, self.preparer, self.applier)

    # shared state, settable in tests (agent.chains = ..., agent.send = ...)
    store = property(lambda self: self.ctx.store)
    chains = property(lambda self: self.ctx.chains, lambda self, v: setattr(self.ctx, "chains", v))
    s = property(lambda self: self.ctx.settings, lambda self, v: setattr(self.ctx, "settings", v))
    fetch = property(lambda self: self.ctx.fetch, lambda self, v: setattr(self.ctx, "fetch", v))
    send = property(lambda self: self.ctx.send, lambda self, v: setattr(self.ctx, "send", v))
    lookup_email = property(lambda self: self.ctx.lookup_email, lambda self, v: setattr(self.ctx, "lookup_email", v))
    read_site = property(lambda self: self.ctx.read_site, lambda self, v: setattr(self.ctx, "read_site", v))

    def profile(self):
        return self.profiles.get()

    def refresh(self) -> dict:
        return self.finder.refresh()

    def import_job(self, *a, **kw):
        return self.finder.import_job(*a, **kw)

    def prepare(self, job_id: str):
        return self.preparer.prepare(job_id)

    def update_letter(self, job_id: str, text: str):
        return self.preparer.update_letter(job_id, text)

    def resume_pdf(self, job_id: str | None) -> bytes:
        return self.preparer.resume_pdf(job_id)

    def daily_prepare(self, max_jobs: int = 4) -> dict:
        return self.preparer.daily_prepare(max_jobs)

    def apply(self, job_id: str):
        return self.applier.apply(job_id)

    def mark_applied(self, job_id: str):
        return self.applier.mark_applied(job_id)

    def mark_not_sent(self, job_id: str):
        return self.applier.mark_not_sent(job_id)

    def skip(self, job_id: str) -> None:
        self.applier.skip(job_id)

    def daily_apply(self) -> dict:
        return self.applier.daily_apply()

    def daily_outreach(self) -> dict:
        """Cron step 4: open applications first (they use the cap), then the digest of jobs waiting for you."""
        opened = self.outreach.daily_open_applications()
        try:
            digest = self.outreach.daily_digest()
        except AgentError as e:
            digest = {"sent": False, "reason": str(e)}
        return {"open_applications": opened, "digest": digest}

    def queue(self) -> list[dict]:
        return self.outreach.queue()

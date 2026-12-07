"""Job sources. Each module reads one public, documented feed and returns normalized Jobs.

LinkedIn, Indeed and Upwork are not here on purpose: their terms forbid automated reading, so those jobs
come in through POST /api/jobs/import (paste the link and the text). To add a board, write a module with a
fetch(client) -> list[Job] function and register it in fetch_all."""

import logging
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor

import httpx

from app.domain.models import Job, Preferences
from app.infra.sources import arbeitnow, ats, himalayas, jobicy, remoteok, remotive, weworkremotely
from app.infra.sources.base import apply_email, job_id

__all__ = ["fetch_all", "apply_email", "job_id"]
log = logging.getLogger("applypilot.sources")


def fetch_all(prefs: Preferences, client: httpx.Client | None = None) -> tuple[list[Job], dict[str, str]]:
    """All sources in parallel. One broken source never stops the others; its error is reported."""
    own = client is None
    client = client or httpx.Client()
    tasks: dict[str, Callable[[], list[Job]]] = {
        "RemoteOK": lambda: remoteok.fetch(client),
        "Remotive": lambda: remotive.fetch(client),
        "Arbeitnow": lambda: arbeitnow.fetch(client),
        "We Work Remotely": lambda: weworkremotely.fetch(client),
        "Himalayas": lambda: himalayas.fetch(client),
        "Jobicy": lambda: jobicy.fetch(client),
    }
    for t in prefs.companies_greenhouse:
        tasks[f"Greenhouse ({t})"] = lambda t=t: ats.greenhouse(client, t)
    for t in prefs.companies_lever:
        tasks[f"Lever ({t})"] = lambda t=t: ats.lever(client, t)
    for t in prefs.companies_ashby:
        tasks[f"Ashby ({t})"] = lambda t=t: ats.ashby(client, t)
    jobs: list[Job] = []
    report: dict[str, str] = {}
    try:
        with ThreadPoolExecutor(max_workers=8) as ex:
            futures = {name: ex.submit(fn) for name, fn in tasks.items()}
            for name, fut in futures.items():
                try:
                    got = fut.result(timeout=25)
                    jobs += got
                    report[name] = f"{len(got)} jobs"
                except Exception as e:  # noqa: BLE001 - report and carry on
                    log.warning("source %s failed: %s", name, e)
                    report[name] = f"error: {type(e).__name__}"
    finally:
        if own:
            client.close()
    return jobs, report

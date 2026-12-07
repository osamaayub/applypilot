"""ApplyPilot API.

    api/      HTTP: routes and dependencies (auth, the agent)
    services/ the agent's steps: find, prepare, apply
    domain/   pure rules: models, honesty checks, scoring, filters (no I/O)
    infra/    the outside world: Postgres, Groq via LangChain, job boards, SMTP, PDF
    core/     settings and security helpers

Every route needs the frontend's Vercel OIDC token, except /api/health (public, no secrets) and
/api/cron/* (Vercel Cron's CRON_SECRET)."""

import logging

from fastapi import FastAPI

from app.api.routes import cron, health, jobs, profile
from app.core.config import get_settings

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")


def create_app() -> FastAPI:
    prod = bool(get_settings().oidc_issuer)
    app = FastAPI(title="ApplyPilot API", version="1.1.0", docs_url=None if prod else "/docs", redoc_url=None)
    for r in (health.router, profile.router, jobs.router, cron.router):
        app.include_router(r)
    return app


app = create_app()

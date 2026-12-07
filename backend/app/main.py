"""FastAPI app. Every route needs the frontend's Vercel OIDC token, except /api/health and the
/api/cron/* routes, which need Vercel Cron's CRON_SECRET instead."""

import hmac
import logging
from contextlib import asynccontextmanager
from typing import Annotated

from fastapi import Depends, FastAPI, Header, HTTPException, Request, Response
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel, Field

from app.agent import Agent, AgentError
from app.config import get_settings
from app.models import ImportRequest, Profile
from app.security import OidcVerifier, Unauthorized, bearer

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")


def build_agent() -> Agent:
    from app.llm import chains, chat_model
    from app.store import MemoryStore, PgStore

    s = get_settings()
    store = PgStore(s.database_url.replace("postgresql+psycopg://", "postgresql://")) if s.database_url else MemoryStore()
    return Agent(store=store, chains=chains(chat_model(s)), settings=s)


def build_auth():
    s = get_settings()
    if s.oidc_issuer and s.oidc_audience and s.oidc_project:
        return OidcVerifier(issuer=s.oidc_issuer, audience=s.oidc_audience, project=s.oidc_project)
    logging.getLogger("applypilot").warning("OIDC_* not set: the API accepts any caller (local dev only)")
    return None


@asynccontextmanager
async def lifespan(app: FastAPI):
    yield


app = FastAPI(title="ApplyPilot API", version="1.0.0", lifespan=lifespan, docs_url=None if get_settings().oidc_issuer else "/docs", redoc_url=None)


def agent(request: Request) -> Agent:
    if not getattr(request.app.state, "agent", None):  # built on first use; tests inject their own
        request.app.state.agent = build_agent()
    return request.app.state.agent


def caller(request: Request, authorization: Annotated[str | None, Header()] = None) -> None:
    if not hasattr(request.app.state, "auth"):
        request.app.state.auth = build_auth()
    verify = request.app.state.auth
    if verify is None:
        return
    try:
        verify(bearer(authorization))
    except Unauthorized:
        raise HTTPException(401, "This API only accepts requests from the ApplyPilot app")


def cron(request: Request, authorization: Annotated[str | None, Header()] = None) -> None:
    secret = getattr(request.app.state, "cron_secret", None) or get_settings().cron_secret
    if not secret or not hmac.compare_digest(authorization or "", f"Bearer {secret}"):
        raise HTTPException(401, "cron only")


Auth = Depends(caller)
A = Annotated[Agent, Depends(agent)]


def _err(e: AgentError) -> HTTPException:
    msg = str(e)
    return HTTPException(404 if "not found" in msg else 409 if "already" in msg else 400, msg)


@app.get("/api/health")
def health():
    s = get_settings()
    return {"status": "ok", "model": f"{s.llm_provider}:{s.model}", "email": s.email_ready}


@app.get("/api/profile", dependencies=[Auth])
async def get_profile(a: A):
    return await run_in_threadpool(a.profile)


@app.put("/api/profile", dependencies=[Auth])
async def put_profile(p: Profile, a: A):
    await run_in_threadpool(a.store.save_profile, p)
    return p


@app.get("/api/status", dependencies=[Auth])
async def status(a: A):
    s = get_settings()
    jobs = await run_in_threadpool(a.store.list_jobs, None, 1000)
    counts: dict[str, int] = {}
    for j in jobs:
        counts[j.status] = counts.get(j.status, 0) + 1
    p = await run_in_threadpool(a.profile)
    return {"counts": counts, "email_ready": s.email_ready, "autopilot": p.preferences.autopilot,
            "applied_today": await run_in_threadpool(a.store.applied_today), "events": await run_in_threadpool(a.store.events, 20)}


@app.post("/api/jobs/refresh", dependencies=[Auth])
async def refresh(a: A):
    return await run_in_threadpool(a.refresh)


@app.post("/api/agent/prepare-top", dependencies=[Auth])
async def prepare_top(a: A):
    """The dashboard's "Prepare top matches" button: same as the daily cron step."""
    return await run_in_threadpool(a.daily_prepare, 3)


@app.get("/api/jobs", dependencies=[Auth])
async def jobs(a: A, status: str | None = None):
    js = await run_in_threadpool(a.store.list_jobs, status, 300)
    return [j.model_dump(exclude={"description"}) | {"has_email": bool(j.apply_email)} for j in js]


@app.post("/api/jobs/import", dependencies=[Auth])
async def import_job(req: ImportRequest, a: A):
    return await run_in_threadpool(a.import_job, req.title, req.company, req.url, req.location, req.apply_email, req.description)


@app.get("/api/jobs/{job_id}", dependencies=[Auth])
async def job(job_id: str, a: A):
    j = await run_in_threadpool(a.store.get_job, job_id)
    if not j:
        raise HTTPException(404, "job not found")
    return {"job": j, "application": await run_in_threadpool(a.store.get_application, job_id)}


@app.post("/api/jobs/{job_id}/prepare", dependencies=[Auth])
async def prepare(job_id: str, a: A):
    try:
        return await run_in_threadpool(a.prepare, job_id)
    except AgentError as e:
        raise _err(e)
    except Exception as e:  # noqa: BLE001
        logging.getLogger("applypilot").exception("prepare failed")
        raise HTTPException(502, f"The AI request failed, please try again ({type(e).__name__})")


class LetterIn(BaseModel):
    cover_letter: str = Field(min_length=50, max_length=6000)


@app.put("/api/jobs/{job_id}/letter", dependencies=[Auth])
async def letter(job_id: str, body: LetterIn, a: A):
    try:
        return await run_in_threadpool(a.update_letter, job_id, body.cover_letter)
    except AgentError as e:
        raise _err(e)


@app.post("/api/jobs/{job_id}/apply", dependencies=[Auth])
async def apply(job_id: str, a: A):
    try:
        return await run_in_threadpool(a.apply, job_id)
    except AgentError as e:
        raise _err(e)


@app.post("/api/jobs/{job_id}/mark-applied", dependencies=[Auth])
async def mark_applied(job_id: str, a: A):
    try:
        return await run_in_threadpool(a.mark_applied, job_id)
    except AgentError as e:
        raise _err(e)


@app.post("/api/jobs/{job_id}/skip", dependencies=[Auth])
async def skip(job_id: str, a: A):
    await run_in_threadpool(a.skip, job_id)
    return {"ok": True}


@app.get("/api/jobs/{job_id}/resume.pdf", dependencies=[Auth])
async def resume_pdf(job_id: str, a: A):
    data = await run_in_threadpool(a.resume_pdf, None if job_id == "base" else job_id)
    return Response(data, media_type="application/pdf", headers={"Content-Disposition": 'inline; filename="resume.pdf"'})


# ---------- Vercel Cron (each step fits in one 60 s function) ----------
@app.get("/api/cron/refresh", dependencies=[Depends(cron)])
async def cron_refresh(a: A):
    return await run_in_threadpool(a.refresh)


@app.get("/api/cron/prepare", dependencies=[Depends(cron)])
async def cron_prepare(a: A):
    return await run_in_threadpool(a.daily_prepare)


@app.get("/api/cron/apply", dependencies=[Depends(cron)])
async def cron_apply(a: A):
    return await run_in_threadpool(a.daily_apply)

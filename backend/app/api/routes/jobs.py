import logging

from fastapi import APIRouter, Depends, HTTPException, Response
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel, Field

from app.api.deps import AgentDep, frontend_only, signed_in, http_error
from app.domain.models import ImportRequest
from app.infra.llm import is_rate_limit
from app.services.agent import AgentError

router = APIRouter(prefix="/api", dependencies=[Depends(frontend_only), Depends(signed_in)])
log = logging.getLogger("applypilot")


@router.post("/jobs/refresh")
async def refresh(a: AgentDep):
    return await run_in_threadpool(a.refresh)


@router.post("/agent/prepare-top")
async def prepare_top(a: AgentDep):
    """The dashboard's "Prepare top matches" button: same as the daily cron step."""
    return await run_in_threadpool(a.daily_prepare, 3)


@router.get("/queue")
async def queue(a: AgentDep):
    """Prepared jobs you submit yourself on the website (no application email), best first."""
    return await run_in_threadpool(a.queue)


@router.post("/agent/outreach")
async def outreach_now(a: AgentDep):
    """The settings page's "Send open applications now": same as the daily cron step 4."""
    return await run_in_threadpool(a.daily_outreach)


@router.get("/jobs")
async def jobs(a: AgentDep, status: str | None = None):
    js = await run_in_threadpool(a.store.list_jobs, status, 300)
    return [j.model_dump(exclude={"description"}) | {"has_email": bool(j.apply_email)} for j in js]


@router.post("/jobs/import")
async def import_job(req: ImportRequest, a: AgentDep):
    return await run_in_threadpool(a.import_job, req.title, req.company, req.url, req.location, req.apply_email, req.description)


@router.get("/jobs/{job_id}")
async def job(job_id: str, a: AgentDep):
    j = await run_in_threadpool(a.store.get_job, job_id)
    if not j:
        raise HTTPException(404, "job not found")
    return {"job": j, "application": await run_in_threadpool(a.store.get_application, job_id)}


@router.post("/jobs/{job_id}/prepare")
async def prepare(job_id: str, a: AgentDep):
    try:
        return await run_in_threadpool(a.prepare, job_id)
    except AgentError as e:
        raise http_error(e)
    except Exception as e:  # noqa: BLE001
        log.exception("prepare failed")
        if is_rate_limit(e):
            raise HTTPException(429, "Groq's free limit for this minute is used up. Please wait a minute and try again.")
        raise HTTPException(502, f"The AI request failed, please try again ({type(e).__name__})")


class LetterIn(BaseModel):
    cover_letter: str = Field(min_length=50, max_length=6000)


@router.put("/jobs/{job_id}/letter")
async def letter(job_id: str, body: LetterIn, a: AgentDep):
    try:
        return await run_in_threadpool(a.update_letter, job_id, body.cover_letter)
    except AgentError as e:
        raise http_error(e)


@router.post("/jobs/{job_id}/apply")
async def apply(job_id: str, a: AgentDep):
    try:
        return await run_in_threadpool(a.apply, job_id)
    except AgentError as e:
        raise http_error(e)


@router.post("/jobs/{job_id}/mark-applied")
async def mark_applied(job_id: str, a: AgentDep):
    try:
        return await run_in_threadpool(a.mark_applied, job_id)
    except AgentError as e:
        raise http_error(e)


@router.post("/jobs/{job_id}/not-sent")
async def not_sent(job_id: str, a: AgentDep):
    try:
        return await run_in_threadpool(a.mark_not_sent, job_id)
    except AgentError as e:
        raise http_error(e)


@router.post("/jobs/{job_id}/skip")
async def skip(job_id: str, a: AgentDep):
    try:
        await run_in_threadpool(a.skip, job_id)
    except AgentError as e:
        raise http_error(e)
    return {"ok": True}


@router.get("/jobs/{job_id}/resume.pdf")
async def resume_pdf(job_id: str, a: AgentDep):
    data = await run_in_threadpool(a.resume_pdf, None if job_id == "base" else job_id)
    return Response(data, media_type="application/pdf", headers={"Content-Disposition": 'inline; filename="resume.pdf"'})

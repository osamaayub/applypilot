from fastapi import APIRouter, Depends
from fastapi.concurrency import run_in_threadpool

from app.api.deps import AgentDep, frontend_only, signed_in
from app.domain.models import Profile

router = APIRouter(prefix="/api", dependencies=[Depends(frontend_only), Depends(signed_in)])


@router.get("/profile")
async def get_profile(a: AgentDep):
    return await run_in_threadpool(a.profile)


@router.put("/profile")
async def put_profile(p: Profile, a: AgentDep):
    return await run_in_threadpool(a.profiles.save, p)


@router.get("/status")
async def status(a: AgentDep):
    jobs = await run_in_threadpool(a.store.list_jobs, None, 1000)
    counts: dict[str, int] = {}
    for j in jobs:
        counts[j.status] = counts.get(j.status, 0) + 1
    p = await run_in_threadpool(a.profile)
    return {"counts": counts, "email_ready": a.s.email_ready, "ai_ready": a.chains is not None, "autopilot": p.preferences.autopilot,
            "applied_today": await run_in_threadpool(a.store.applied_today), "events": await run_in_threadpool(a.store.events, 20)}

"""Vercel Cron (backend/vercel.json). Each step is its own request so each fits in one 60 s function."""

from fastapi import APIRouter, Depends
from fastapi.concurrency import run_in_threadpool

from app.api.deps import AgentDep, cron_only

router = APIRouter(prefix="/api/cron", dependencies=[Depends(cron_only)])


@router.get("/refresh")
async def cron_refresh(a: AgentDep):
    return await run_in_threadpool(a.refresh)


@router.get("/prepare")
async def cron_prepare(a: AgentDep):
    return await run_in_threadpool(a.daily_prepare)


@router.get("/apply")
async def cron_apply(a: AgentDep):
    return await run_in_threadpool(a.daily_apply)


@router.get("/outreach")
async def cron_outreach(a: AgentDep):
    return await run_in_threadpool(a.daily_outreach)

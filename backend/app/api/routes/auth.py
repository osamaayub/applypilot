"""Sign-up (first account only) and sign-in. These need the frontend's OIDC token but no session."""

from typing import Annotated

from fastapi import APIRouter, Depends, Header, HTTPException
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel, Field

from app.api.deps import AuthDep, UserDep, frontend_only
from app.services.auth import AuthError, Session

router = APIRouter(prefix="/api/auth", dependencies=[Depends(frontend_only)])


class Credentials(BaseModel):
    email: str = Field(min_length=3, max_length=254)
    password: str = Field(min_length=1, max_length=200)


def _out(s: Session) -> dict:
    return {"token": s.token, "expires_at": s.expires_at.isoformat(), "email": s.email}


@router.get("/status")
async def status(auth: AuthDep):
    return {"signup_open": await run_in_threadpool(auth.signup_open)}


@router.post("/signup", status_code=201)
async def signup(c: Credentials, auth: AuthDep):
    try:
        return _out(await run_in_threadpool(auth.signup, c.email, c.password))
    except AuthError as e:
        raise HTTPException(e.status, str(e))


@router.post("/login")
async def login(c: Credentials, auth: AuthDep):
    try:
        return _out(await run_in_threadpool(auth.login, c.email, c.password))
    except AuthError as e:
        raise HTTPException(e.status, str(e))


@router.post("/logout")
async def logout(auth: AuthDep, x_session_token: Annotated[str | None, Header()] = None):
    await run_in_threadpool(auth.logout, x_session_token)
    return {"ok": True}


@router.get("/me")
async def me(user: UserDep):
    return {"email": user["email"]}

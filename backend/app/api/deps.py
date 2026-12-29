"""FastAPI dependencies: the agent (built once, on first use) and caller authentication.

Three layers: frontend_only (the request comes from the ApplyPilot frontend, Vercel OIDC), signed_in (the
person using it has signed in: X-Session-Token) and cron_only (Vercel Cron's CRON_SECRET)."""

import hmac
import logging
import threading
from typing import Annotated

from fastapi import Depends, Header, HTTPException, Request

from app.core.config import get_settings
from app.core.security import OidcVerifier, Unauthorized, bearer
from app.services.agent import Agent, AgentError
from app.services.auth import Auth

log = logging.getLogger("applypilot")


def build_agent() -> Agent:
    from app.infra.llm import chains, chat_model
    from app.infra.store import MemoryStore, PgStore

    s = get_settings()
    store = PgStore(s.database_url.replace("postgresql+psycopg://", "postgresql://")) if s.database_url else MemoryStore()
    if not s.database_url:
        log.warning("DATABASE_URL not set: using the in-memory store (local dev only)")
    return Agent(store=store, chains=chains(chat_model(s)) if s.ai_ready else None, settings=s)


def _refuse(_token: str | None) -> dict:
    raise HTTPException(503, "Caller authentication is not configured: set OIDC_ISSUER, OIDC_AUDIENCE and OIDC_PROJECT in Vercel")


def build_auth():
    s = get_settings()
    if s.oidc_state == "broken":
        log.error("OIDC_* is missing or incomplete: refusing every request")
        return _refuse
    if s.oidc_state == "on":
        return OidcVerifier(issuer=s.oidc_issuer, audience=s.oidc_audience, project=s.oidc_project)
    log.warning("OIDC_* not set: the API accepts any caller (local dev only)")
    return None


_building = threading.Lock()


def get_agent(request: Request) -> Agent:
    if not getattr(request.app.state, "agent", None):  # tests inject their own
        with _building:
            if not getattr(request.app.state, "agent", None):
                request.app.state.agent = build_agent()
    return request.app.state.agent


def frontend_only(request: Request, authorization: Annotated[str | None, Header()] = None) -> None:
    """Only the ApplyPilot frontend (its Vercel OIDC token) may call the API."""
    if not hasattr(request.app.state, "auth"):
        request.app.state.auth = build_auth()
    verify = request.app.state.auth
    if verify is None:
        return
    try:
        verify(bearer(authorization))
    except Unauthorized:
        raise HTTPException(401, "This API only accepts requests from the ApplyPilot app")


def cron_only(request: Request, authorization: Annotated[str | None, Header()] = None) -> None:
    """Vercel Cron sends Authorization: Bearer $CRON_SECRET. The frontend's token is not enough."""
    secret = getattr(request.app.state, "cron_secret", None) or get_settings().cron_secret
    if not secret or not hmac.compare_digest((authorization or "").encode(), f"Bearer {secret}".encode()):
        raise HTTPException(401, "cron only")


AgentDep = Annotated[Agent, Depends(get_agent)]


def get_auth(a: AgentDep) -> Auth:
    return Auth(a.store)


AuthDep = Annotated[Auth, Depends(get_auth)]


def signed_in(auth: AuthDep, x_session_token: Annotated[str | None, Header()] = None) -> dict:
    """The owner's session, from the token the frontend keeps in an httpOnly cookie."""
    user = auth.me(x_session_token)
    if not user:
        raise HTTPException(401, "Please sign in")
    return user


UserDep = Annotated[dict, Depends(signed_in)]


def http_error(e: AgentError) -> HTTPException:
    msg = str(e)
    code = 404 if "not found" in msg else 409 if "already" in msg else 503 if "not configured" in msg else 400
    return HTTPException(code, msg)

"""FastAPI dependencies: the agent (built once, on first use) and the two kinds of caller authentication."""

import hmac
import logging
from typing import Annotated

from fastapi import Depends, Header, HTTPException, Request

from app.core.config import get_settings
from app.core.security import OidcVerifier, Unauthorized, bearer
from app.services.agent import Agent, AgentError

log = logging.getLogger("applypilot")


def build_agent() -> Agent:
    from app.infra.llm import chains, chat_model
    from app.infra.store import MemoryStore, PgStore

    s = get_settings()
    store = PgStore(s.database_url.replace("postgresql+psycopg://", "postgresql://")) if s.database_url else MemoryStore()
    if not s.database_url:
        log.warning("DATABASE_URL not set: using the in-memory store (local dev only)")
    return Agent(store=store, chains=chains(chat_model(s)) if s.ai_ready else None, settings=s)


def build_auth() -> OidcVerifier | None:
    s = get_settings()
    if s.oidc_issuer and s.oidc_audience and s.oidc_project:
        return OidcVerifier(issuer=s.oidc_issuer, audience=s.oidc_audience, project=s.oidc_project)
    log.warning("OIDC_* not set: the API accepts any caller (local dev only)")
    return None


def get_agent(request: Request) -> Agent:
    if not getattr(request.app.state, "agent", None):  # tests inject their own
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
    if not secret or not hmac.compare_digest(authorization or "", f"Bearer {secret}"):
        raise HTTPException(401, "cron only")


AgentDep = Annotated[Agent, Depends(get_agent)]


def http_error(e: AgentError) -> HTTPException:
    msg = str(e)
    code = 404 if "not found" in msg else 409 if "already" in msg else 503 if "not configured" in msg else 400
    return HTTPException(code, msg)

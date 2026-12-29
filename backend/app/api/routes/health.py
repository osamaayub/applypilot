from fastapi import APIRouter

from app.core.config import get_settings

router = APIRouter()


@router.get("/api/health")
def health():
    """Public. Says what is configured, never any value."""
    s = get_settings()
    return {"status": "ok", "model": f"{s.llm_provider}:{s.model}", "ai": s.ai_ready, "email": s.email_ready, "database": bool(s.database_url),
            "auth": s.oidc_state}

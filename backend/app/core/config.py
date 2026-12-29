"""Settings from the environment. Nothing here is required at boot, so /api/health always answers and
says what's missing; features that need a value (AI, email, database) refuse with a clear message instead."""

from functools import lru_cache
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

DEFAULT_MODELS = {"groq": "openai/gpt-oss-120b", "gemini": "gemini-2.5-flash", "ollama": "qwen2.5:7b"}


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str | None = Field(default=None, description="postgresql://... ; unset = in-memory store (local dev only)")

    llm_provider: Literal["groq", "gemini", "ollama"] = "groq"  # all free
    llm_model: str | None = None
    groq_api_key: str | None = None
    google_api_key: str | None = None
    ollama_base_url: str = "http://localhost:11434"

    # Email applications. Unset = the agent never sends anything (it still prepares documents).
    smtp_host: str = "smtp.gmail.com"
    smtp_port: int = 465
    smtp_user: str | None = None  # your Gmail address
    smtp_password: str | None = None  # a Gmail *app password*, never your normal password
    sender_name: str = ""  # empty = the name on your resume

    # Caller authentication (Vercel OIDC): only the frontend project may call the API.
    oidc_issuer: str | None = None
    oidc_audience: str | None = None
    oidc_project: str | None = None
    # Vercel Cron sends "Authorization: Bearer $CRON_SECRET" to the /api/cron/* routes.
    cron_secret: str | None = None

    app_url: str = "https://applypilot-osamaayub.vercel.app"  # the dashboard, linked from the daily digest email

    time_budget_s: float = 45.0  # stop starting new AI work after this many seconds (Vercel limit is 60)
    hard_limit_s: float = 54.0  # no AI attempt may start that could still be running after this

    vercel: str | None = None  # set by Vercel ("1"); there the API refuses to run without caller authentication

    @property
    def oidc_state(self) -> Literal["on", "off", "broken"]:
        """off is for local dev only. A partly filled-in configuration is a mistake, never a reason to accept anyone."""
        given = [bool(v) for v in (self.oidc_issuer, self.oidc_audience, self.oidc_project)]
        return "on" if all(given) else "broken" if any(given) or self.vercel else "off"

    @property
    def ai_ready(self) -> bool:
        return self.llm_provider == "ollama" or bool(self.groq_api_key if self.llm_provider == "groq" else self.google_api_key)

    @property
    def model(self) -> str:
        return self.llm_model or DEFAULT_MODELS[self.llm_provider]

    @property
    def email_ready(self) -> bool:
        return bool(self.smtp_user and self.smtp_password)


@lru_cache
def get_settings() -> Settings:
    return Settings()

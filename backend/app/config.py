"""Settings from the environment. A missing required value fails at boot, not on the first request."""

from functools import lru_cache
from typing import Literal

from pydantic import Field, model_validator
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

    time_budget_s: float = 45.0  # stop starting new AI work after this many seconds (Vercel limit is 60)

    @model_validator(mode="after")
    def _key_present(self) -> "Settings":
        if self.llm_provider == "groq" and not self.groq_api_key:
            raise ValueError("LLM_PROVIDER=groq needs GROQ_API_KEY")
        if self.llm_provider == "gemini" and not self.google_api_key:
            raise ValueError("LLM_PROVIDER=gemini needs GOOGLE_API_KEY")
        return self

    @property
    def model(self) -> str:
        return self.llm_model or DEFAULT_MODELS[self.llm_provider]

    @property
    def email_ready(self) -> bool:
        return bool(self.smtp_user and self.smtp_password)


@lru_cache
def get_settings() -> Settings:
    return Settings()

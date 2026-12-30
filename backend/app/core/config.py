from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

DEV_SECRET = "dev-only-secret-change-me-dev-only-secret"  # noqa: S105


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=(".env", "../.env"), extra="ignore")

    environment: Literal["development", "test", "production"] = "development"
    database_url: str = "postgresql+psycopg://sp:sp@localhost:5432/supportpilot"
    secret_key: SecretStr = SecretStr(DEV_SECRET)
    allowed_origins: str = "http://localhost:5173,http://localhost:8080"
    frontend_url: str = "http://localhost:5173"
    cookie_secure: bool = False
    access_token_minutes: int = 15
    refresh_token_days: int = 14
    password_reset_minutes: int = 30
    default_tenant_slug: str = "acme"
    rate_limit_enabled: bool = True
    trust_proxy_headers: bool = False

    ai_provider: Literal["auto", "openai", "mock"] = "auto"
    openai_api_key: SecretStr | None = None
    openai_base_url: str | None = None
    chat_model: str = "gpt-6-luna"
    chat_reasoning_effort: str = "low"  # empty to omit for models without reasoning
    embedding_model: str = "text-embedding-3-small"
    embedding_dimensions: int = 1536
    llm_timeout_seconds: float = 30
    llm_max_retries: int = 2

    upload_dir: Path = Path("var/uploads")
    outbox_dir: Path = Path("var/outbox")
    max_upload_mb: int = 10
    max_pdf_pages: int = 500
    chunk_size_tokens: int = 400
    chunk_overlap_tokens: int = 60
    rag_top_k: int = 4
    rag_candidates: int = 20
    rag_min_score: float | None = None
    rag_hybrid: bool = True
    reranker: Literal["none", "bge"] = "none"
    reranker_model: str = "BAAI/bge-reranker-base"

    smtp_host: str | None = None
    smtp_port: int = 587
    smtp_user: str | None = None
    smtp_password: SecretStr | None = None
    smtp_from: str = "support@example.com"

    langfuse_public_key: str | None = None
    langfuse_secret_key: SecretStr | None = None
    langfuse_host: str = "https://cloud.langfuse.com"
    log_level: str = "INFO"

    @property
    def origins(self) -> list[str]:
        return [o.strip().rstrip("/") for o in self.allowed_origins.split(",") if o.strip()]

    @property
    def provider_name(self) -> Literal["openai", "mock"]:
        if self.ai_provider == "auto":
            return "openai" if self.openai_api_key and self.openai_api_key.get_secret_value() else "mock"
        return self.ai_provider

    @model_validator(mode="after")
    def _check(self) -> "Settings":
        if self.chunk_overlap_tokens >= self.chunk_size_tokens:
            raise ValueError("CHUNK_OVERLAP_TOKENS must be smaller than CHUNK_SIZE_TOKENS")
        if self.embedding_dimensions != 1536:
            raise ValueError("The schema uses vector(1536); changing it requires a migration")
        if self.provider_name == "openai" and not (self.openai_api_key and self.openai_api_key.get_secret_value()):
            raise ValueError("AI_PROVIDER=openai requires OPENAI_API_KEY")
        if self.environment == "production":
            secret = self.secret_key.get_secret_value()
            if secret == DEV_SECRET or len(secret) < 32:
                raise ValueError("Set a random SECRET_KEY of at least 32 characters in production")
            if not self.cookie_secure:
                raise ValueError("COOKIE_SECURE must be true in production")
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()

from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parents[2]


def normalize_psycopg_url(url: str) -> str:
    """Normalize a Postgres URL to use the psycopg (v3) SQLAlchemy dialect."""
    if url.startswith("postgresql+psycopg://"):
        return url
    if url.startswith("postgres://"):
        return "postgresql+psycopg://" + url[len("postgres://") :]
    if url.startswith("postgresql://"):
        return "postgresql+psycopg://" + url[len("postgresql://") :]
    return url


class Settings(BaseSettings):
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"
    database_url: str = ""
    database_url_unpooled: str = ""
    enable_demo_reset: bool = False
    llm_api_key: str = ""
    llm_base_url: str = "https://api.openai.com/v1"
    openai_api_key: str = ""
    anthropic_api_key: str = ""
    groq_api_key: str = ""
    judge_model: str = "openai/gpt-oss-safeguard-20b"
    judge_api_key: str = ""
    judge_base_url: str = "https://api.groq.com/openai/v1"
    auth_secret: str = "dev-insecure-secret-change-in-prod"

    model_config = SettingsConfigDict(
        env_file=BACKEND_DIR / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    @property
    def allowed_origins(self) -> list[str]:
        return [
            origin.strip()
            for origin in self.cors_origins.split(",")
            if origin.strip()
        ]

    @property
    def sqlalchemy_database_url(self) -> str:
        if not self.database_url:
            raise RuntimeError("DATABASE_URL is not configured in the environment.")
        return normalize_psycopg_url(self.database_url)

    @property
    def alembic_database_url(self) -> str:
        raw_url = self.database_url_unpooled or self.database_url
        if not raw_url:
            raise RuntimeError(
                "DATABASE_URL_UNPOOLED (or DATABASE_URL) is not configured in the environment."
            )
        return normalize_psycopg_url(raw_url)


@lru_cache
def get_settings() -> Settings:
    return Settings()

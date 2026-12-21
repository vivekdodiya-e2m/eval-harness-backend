from fastapi.testclient import TestClient
from sqlalchemy import inspect

import app.models  # noqa: F401
from app.core.config import get_settings, normalize_psycopg_url
from app.db.base import Base
from app.db.session import get_engine
from app.main import app


EXPECTED_TABLES = {
    "models",
    "prompt_versions",
    "test_cases",
    "test_sets",
    "evaluation_runs",
    "case_results",
    "conversations",
    "chat_messages",
    "prompt_comparisons",
    "settings",
}


def test_normalize_psycopg_url() -> None:
    assert (
        normalize_psycopg_url("postgresql://user:pw@host/db?sslmode=require")
        == "postgresql+psycopg://user:pw@host/db?sslmode=require"
    )
    assert (
        normalize_psycopg_url("postgres://user:pw@host/db")
        == "postgresql+psycopg://user:pw@host/db"
    )
    assert (
        normalize_psycopg_url("postgresql+psycopg://user:pw@host/db")
        == "postgresql+psycopg://user:pw@host/db"
    )


def test_settings_load_database_urls() -> None:
    settings = get_settings()
    assert settings.sqlalchemy_database_url.startswith("postgresql+psycopg://")
    assert settings.alembic_database_url.startswith("postgresql+psycopg://")
    assert "-pooler" not in settings.alembic_database_url


def test_metadata_contains_expected_tables() -> None:
    assert EXPECTED_TABLES.issubset(Base.metadata.tables.keys())


def test_health_endpoint() -> None:
    client = TestClient(app)
    res = client.get("/health")
    assert res.status_code == 200
    assert res.json() == {"status": "ok"}


def test_health_db_endpoint() -> None:
    client = TestClient(app)
    res = client.get("/health/db")
    assert res.status_code == 200
    assert res.json() == {"status": "ok", "database": "connected"}


def test_migrated_tables_exist_in_postgres() -> None:
    inspector = inspect(get_engine())
    tables = set(inspector.get_table_names())
    assert EXPECTED_TABLES.issubset(tables)
    assert "alembic_version" in tables

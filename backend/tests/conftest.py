"""Pytest fixtures wired exclusively to MySQL 8.0 via TEST_DATABASE_URL."""

from __future__ import annotations

import os

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from app.config import get_settings, validate_mysql_url


TEST_DB_URL = validate_mysql_url(os.environ.get("TEST_DATABASE_URL", ""), "TEST_DATABASE_URL")
ADMIN_PASSWORD = os.environ.get("ADMIN_PASSWORD", "")
if not ADMIN_PASSWORD:
    raise RuntimeError(
        "ADMIN_PASSWORD is not set. Set ADMIN_PASSWORD as a session environment variable before running pytest."
    )

# Ensure the application points strictly at TEST_DATABASE_URL during tests.
os.environ["DATABASE_URL"] = TEST_DB_URL
get_settings.cache_clear()

from app import database  # noqa: E402
from app.main import app  # noqa: E402


@pytest.fixture(scope="session", autouse=True)
def _setup_schema():
    engine = database.get_engine()
    database.Base.metadata.drop_all(bind=engine)
    database.Base.metadata.create_all(bind=engine)
    yield
    database.Base.metadata.drop_all(bind=engine)
    engine.dispose()


@pytest.fixture(autouse=True)
def _clean_db():
    engine = database.get_engine()
    with engine.begin() as conn:
        conn.execute(text("SET FOREIGN_KEY_CHECKS = 0"))
        conn.execute(text("TRUNCATE TABLE ticket_comments"))
        conn.execute(text("TRUNCATE TABLE tickets"))
        conn.execute(text("TRUNCATE TABLE users"))
        conn.execute(text("SET FOREIGN_KEY_CHECKS = 1"))

    session_factory = database.get_session_factory()
    with session_factory() as db:
        database.seed_admin_user(db)


@pytest.fixture()
def client() -> TestClient:
    return TestClient(app)


@pytest.fixture()
def admin_password() -> str:
    return ADMIN_PASSWORD


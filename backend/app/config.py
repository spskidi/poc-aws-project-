"""Environment-driven application configuration.

All secrets and database URLs must come from environment variables.
TicketDesk requires MySQL 8.0 and intentionally provides no SQLite fallback.
"""

from __future__ import annotations

import os
import secrets
from dataclasses import dataclass
from functools import lru_cache


def _parse_bool(raw: str | None, default: bool = False) -> bool:
    if raw is None:
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


@dataclass(frozen=True)
class Settings:
    database_url: str
    admin_username: str
    admin_email: str
    admin_password: str | None
    secret_key: str
    session_ttl_hours: int
    cookie_name: str
    cookie_secure: bool


def validate_mysql_url(url: str, env_name: str) -> str:
    cleaned = url.strip()
    if not cleaned:
        raise RuntimeError(
            f"{env_name} is not set. TicketDesk requires MySQL 8.0; "
            f"set {env_name} as a session environment variable."
        )
    if not cleaned.startswith("mysql"):
        raise RuntimeError(
            f"{env_name} must be a MySQL SQLAlchemy URL (e.g. mysql+pymysql://...)."
        )
    return cleaned


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    raw_db_url = os.environ.get("DATABASE_URL", "")
    database_url = validate_mysql_url(raw_db_url, "DATABASE_URL")

    secret_key = os.environ.get("SECRET_KEY", "").strip()
    if not secret_key:
        # Ephemeral per-process signing key so no secret is ever hardcoded.
        secret_key = secrets.token_urlsafe(32)

    raw_ttl = os.environ.get("SESSION_TTL_HOURS", "12").strip()
    try:
        session_ttl_hours = max(1, int(raw_ttl))
    except ValueError as exc:
        raise RuntimeError("SESSION_TTL_HOURS must be a positive integer.") from exc

    return Settings(
        database_url=database_url,
        admin_username=os.environ.get("ADMIN_USERNAME", "admin").strip().lower() or "admin",
        admin_email=os.environ.get("ADMIN_EMAIL", "admin@ticketdesk.local").strip().lower()
        or "admin@ticketdesk.local",
        admin_password=os.environ.get("ADMIN_PASSWORD") or None,
        secret_key=secret_key,
        session_ttl_hours=session_ttl_hours,
        cookie_name="ticketdesk_session",
        cookie_secure=_parse_bool(os.environ.get("COOKIE_SECURE"), default=False),
    )

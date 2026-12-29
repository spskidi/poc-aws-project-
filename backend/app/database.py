"""SQLAlchemy 2.0 database engine, session management, and bootstrap helpers."""

from __future__ import annotations

import logging
import secrets
from collections.abc import Generator

from sqlalchemy import Engine, create_engine, inspect, select, text
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.config import get_settings

logger = logging.getLogger(__name__)


class Base(DeclarativeBase):
    """Base declarative class for all ORM models."""


_engine: Engine | None = None
_SessionLocal: sessionmaker[Session] | None = None


def create_mysql_engine(database_url: str) -> Engine:
    return create_engine(
        database_url,
        pool_pre_ping=True,
        pool_recycle=1800,
        future=True,
        connect_args={"charset": "utf8mb4"},
    )


def get_engine() -> Engine:
    global _engine, _SessionLocal
    if _engine is None:
        settings = get_settings()
        _engine = create_mysql_engine(settings.database_url)
        _SessionLocal = sessionmaker(bind=_engine, autoflush=False, autocommit=False, expire_on_commit=False)
    return _engine


def get_session_factory() -> sessionmaker[Session]:
    get_engine()
    assert _SessionLocal is not None
    return _SessionLocal


def get_db() -> Generator[Session, None, None]:
    session_factory = get_session_factory()
    db = session_factory()
    try:
        yield db
    finally:
        db.close()


def seed_admin_user(db: Session) -> None:
    """Idempotently ensure the initial admin account exists when ADMIN_PASSWORD is set."""
    from app.models import User, UserRole
    from app.security import hash_password

    settings = get_settings()
    if not settings.admin_password:
        logger.warning("ADMIN_PASSWORD is not set; skipping automatic admin user seed.")
        return

    existing = db.scalar(select(User).where(User.username == settings.admin_username))
    if existing is not None:
        return

    admin = User(
        username=settings.admin_username,
        email=settings.admin_email,
        full_name="System Administrator",
        role=UserRole.ADMIN.value,
        password_hash=hash_password(settings.admin_password),
        is_active=True,
    )
    db.add(admin)
    db.commit()


def init_db() -> None:
    """Create tables if missing and seed the initial admin account."""
    from app import models  # noqa: F401 - register ORM metadata

    engine = get_engine()
    Base.metadata.create_all(bind=engine)
    migrate_public_ticket_fields(engine)
    session_factory = get_session_factory()
    with session_factory() as db:
        seed_admin_user(db)


def migrate_public_ticket_fields(engine: Engine) -> None:
    """Add anonymous ticket tracking fields to an existing MySQL database."""
    inspector = inspect(engine)
    if "tickets" not in inspector.get_table_names():
        return

    columns = {column["name"]: column for column in inspector.get_columns("tickets")}
    indexes = {index["name"] for index in inspector.get_indexes("tickets")}
    with engine.begin() as connection:
        if "public_token" not in columns:
            connection.execute(text("ALTER TABLE tickets ADD COLUMN public_token VARCHAR(64) NULL"))
        if not columns["requester_id"]["nullable"]:
            connection.execute(text("ALTER TABLE tickets MODIFY requester_id INT NULL"))
        if "ix_tickets_public_token" not in indexes:
            connection.execute(text("CREATE UNIQUE INDEX ix_tickets_public_token ON tickets (public_token)"))

        missing_tokens = connection.execute(
            text("SELECT id FROM tickets WHERE public_token IS NULL")
        ).scalars().all()
        for ticket_id in missing_tokens:
            connection.execute(
                text("UPDATE tickets SET public_token = :token WHERE id = :ticket_id"),
                {"token": secrets.token_urlsafe(32), "ticket_id": ticket_id},
            )
        if "public_token" not in columns or columns["public_token"]["nullable"]:
            connection.execute(text("ALTER TABLE tickets MODIFY public_token VARCHAR(64) NOT NULL"))

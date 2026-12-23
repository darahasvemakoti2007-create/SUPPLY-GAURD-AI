"""SQLAlchemy 2.x engine and session lifecycle management for SQLite.

Tables are NOT created at import time; use Alembic migrations or explicitly
call ``init_db(engine)`` during controlled initialization / tests.
"""

from __future__ import annotations

from collections.abc import Generator
from pathlib import Path
from typing import Any

from sqlalchemy import Engine, create_engine, event
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import settings


def _ensure_sqlite_parent_dir(database_url: str) -> None:
    if database_url.startswith("sqlite:///") and database_url != "sqlite:///:memory:":
        file_path = database_url[len("sqlite:///"):]
        if file_path:
            Path(file_path).parent.mkdir(parents=True, exist_ok=True)


def create_db_engine(database_url: str | None = None) -> Engine:
    """Create a SQLAlchemy Engine supporting SQLite (local) and PostgreSQL/Neon (production).

    SQLite-specific options (check_same_thread, PRAGMA foreign_keys) are applied strictly
    to SQLite URLs. PostgreSQL uses connection health checks and recycling suited for
    serverless hosts like Neon.
    """
    url = database_url or settings.database_url
    is_sqlite = url.startswith("sqlite")
    is_postgres = url.startswith("postgresql")

    connect_args: dict[str, Any] = {}
    engine_kwargs: dict[str, Any] = {"future": True}

    if is_sqlite:
        _ensure_sqlite_parent_dir(url)
        connect_args["check_same_thread"] = False
    elif is_postgres:
        # Handle serverless PostgreSQL idle disconnects cleanly (e.g., Neon)
        engine_kwargs["pool_pre_ping"] = True
        engine_kwargs["pool_recycle"] = 300

    engine = create_engine(url, connect_args=connect_args, **engine_kwargs)

    if is_sqlite:
        @event.listens_for(engine, "connect")
        def _set_sqlite_pragma(dbapi_connection, _connection_record) -> None:  # noqa: ANN001
            cursor = dbapi_connection.cursor()
            cursor.execute("PRAGMA foreign_keys=ON")
            cursor.close()

    return engine


def create_session_factory(engine: Engine) -> sessionmaker[Session]:
    """Create a session factory bound to ``engine`` (no global shared sessions)."""
    return sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False, class_=Session)


# Lazy app-scoped holders initialized during startup/lifespan or first request
_app_engine: Engine | None = None
_app_session_factory: sessionmaker[Session] | None = None


def configure_database(database_url: str | None = None) -> Engine:
    """Configure the active application engine and session factory explicitly."""
    global _app_engine, _app_session_factory
    _app_engine = create_db_engine(database_url)
    _app_session_factory = create_session_factory(_app_engine)
    return _app_engine


def get_session_factory() -> sessionmaker[Session]:
    if _app_session_factory is None:
        configure_database()
    assert _app_session_factory is not None
    return _app_session_factory


def get_db() -> Generator[Session, None, None]:
    """FastAPI dependency yielding a fresh request-scoped SQLAlchemy session."""
    factory = get_session_factory()
    db = factory()
    try:
        yield db
    finally:
        db.close()

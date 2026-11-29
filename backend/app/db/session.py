"""Database connection (Phase 6 D3).

SQLAlchemy engine + session. The engine is created lazily and never
connects at import time, so a temporarily unavailable PostgreSQL
must not crash the app — use :func:`check_database` (and the
``/api/v1/health`` endpoint) to report the database status instead.
"""

from typing import Optional

from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import get_settings

settings = get_settings()


def _create_engine() -> Optional[Engine]:
    """Build the engine, or return None if the URL itself is unusable."""
    try:
        return create_engine(
            settings.database_url,
            # Re-check a pooled connection before reuse, so a dropped
            # database connection is discarded instead of raising.
            pool_pre_ping=True,
            # Fail fast when PostgreSQL is unreachable (default is no timeout).
            connect_args={"connect_timeout": 3},
        )
    except Exception:
        return None


engine: Optional[Engine] = _create_engine()

SessionLocal: sessionmaker[Session] = sessionmaker(
    bind=engine, autoflush=False, autocommit=False
)


def get_db():
    """FastAPI dependency — yields a database session per request."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def check_database() -> dict:
    """Check the database connection.

    Returns a small status dict; never raises, so callers (e.g. the
    health endpoint) can report an outage instead of crashing.
    """
    if engine is None:
        return {
            "status": "unavailable",
            "detail": "Database engine could not be created from DATABASE_URL.",
        }
    try:
        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))
        return {"status": "connected", "detail": "PostgreSQL connection OK."}
    except SQLAlchemyError as exc:
        return {"status": "unavailable", "detail": str(exc)[:300]}
    except Exception as exc:  # e.g. driver-level errors
        return {"status": "unavailable", "detail": str(exc)[:300]}

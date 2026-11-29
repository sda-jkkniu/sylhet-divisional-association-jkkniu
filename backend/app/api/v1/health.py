"""Health Check API (Phase 6 D4).

``GET /api/v1/health`` reports whether the app and the database are
up. The endpoint itself always answers — even when PostgreSQL is
down — so callers can read the database status from the response
instead of getting a crash or a connection error.
"""

from fastapi import APIRouter

from app.core.config import get_settings
from app.db.session import check_database

router = APIRouter(tags=["health"])
settings = get_settings()


@router.get("/health")
def health_check():
    """Return app + database status.

    ``status`` is ``ok`` when the database is connected and
    ``degraded`` when it is not. HTTP status stays 200 in both cases:
    the app itself is alive and answering; only the database is down.
    """
    database = check_database()
    status = "ok" if database["status"] == "connected" else "degraded"
    return {
        "status": status,
        "environment": settings.environment,
        "version": "0.1.0",
        "database": database,
    }

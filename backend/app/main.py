"""Sylhet Divisional Association — Backend API (FastAPI).

Phase 6 D1: project scaffold. Routers, database session and auth
arrive in later steps/phases; this file only creates the app.
"""

from fastapi import FastAPI

from app.api.v1.router import router as api_v1_router
from app.core.config import get_settings

settings = get_settings()

app = FastAPI(
    title=settings.app_name,
    version="0.1.0",
    description="Association Management System API for Sylhet Divisional Association – JKKNIU.",
)

app.include_router(api_v1_router, prefix=settings.api_v1_prefix)


@app.get("/", tags=["root"])
def read_root():
    """Root endpoint — confirms the API is running."""
    return {
        "message": "Sylhet Divisional Association API is running.",
        "environment": settings.environment,
        "docs": "/docs",
    }

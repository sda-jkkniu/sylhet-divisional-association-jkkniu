"""Versioned API router (Phase 6 D4).

All v1 routers are included here; ``main.py`` mounts this router
under ``/api/v1``. Future routers (students, memberships, committees,
...) are added here in later phases.
"""

from fastapi import APIRouter

from app.api.v1 import health

router = APIRouter()
router.include_router(health.router)

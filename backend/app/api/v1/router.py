"""Versioned API router (Phase 6 D4/D6).

All v1 routers are included here; ``main.py`` mounts this router
under ``/api/v1``. Students, memberships and committees are
placeholders for now — their real endpoints arrive in Phases 10–12.
"""

from fastapi import APIRouter

from app.api.v1 import auth, committees, health, memberships, students

router = APIRouter()
router.include_router(health.router)
router.include_router(auth.router)
router.include_router(students.router)
router.include_router(memberships.router)
router.include_router(committees.router)

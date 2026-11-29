"""Versioned API router (Phase 6 D4/D6).

All v1 routers are included here; ``main.py`` mounts this router
under ``/api/v1``. Students, memberships and committees are
placeholders for now — their real endpoints arrive in Phases 10–12.
"""

from fastapi import APIRouter

from app.api.v1 import (
    admin,
    auth,
    committees,
    events,
    gallery,
    health,
    member,
    memberships,
    news,
    notices,
    public,
    student_import,
    students,
)

router = APIRouter()
router.include_router(health.router)
router.include_router(auth.router)
router.include_router(public.router)
# student_import BEFORE students: its GET /students/export and
# GET /students/import/template must match before the
# GET /students/{student_id} route below.
router.include_router(student_import.router)
router.include_router(students.router)
router.include_router(member.router)
router.include_router(memberships.router)
router.include_router(committees.router)
router.include_router(events.router)
router.include_router(notices.router)
router.include_router(news.router)
router.include_router(gallery.router)
router.include_router(admin.router)

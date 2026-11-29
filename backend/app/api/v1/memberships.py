"""Memberships API — placeholder (Phase 6 D6).

Real membership endpoints arrive in Phase 11. This router exists now
so the versioned structure (``/api/v1/memberships``) is already in place.
"""

from fastapi import APIRouter
from fastapi.responses import JSONResponse

from app.core.errors import error_body

router = APIRouter(prefix="/memberships", tags=["memberships"])


@router.get("")
def list_memberships():
    """Placeholder — membership listing is not implemented yet."""
    return JSONResponse(
        status_code=501,
        content=error_body(
            "not_implemented",
            "Membership endpoints arrive in a later phase.",
        ),
    )

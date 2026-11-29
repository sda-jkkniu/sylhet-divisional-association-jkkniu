"""Memberships API — placeholder (Phase 6 D6).

Real membership endpoints arrive in Phase 11. This router exists now
so the versioned structure (``/api/v1/memberships``) is already in place.
"""

from fastapi import APIRouter, Depends
from fastapi.responses import JSONResponse

from app.api.deps import require_permission
from app.core.errors import error_body

router = APIRouter(prefix="/memberships", tags=["memberships"])


@router.get("")
def list_memberships(_user=Depends(require_permission("memberships.view"))):
    """Placeholder — membership listing is not implemented yet."""
    return JSONResponse(
        status_code=501,
        content=error_body(
            "not_implemented",
            "Membership endpoints arrive in a later phase.",
        ),
    )

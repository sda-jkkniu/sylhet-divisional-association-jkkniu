"""Committees API — placeholder (Phase 6 D6).

Real committee endpoints arrive in Phase 12. This router exists now
so the versioned structure (``/api/v1/committees``) is already in place.
"""

from fastapi import APIRouter
from fastapi.responses import JSONResponse

from app.core.errors import error_body

router = APIRouter(prefix="/committees", tags=["committees"])


@router.get("")
def list_committees():
    """Placeholder — committee listing is not implemented yet."""
    return JSONResponse(
        status_code=501,
        content=error_body(
            "not_implemented",
            "Committee endpoints arrive in a later phase.",
        ),
    )

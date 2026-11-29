"""Students API — placeholder (Phase 6 D6).

Real student endpoints arrive in Phase 10. This router exists now
so the versioned structure (``/api/v1/students``) is already in place.
"""

from fastapi import APIRouter, Depends
from fastapi.responses import JSONResponse

from app.api.deps import require_permission
from app.core.errors import error_body

router = APIRouter(prefix="/students", tags=["students"])


@router.get("")
def list_students(_user=Depends(require_permission("students.view"))):
    """Placeholder — student listing is not implemented yet."""
    return JSONResponse(
        status_code=501,
        content=error_body(
            "not_implemented",
            "Student endpoints arrive in a later phase.",
        ),
    )

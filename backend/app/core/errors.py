"""Standard error format (Phase 6 D6).

Every API error uses the same body, so clients (including the
Next.js frontend) can handle errors in one place:

    {"error": {"code": "not_found", "message": "...", "details": ...}}

``code`` is a short machine-readable string, ``message`` is human
readable, and ``details`` carries extra information (or null).
"""

from fastapi import Request
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

_STATUS_CODES = {
    400: "bad_request",
    401: "unauthorized",
    403: "forbidden",
    404: "not_found",
    405: "method_not_allowed",
    409: "conflict",
    413: "payload_too_large",
    422: "validation_error",
    423: "account_locked",
    429: "too_many_requests",
    500: "internal_error",
    503: "service_unavailable",
}


def error_body(code: str, message: str, details=None) -> dict:
    """Build a standard error response body."""
    return {"error": {"code": code, "message": message, "details": details}}


async def http_exception_handler(
    request: Request, exc: StarletteHTTPException
) -> JSONResponse:
    """Handle HTTP errors (404, 405, ...) in the standard format.

    A ``dict`` detail with a ``code`` key (Batch 1: the
    ``password_change_required`` 403 from ``deps.py``) overrides the
    status-derived code, so callers can distinguish it. Plain string
    details behave exactly as before.
    """
    if isinstance(exc.detail, dict) and "code" in exc.detail:
        return JSONResponse(
            status_code=exc.status_code,
            content=error_body(
                str(exc.detail["code"]),
                str(exc.detail.get("message", exc.detail["code"])),
                details=exc.detail.get("details"),
            ),
        )
    code = _STATUS_CODES.get(exc.status_code, "http_error")
    message = exc.detail if isinstance(exc.detail, str) else str(exc.detail)
    return JSONResponse(
        status_code=exc.status_code,
        content=error_body(code, message),
    )


async def validation_exception_handler(
    request: Request, exc: RequestValidationError
) -> JSONResponse:
    """Handle request validation errors (422) in the standard format."""
    return JSONResponse(
        status_code=422,
        content=error_body(
            "validation_error",
            "Request validation failed.",
            details=jsonable_encoder(exc.errors()),
        ),
    )

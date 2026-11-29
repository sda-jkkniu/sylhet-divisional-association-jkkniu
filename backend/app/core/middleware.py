"""HTTP middleware (Phase 6 D5): security headers + request size limit."""

from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware

from app.core.config import get_settings
from app.core.errors import error_body

settings = get_settings()

# 10 MB — matches the largest allowed upload in the Phase 2 design
# (notice PDF, 10 MB). Anything bigger is rejected before routing.
MAX_REQUEST_BYTES = 10 * 1024 * 1024


class SecurityHeadersMiddleware(BaseHTTPMiddleware):
    """Add basic security headers to every response."""

    async def dispatch(self, request, call_next):
        response = await call_next(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["Permissions-Policy"] = (
            "camera=(), microphone=(), geolocation=()"
        )
        # HSTS only makes sense over HTTPS, i.e. in production.
        if settings.environment == "production":
            response.headers["Strict-Transport-Security"] = (
                "max-age=31536000; includeSubDomains"
            )
        return response


class RequestSizeLimitMiddleware(BaseHTTPMiddleware):
    """Reject requests whose declared body is over the size limit."""

    async def dispatch(self, request, call_next):
        length = request.headers.get("content-length")
        if length is not None:
            try:
                if int(length) > MAX_REQUEST_BYTES:
                    return JSONResponse(
                        status_code=413,
                        content=error_body(
                            "payload_too_large",
                            "Request body exceeds the 10 MB limit.",
                        ),
                    )
            except ValueError:
                pass
        return await call_next(request)

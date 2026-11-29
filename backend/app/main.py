"""Sylhet Divisional Association — Backend API (FastAPI).

Phase 6: Backend Foundation.
- D1: project scaffold. D2: environment configuration.
- D3: PostgreSQL connection. D4: Health Check API.
- D5: CORS + security headers + request size limit.
- D6: versioned API structure + standard error format.
"""

from fastapi import FastAPI
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.api.v1.router import router as api_v1_router
from app.core.config import get_settings
from app.core.errors import http_exception_handler, validation_exception_handler
from app.core.logging import setup_logging
from app.core.middleware import RequestSizeLimitMiddleware, SecurityHeadersMiddleware

settings = get_settings()
logger = setup_logging()

app = FastAPI(
    title=settings.app_name,
    version="0.1.0",
    description=(
        "Association Management System API for Sylhet Divisional "
        "Association – JKKNIU."
    ),
)

# Middleware runs in reverse order of adding, so CORS is added last
# to run first (it must answer preflight requests before routing).
app.add_middleware(RequestSizeLimitMiddleware)
app.add_middleware(SecurityHeadersMiddleware)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.allowed_origins,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
    allow_headers=["*"],
)

app.add_exception_handler(StarletteHTTPException, http_exception_handler)
app.add_exception_handler(RequestValidationError, validation_exception_handler)

app.include_router(api_v1_router, prefix=settings.api_v1_prefix)

logger.info("SDA API starting | environment=%s", settings.environment)


@app.get("/", tags=["root"])
def read_root():
    """Root endpoint — confirms the API is running."""
    return {
        "message": "Sylhet Divisional Association API is running.",
        "environment": settings.environment,
        "docs": "/docs",
    }

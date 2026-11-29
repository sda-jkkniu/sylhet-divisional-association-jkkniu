"""Authentication endpoints (Phase 8 Step 1).

- ``POST /auth/login`` — email + password; sets an access-token
  cookie (JWT, 8 hours) and a refresh-token cookie (opaque, 7 days).
- ``POST /auth/refresh`` — rotates the refresh token; presenting an
  already-rotated token is reuse and revokes every token of the user.
- ``POST /auth/logout`` — revokes the refresh token, clears cookies.
- ``GET /auth/me`` — the logged-in user.
- ``POST /auth/change-password`` — revokes all refresh tokens, so
  every session must log in again.

Brute-force protection (Phase 2 decision): 5 failed logins inside
15 minutes lock the account for 15 minutes. Every auth event is
written to ``audit_logs``.
"""

from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, Request, Response
from fastapi.exceptions import HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.audit import record_audit
from app.core.config import get_settings
from app.core.security import (
    create_access_token,
    decode_access_token,
    hash_password,
    hash_refresh_token,
    new_refresh_token,
    verify_password,
)
from app.db.models.auth import RefreshToken
from app.db.models.identity import User
from app.db.session import get_db

router = APIRouter(prefix="/auth", tags=["auth"])
settings = get_settings()

ACCESS_COOKIE = "access_token"
REFRESH_COOKIE = "refresh_token"
REFRESH_PATH = f"{settings.api_v1_prefix}/auth"


class LoginRequest(BaseModel):
    """Login credentials."""

    email: str = Field(min_length=3, max_length=255)
    password: str = Field(min_length=1, max_length=72)


class ChangePasswordRequest(BaseModel):
    """Change password — current password plus the new one."""

    current_password: str = Field(min_length=1, max_length=72)
    new_password: str = Field(min_length=8, max_length=72)


def _now() -> datetime:
    """Timezone-aware current time (UTC)."""
    return datetime.now(timezone.utc)


def _client_ip(request: Request) -> str | None:
    """Client IP for the audit log."""
    return request.client.host if request.client else None


def _user_out(user: User) -> dict:
    """Public shape of a user (never includes the password hash)."""
    return {
        "id": str(user.id),
        "email": user.email,
        "full_name": user.full_name,
    }


def _set_auth_cookies(response: Response, access: str, refresh: str) -> None:
    """Set the access + refresh httpOnly cookies."""
    secure = settings.environment == "production"
    response.set_cookie(
        ACCESS_COOKIE,
        access,
        httponly=True,
        secure=secure,
        samesite="lax",
        max_age=settings.access_token_expire_minutes * 60,
        path="/",
    )
    response.set_cookie(
        REFRESH_COOKIE,
        refresh,
        httponly=True,
        secure=secure,
        samesite="lax",
        max_age=settings.refresh_token_expire_days * 24 * 3600,
        path=REFRESH_PATH,
    )


def _clear_auth_cookies(response: Response) -> None:
    """Clear both auth cookies (same paths as when they were set)."""
    response.delete_cookie(ACCESS_COOKIE, path="/")
    response.delete_cookie(REFRESH_COOKIE, path=REFRESH_PATH)


def _issue_tokens(db: Session, user: User) -> tuple[str, str]:
    """Create a refresh-token row + access token for a user.

    Returns (access_token, raw_refresh_token). The raw refresh token
    is returned once, to the cookie — only its hash is stored.
    """
    raw_refresh = new_refresh_token()
    db.add(
        RefreshToken(
            user_id=user.id,
            token_hash=hash_refresh_token(raw_refresh),
            expires_at=_now() + timedelta(days=settings.refresh_token_expire_days),
        )
    )
    return create_access_token(user.id, settings), raw_refresh


def _record_failed_login(db: Session, user: User, now: datetime) -> None:
    """Count a failed login; lock the account at the limit.

    The counter resets when the previous failure is older than the
    lockout window, so old failures never accumulate into a lock.
    """
    window = timedelta(minutes=settings.lockout_minutes)
    if user.last_failed_at is None or now - user.last_failed_at > window:
        user.failed_login_attempts = 1
    else:
        user.failed_login_attempts += 1
    user.last_failed_at = now
    if user.failed_login_attempts >= settings.max_failed_logins:
        user.locked_until = now + window


def _revoke_all_refresh_tokens(db: Session, user_id: uuid.UUID) -> None:
    """Revoke every still-valid refresh token of a user."""
    db.query(RefreshToken).filter(
        RefreshToken.user_id == user_id,
        RefreshToken.revoked_at.is_(None),
    ).update({RefreshToken.revoked_at: _now()})


@router.post("/login")
def login(
    payload: LoginRequest,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
):
    """Log in with email + password; sets the auth cookies."""
    now = _now()
    user = (
        db.query(User)
        .filter(func.lower(User.email) == payload.email.strip().lower())
        .first()
    )
    # Unknown email: same generic error as a wrong password, so the
    # response never reveals whether an email has an account.
    if user is None or not user.is_active:
        raise HTTPException(status_code=401, detail="Invalid email or password.")
    if user.locked_until is not None and user.locked_until > now:
        record_audit(
            db,
            "auth.login_locked",
            user_id=user.id,
            details={"locked_until": user.locked_until.isoformat()},
            ip_address=_client_ip(request),
        )
        db.commit()
        raise HTTPException(
            status_code=423,
            detail="Account locked after too many failed logins. Try again later.",
        )
    if user.locked_until is not None:
        user.locked_until = None
    if not verify_password(payload.password, user.password_hash):
        _record_failed_login(db, user, now)
        record_audit(
            db,
            "auth.login_failed",
            user_id=user.id,
            details={"attempts": user.failed_login_attempts},
            ip_address=_client_ip(request),
        )
        db.commit()
        raise HTTPException(status_code=401, detail="Invalid email or password.")
    user.failed_login_attempts = 0
    user.last_failed_at = None
    user.locked_until = None
    user.last_login_at = now
    access, raw_refresh = _issue_tokens(db, user)
    record_audit(
        db, "auth.login_success", user_id=user.id, ip_address=_client_ip(request)
    )
    db.commit()
    _set_auth_cookies(response, access, raw_refresh)
    return {"user": _user_out(user)}


@router.post("/refresh")
def refresh_tokens(request: Request, response: Response, db: Session = Depends(get_db)):
    """Rotate the refresh token and issue a fresh access token."""
    now = _now()
    raw = request.cookies.get(REFRESH_COOKIE)
    if not raw:
        raise HTTPException(status_code=401, detail="No refresh token.")
    row = (
        db.query(RefreshToken)
        .filter(RefreshToken.token_hash == hash_refresh_token(raw))
        .first()
    )
    if row is None:
        raise HTTPException(status_code=401, detail="Invalid refresh token.")
    if row.revoked_at is not None:
        # Reuse of an already-rotated token: the token may be stolen.
        _revoke_all_refresh_tokens(db, row.user_id)
        record_audit(
            db,
            "auth.token_reuse_detected",
            user_id=row.user_id,
            details={"token_id": str(row.id)},
            ip_address=_client_ip(request),
        )
        db.commit()
        raise HTTPException(status_code=401, detail="Refresh token reuse detected.")
    if row.expires_at <= now:
        row.revoked_at = now
        db.commit()
        raise HTTPException(status_code=401, detail="Refresh token expired.")
    row.revoked_at = now
    access, raw_refresh = _issue_tokens(db, row.user)
    record_audit(
        db,
        "auth.token_refreshed",
        user_id=row.user_id,
        ip_address=_client_ip(request),
    )
    db.commit()
    _set_auth_cookies(response, access, raw_refresh)
    return {"detail": "Tokens refreshed."}


@router.post("/logout")
def logout(request: Request, response: Response, db: Session = Depends(get_db)):
    """Log out — revoke the refresh token and clear the cookies."""
    now = _now()
    user_id: uuid.UUID | None = None
    raw = request.cookies.get(REFRESH_COOKIE)
    if raw:
        row = (
            db.query(RefreshToken)
            .filter(RefreshToken.token_hash == hash_refresh_token(raw))
            .first()
        )
        if row is not None and row.revoked_at is None:
            row.revoked_at = now
            user_id = row.user_id
    token = request.cookies.get(ACCESS_COOKIE)
    if token:
        payload = decode_access_token(token, settings)
        if payload is not None and payload.get("sub"):
            user_id = uuid.UUID(payload["sub"])
    record_audit(db, "auth.logout", user_id=user_id, ip_address=_client_ip(request))
    db.commit()
    _clear_auth_cookies(response)
    return {"detail": "Logged out."}


@router.get("/me")
def me(current_user: User = Depends(get_current_user)):
    """Return the logged-in user."""
    return {"user": _user_out(current_user)}


@router.post("/change-password")
def change_password(
    payload: ChangePasswordRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Change password; revokes all refresh tokens (re-login needed)."""
    if not verify_password(payload.current_password, current_user.password_hash):
        raise HTTPException(status_code=401, detail="Current password is wrong.")
    current_user.password_hash = hash_password(payload.new_password)
    _revoke_all_refresh_tokens(db, current_user.id)
    record_audit(
        db,
        "auth.password_changed",
        user_id=current_user.id,
        ip_address=_client_ip(request),
    )
    db.commit()
    return {"detail": "Password changed. Please log in again."}

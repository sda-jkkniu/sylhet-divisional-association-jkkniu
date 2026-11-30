"""Authentication endpoints (Phase 8 Step 1).

- ``POST /auth/login`` — email + password; sets an access-token
  cookie (JWT, 8 hours) and a refresh-token cookie (opaque, 7 days).
- ``POST /auth/refresh`` — rotates the refresh token; presenting an
  already-rotated token is reuse and revokes every token of the user.
- ``POST /auth/logout`` — revokes the refresh token, clears cookies.
- ``GET /auth/me`` — the logged-in user.
- ``POST /auth/forgot-password`` — requests a reset token (1 hour,
  single-use, stored hashed). ``POST /auth/reset-password`` — resets
  the password and revokes all refresh tokens.
- ``POST /auth/change-password`` — revokes all refresh tokens, so
  every session must log in again.

Brute-force protection (Phase 2 decision): 5 failed logins inside
15 minutes lock the account for 15 minutes. Every auth event is
written to ``audit_logs``.

Batch 1 — IP / per-email rate limits (in-memory, see
``app/core/rate_limit.py`` for the store's documented limits):
login is limited per IP, forgot-password per email and per IP,
reset-password per IP. The limits are deliberately generous —
many students share one campus NAT address — so the per-account
lockout above stays the main defence against password guessing.
The constants are module-level so tests can monkeypatch them.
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
from app.core.email import password_reset_email, send_email
from app.core.rate_limit import check_rate_limit
from app.core.security import (
    create_access_token,
    decode_access_token,
    hash_password,
    hash_refresh_token,
    hash_token,
    new_refresh_token,
    verify_password,
)
from app.db.models.access import Permission, Role, RolePermission, UserRole
from app.db.models.auth import PasswordResetToken, RefreshToken
from app.db.models.identity import User
from app.db.session import get_db

router = APIRouter(prefix="/auth", tags=["auth"])
settings = get_settings()

ACCESS_COOKIE = "access_token"
REFRESH_COOKIE = "refresh_token"
REFRESH_PATH = f"{settings.api_v1_prefix}/auth"

# Batch 1 — rate-limit budgets (see module docstring). Generous on
# purpose: shared campus NAT addresses mean many real users arrive
# from one IP. Tests monkeypatch these to small values.
LOGIN_IP_RATE_LIMIT = 30
LOGIN_IP_RATE_WINDOW_SECONDS = 15 * 60
FORGOT_PASSWORD_EMAIL_RATE_LIMIT = 5
FORGOT_PASSWORD_EMAIL_RATE_WINDOW_SECONDS = 60 * 60
FORGOT_PASSWORD_IP_RATE_LIMIT = 20
FORGOT_PASSWORD_IP_RATE_WINDOW_SECONDS = 60 * 60
RESET_PASSWORD_IP_RATE_LIMIT = 20
RESET_PASSWORD_IP_RATE_WINDOW_SECONDS = 60 * 60


class LoginRequest(BaseModel):
    """Login credentials."""

    email: str = Field(min_length=3, max_length=255)
    password: str = Field(min_length=1, max_length=72)


class ChangePasswordRequest(BaseModel):
    """Change password — current password plus the new one."""

    current_password: str = Field(min_length=1, max_length=72)
    new_password: str = Field(min_length=8, max_length=72)


class ForgotPasswordRequest(BaseModel):
    """Request a password reset token for an email."""

    email: str = Field(min_length=3, max_length=255)


class ResetPasswordRequest(BaseModel):
    """Reset the password with a token from forgot-password."""

    token: str = Field(min_length=10, max_length=100)
    new_password: str = Field(min_length=8, max_length=72)


def _now() -> datetime:
    """Timezone-aware current time (UTC)."""
    return datetime.now(timezone.utc)


def _client_ip(request: Request) -> str | None:
    """Client IP for the audit log."""
    return request.client.host if request.client else None


def _user_out(user: User, db: Session) -> dict:
    """Public shape of a user (never includes the password hash).

    Includes the roles and permissions the frontend needs for its
    role-based navigation, plus ``must_change_password`` (Phase 15
    Step 1) so the frontend can force a password change.
    """
    roles = [
        row[0]
        for row in db.query(Role.name)
        .join(UserRole, UserRole.role_id == Role.id)
        .filter(UserRole.user_id == user.id)
        .order_by(Role.name)
        .all()
    ]
    permissions = sorted(
        {
            row[0]
            for row in db.query(Permission.name)
            .join(RolePermission, RolePermission.permission_id == Permission.id)
            .join(Role, Role.id == RolePermission.role_id)
            .join(UserRole, UserRole.role_id == Role.id)
            .filter(UserRole.user_id == user.id)
            .all()
        }
    )
    return {
        "id": str(user.id),
        "email": user.email,
        "full_name": user.full_name,
        "roles": roles,
        "permissions": permissions,
        "must_change_password": user.must_change_password,
    }


def _cookie_flags() -> dict:
    """Cookie flags for the auth cookies.

    In production the frontend and the API live on different domains
    (Vercel preview / tunnel frontend calling the API elsewhere), so
    the cookies must be cross-site: ``SameSite=None`` — which browsers
    only accept together with ``Secure``. In development (same-site
    localhost) ``Lax`` is enough and plain HTTP works.
    """
    production = settings.environment == "production"
    return {
        "secure": production,
        "samesite": "none" if production else "lax",
    }


def _set_auth_cookies(response: Response, access: str, refresh: str) -> None:
    """Set the access + refresh httpOnly cookies."""
    flags = _cookie_flags()
    response.set_cookie(
        ACCESS_COOKIE,
        access,
        httponly=True,
        max_age=settings.access_token_expire_minutes * 60,
        path="/",
        **flags,
    )
    response.set_cookie(
        REFRESH_COOKIE,
        refresh,
        httponly=True,
        max_age=settings.refresh_token_expire_days * 24 * 3600,
        path=REFRESH_PATH,
        **flags,
    )


def _clear_auth_cookies(response: Response) -> None:
    """Clear both auth cookies (same paths and flags as when set)."""
    flags = _cookie_flags()
    response.delete_cookie(ACCESS_COOKIE, path="/", **flags)
    response.delete_cookie(REFRESH_COOKIE, path=REFRESH_PATH, **flags)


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
    # Batch 1: per-IP rate limit, checked before the user lookup so
    # a flood against many accounts is throttled early. The
    # per-account lockout below still applies on top of this.
    ip = _client_ip(request)
    if ip is not None:
        check_rate_limit(
            f"login-ip:{ip}", LOGIN_IP_RATE_LIMIT, LOGIN_IP_RATE_WINDOW_SECONDS
        )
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
    return {"user": _user_out(user, db)}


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
def me(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Return the logged-in user."""
    return {"user": _user_out(current_user, db)}


@router.post("/forgot-password")
def forgot_password(
    payload: ForgotPasswordRequest,
    request: Request,
    db: Session = Depends(get_db),
):
    """Request a password reset token for an email.

    Always returns the same generic message, so the response never
    reveals whether an email has an account. The token itself is
    stored hashed, valid for 1 hour, single-use. In development the
    token is also returned in the response, so it can be delivered
    manually — in production it must be delivered by email instead
    (Phase 17); the endpoint never returns it there.
    """
    # Batch 1: rate limits, checked before the user lookup. The
    # per-email limit stops one address from being flooded with
    # reset emails (each request sends a real email and invalidates
    # the previous token); the per-IP limit stops mass requests
    # across many addresses. Both apply even for unknown emails, so
    # the 429 never reveals whether an account exists.
    email_norm = payload.email.strip().lower()
    check_rate_limit(
        f"forgot-password-email:{email_norm}",
        FORGOT_PASSWORD_EMAIL_RATE_LIMIT,
        FORGOT_PASSWORD_EMAIL_RATE_WINDOW_SECONDS,
    )
    ip = _client_ip(request)
    if ip is not None:
        check_rate_limit(
            f"forgot-password-ip:{ip}",
            FORGOT_PASSWORD_IP_RATE_LIMIT,
            FORGOT_PASSWORD_IP_RATE_WINDOW_SECONDS,
        )
    user = db.query(User).filter(func.lower(User.email) == email_norm).first()
    message = (
        "If an account exists for this email, " "a password reset link has been sent."
    )
    if user is None or not user.is_active:
        return {"detail": message}
    now = _now()
    # A new request invalidates earlier unused tokens for this user.
    db.query(PasswordResetToken).filter(
        PasswordResetToken.user_id == user.id,
        PasswordResetToken.used_at.is_(None),
    ).update({PasswordResetToken.used_at: now})
    raw_token = new_refresh_token()
    db.add(
        PasswordResetToken(
            user_id=user.id,
            token_hash=hash_token(raw_token),
            expires_at=now + timedelta(minutes=settings.reset_token_expire_minutes),
        )
    )
    record_audit(
        db,
        "auth.password_reset_requested",
        user_id=user.id,
        ip_address=_client_ip(request),
    )
    db.commit()
    # Email the reset link (best-effort — a missing Resend key only
    # logs a warning). In development the token is also returned so
    # it can be delivered manually; in production it never leaves
    # this function except inside the email.
    reset_url = f"{settings.frontend_url}/reset-password?token={raw_token}"
    send_email(
        user.email,
        *password_reset_email(name=user.full_name or user.email, reset_url=reset_url),
    )
    if settings.environment == "development":
        # Development only — the token has no email route yet.
        return {"detail": message, "reset_token": raw_token}
    return {"detail": message}


@router.post("/reset-password")
def reset_password(
    payload: ResetPasswordRequest,
    request: Request,
    db: Session = Depends(get_db),
):
    """Reset the password with a forgot-password token.

    The token is single-use and expires after 1 hour. A successful
    reset also revokes every refresh token, so all other sessions
    must log in again.
    """
    # Batch 1: per-IP rate limit on token submissions. The token
    # itself has ~384 bits of entropy, so this is about DB load,
    # not guessing — but an unlimited endpoint is still a bad idea.
    ip = _client_ip(request)
    if ip is not None:
        check_rate_limit(
            f"reset-password-ip:{ip}",
            RESET_PASSWORD_IP_RATE_LIMIT,
            RESET_PASSWORD_IP_RATE_WINDOW_SECONDS,
        )
    now = _now()
    row = (
        db.query(PasswordResetToken)
        .filter(PasswordResetToken.token_hash == hash_token(payload.token))
        .first()
    )
    if row is None or row.used_at is not None or row.expires_at <= now:
        raise HTTPException(status_code=400, detail="Invalid or expired reset token.")
    user = row.user
    row.used_at = now
    user.password_hash = hash_password(payload.new_password)
    user.must_change_password = False
    user.failed_login_attempts = 0
    user.last_failed_at = None
    user.locked_until = None
    _revoke_all_refresh_tokens(db, user.id)
    record_audit(
        db, "auth.password_reset", user_id=user.id, ip_address=_client_ip(request)
    )
    db.commit()
    return {"detail": "Password has been reset. Please log in with your new password."}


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
    current_user.must_change_password = False
    _revoke_all_refresh_tokens(db, current_user.id)
    record_audit(
        db,
        "auth.password_changed",
        user_id=current_user.id,
        ip_address=_client_ip(request),
    )
    db.commit()
    return {"detail": "Password changed. Please log in again."}

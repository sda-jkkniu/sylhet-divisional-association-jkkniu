"""Current-user and permission dependencies (Phase 8 Steps 1–2).

Reads the JWT access token from the ``access_token`` httpOnly cookie
(browser clients) or from an ``Authorization: Bearer`` header (API
clients and tests), verifies it, and loads the user. Raises 401
when the token is missing, invalid, expired, or the user is
inactive.

``require_permission("resource.action")`` additionally checks that
one of the user's roles grants that permission, and raises 403
(after writing an audit row) when it does not.

Forced password change (Batch 1): ``get_current_user`` also
enforces ``must_change_password``. A user with the flag set may
only call ``GET /auth/me`` and ``POST /auth/change-password`` —
every other protected endpoint returns 403 with the
``password_change_required`` error code. Login, logout, refresh
and forgot/reset password never reach this dependency, so they
stay usable.
"""

from fastapi import Depends, Request
from fastapi.exceptions import HTTPException
from sqlalchemy.orm import Session

from app.core.audit import record_audit
from app.core.config import get_settings
from app.core.security import decode_access_token
from app.db.models.access import Permission, Role, RolePermission, UserRole
from app.db.models.identity import User
from app.db.session import get_db

settings = get_settings()

# Roles allowed to see restricted student fields — phone, email,
# university student ID, district, upazila, addresses (Phase 10
# Step 1, Founder decision 2026-11-29). Every other role with
# students.view (e.g. Member) gets only the basic student shape.
SENSITIVE_STUDENT_ROLES = {
    "super_admin",
    "president",
    "general_secretary",
    "student_data_manager",
}


def can_view_student_sensitive(user: User, db: Session) -> bool:
    """True when the user holds an executive/admin role (above)."""
    return (
        db.query(UserRole)
        .join(Role, Role.id == UserRole.role_id)
        .filter(
            UserRole.user_id == user.id,
            Role.name.in_(SENSITIVE_STUDENT_ROLES),
        )
        .first()
        is not None
    )


def _token_from_request(request: Request) -> str | None:
    """Access token from cookie first, then Bearer header."""
    token = request.cookies.get("access_token")
    if token:
        return token
    auth = request.headers.get("authorization", "")
    if auth.lower().startswith("bearer "):
        return auth[7:].strip()
    return None


def get_current_user(request: Request, db: Session = Depends(get_db)) -> User:
    """Return the authenticated user, or raise 401."""
    token = _token_from_request(request)
    payload = decode_access_token(token, settings) if token else None
    if payload is None:
        raise HTTPException(status_code=401, detail="Not authenticated.")
    user = db.query(User).filter(User.id == payload.get("sub")).first()
    if user is None or not user.is_active:
        raise HTTPException(status_code=401, detail="Not authenticated.")
    # Batch 1 — backend enforcement of the forced password change:
    # only the endpoints needed to complete the change are allowed.
    # The allow-list is path-based and minimal on purpose: /auth/me
    # (so the frontend learns the flag and can redirect) and
    # /auth/change-password (the change itself). Everything else —
    # including every require_permission() route — gets a 403 with a
    # machine-readable code the frontend can act on.
    if user.must_change_password and request.url.path not in (
        f"{settings.api_v1_prefix}/auth/me",
        f"{settings.api_v1_prefix}/auth/change-password",
    ):
        raise HTTPException(
            status_code=403,
            detail={
                "code": "password_change_required",
                "message": (
                    "You must change your temporary password "
                    "before using the system."
                ),
            },
        )
    return user


def require_permission(permission_name: str):
    """Dependency factory: require one ``resource.action`` permission.

    Use as ``Depends(require_permission("students.view"))``. The
    check runs after authentication; a denied request writes an
    ``auth.permission_denied`` audit row and raises 403.
    """

    def _check(
        request: Request,
        current_user: User = Depends(get_current_user),
        db: Session = Depends(get_db),
    ) -> User:
        granted = (
            db.query(RolePermission)
            .join(UserRole, UserRole.role_id == RolePermission.role_id)
            .join(Permission, Permission.id == RolePermission.permission_id)
            .filter(
                UserRole.user_id == current_user.id,
                Permission.name == permission_name,
            )
            .first()
        )
        if granted is None:
            record_audit(
                db,
                "auth.permission_denied",
                user_id=current_user.id,
                details={
                    "permission": permission_name,
                    "path": request.url.path,
                },
                ip_address=request.client.host if request.client else None,
            )
            db.commit()
            raise HTTPException(
                status_code=403,
                detail=f"Missing permission: {permission_name}.",
            )
        return current_user

    return _check

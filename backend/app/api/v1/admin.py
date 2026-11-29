"""Admin dashboard API (Phase 15 Step 1).

- ``GET /api/v1/admin/overview`` — aggregate counts for the
  dashboard landing page (active students, pending membership
  applications, active members, upcoming events) plus the most
  recent audit activity. Any staff role may read it; a pure
  Member (whose self-service pages live under ``/account``)
  gets 403.
- ``GET /api/v1/admin/users`` + ``PATCH /api/v1/admin/users/{id}/roles``
  (Phase 15 Step 4) — Super Admin user list and role changes
  with a field-level audit row; a Super Admin cannot remove
  their own Super Admin role.
- ``GET /api/v1/admin/audit-logs`` (Phase 15 Step 4) —
  filterable audit viewer (action, resource type, user, date).
- ``GET /api/v1/admin/contact-messages`` + ``PATCH .../{id}``
  (Phase 15 Step 4) — the Contact Us inbox (read / resolved).
"""

import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, require_permission
from app.core.audit import record_audit
from app.db.models.access import Role, UserRole
from app.db.models.audit import AuditLog
from app.db.models.contact import ContactMessage, ContactMessageStatus
from app.db.models.content import (
    ContentStatus,
    Event,
    EventStatus,
    GalleryAlbum,
    GalleryAlbumStatus,
    News,
    Notice,
)
from app.db.models.identity import Student, StudentStatus, User
from app.db.models.membership import Membership, MembershipStatus
from app.db.session import get_db

router = APIRouter(prefix="/admin", tags=["admin"])


def _require_staff(db: Session, user: User) -> None:
    """Staff only: a user whose only role is Member gets 403."""
    roles = {
        row[0]
        for row in db.query(Role.name)
        .join(UserRole, UserRole.role_id == Role.id)
        .filter(UserRole.user_id == user.id)
        .all()
    }
    if roles <= {"member"}:
        raise HTTPException(
            status_code=403, detail="Admin dashboard is for staff roles."
        )


@router.get("/overview")
def get_overview(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Dashboard overview: counts + the 10 most recent audit rows."""
    _require_staff(db, current_user)
    now = datetime.now(timezone.utc)
    recent = db.query(AuditLog).order_by(AuditLog.created_at.desc()).limit(10).all()
    users_by_id = {
        str(user.id): user
        for user in db.query(User)
        .filter(User.id.in_({row.user_id for row in recent if row.user_id}))
        .all()
    }
    return {
        "students": {
            "total": db.query(func.count(Student.id))
            .filter(Student.is_active.is_(True))
            .scalar(),
            "current": db.query(func.count(Student.id))
            .filter(
                Student.is_active.is_(True),
                Student.status == StudentStatus.CURRENT,
            )
            .scalar(),
            "alumni": db.query(func.count(Student.id))
            .filter(
                Student.is_active.is_(True),
                Student.status == StudentStatus.ALUMNI,
            )
            .scalar(),
        },
        "memberships": {
            "pending": db.query(func.count(Membership.id))
            .filter(
                Membership.status.in_(
                    (
                        MembershipStatus.PENDING,
                        MembershipStatus.UNDER_REVIEW,
                    )
                )
            )
            .scalar(),
            "active": db.query(func.count(Membership.id))
            .filter(Membership.status == MembershipStatus.ACTIVE)
            .scalar(),
        },
        "events": {
            "upcoming": db.query(func.count(Event.id))
            .filter(
                Event.status.in_((EventStatus.PUBLISHED, EventStatus.ONGOING)),
                Event.event_date >= now,
            )
            .scalar(),
        },
        "content": {
            "notices_published": db.query(func.count(Notice.id))
            .filter(Notice.status == ContentStatus.PUBLISHED)
            .scalar(),
            "news_published": db.query(func.count(News.id))
            .filter(News.status == ContentStatus.PUBLISHED)
            .scalar(),
            "albums_published": db.query(func.count(GalleryAlbum.id))
            .filter(GalleryAlbum.status == GalleryAlbumStatus.PUBLISHED)
            .scalar(),
        },
        "recent_activity": [
            {
                "id": str(row.id),
                "action": row.action,
                "resource_type": row.resource_type,
                "user": (
                    users_by_id[str(row.user_id)].full_name
                    if row.user_id and str(row.user_id) in users_by_id
                    else None
                ),
                "created_at": (row.created_at.isoformat() if row.created_at else None),
            }
            for row in recent
        ],
    }


def _user_roles_map(db: Session, user_ids: set[uuid.UUID]) -> dict[str, list[str]]:
    """user id -> sorted role names (one query for a page of users)."""
    if not user_ids:
        return {}
    rows = (
        db.query(UserRole.user_id, Role.name)
        .join(Role, Role.id == UserRole.role_id)
        .filter(UserRole.user_id.in_(user_ids))
        .order_by(Role.name)
        .all()
    )
    result: dict[str, list[str]] = {str(uid): [] for uid in user_ids}
    for user_id, role_name in rows:
        result[str(user_id)].append(role_name)
    return result


def _user_out(user: User, roles: list[str]) -> dict:
    return {
        "id": str(user.id),
        "email": user.email,
        "full_name": user.full_name,
        "is_active": user.is_active,
        "roles": roles,
        "student_id": str(user.student_id) if user.student_id else None,
        "last_login_at": (
            user.last_login_at.isoformat() if user.last_login_at else None
        ),
        "must_change_password": user.must_change_password,
        "created_at": user.created_at.isoformat() if user.created_at else None,
    }


@router.get("/users")
def list_users(
    q: str | None = Query(default=None, max_length=100),
    role: str | None = Query(default=None, max_length=50),
    limit: int = Query(default=20, ge=1, le=50),
    offset: int = Query(default=0, ge=0),
    current_user: User = Depends(require_permission("users.manage")),
    db: Session = Depends(get_db),
):
    """User list for the Super Admin (Phase 15 Step 4)."""
    query = db.query(User)
    if q:
        like = f"%{q}%"
        query = query.filter((User.email.ilike(like)) | (User.full_name.ilike(like)))
    if role:
        query = (
            query.join(UserRole, UserRole.user_id == User.id)
            .join(Role, Role.id == UserRole.role_id)
            .filter(Role.name == role)
        )
    total = query.count()
    users = query.order_by(User.created_at.desc()).limit(limit).offset(offset).all()
    roles_map = _user_roles_map(db, {user.id for user in users})
    return {
        "total": total,
        "limit": limit,
        "offset": offset,
        "items": [_user_out(user, roles_map.get(str(user.id), [])) for user in users],
    }


class RolesUpdate(BaseModel):
    """Replace a user's role set (at least one role required)."""

    model_config = ConfigDict(extra="forbid")

    roles: list[str] = Field(min_length=1)


@router.patch("/users/{user_id}/roles")
def update_user_roles(
    user_id: uuid.UUID,
    payload: RolesUpdate,
    current_user: User = Depends(require_permission("roles.assign")),
    db: Session = Depends(get_db),
):
    """Change a user's roles, with a field-level audit row.

    A Super Admin cannot remove their own Super Admin role —
    that would lock the association out of its own system.
    """
    target = db.get(User, user_id)
    if target is None:
        raise HTTPException(status_code=404, detail="User not found.")
    wanted = sorted(set(payload.roles))
    if target.id == current_user.id and "super_admin" not in wanted:
        raise HTTPException(
            status_code=400,
            detail="You cannot remove your own Super Admin role.",
        )
    known = {row[0] for row in db.query(Role.name).all()}
    unknown = [name for name in wanted if name not in known]
    if unknown:
        raise HTTPException(
            status_code=400, detail=f"Unknown role(s): {', '.join(unknown)}."
        )
    roles_map = _user_roles_map(db, {target.id})
    old_roles = roles_map.get(str(target.id), [])
    if old_roles == wanted:
        return _user_out(target, old_roles)
    db.query(UserRole).filter(UserRole.user_id == target.id).delete()
    role_ids = {
        row[0]: row[1]
        for row in db.query(Role.name, Role.id).filter(Role.name.in_(wanted)).all()
    }
    for name in wanted:
        db.add(UserRole(user_id=target.id, role_id=role_ids[name]))
    record_audit(
        db,
        "admin.roles_changed",
        current_user.id,
        resource_type="users",
        resource_id=target.id,
        details={
            "email": target.email,
            "changed": [
                {"field": "roles", "old_value": old_roles, "new_value": wanted}
            ],
        },
    )
    db.commit()
    return _user_out(target, wanted)


@router.get("/audit-logs")
def list_audit_logs(
    action: str | None = Query(default=None, max_length=100),
    resource_type: str | None = Query(default=None, max_length=50),
    user_id: uuid.UUID | None = Query(default=None),
    created_from: datetime | None = Query(default=None),
    created_to: datetime | None = Query(default=None),
    limit: int = Query(default=20, ge=1, le=50),
    offset: int = Query(default=0, ge=0),
    current_user: User = Depends(require_permission("admin.reports")),
    db: Session = Depends(get_db),
):
    """Filterable audit viewer (Phase 15 Step 4)."""
    query = db.query(AuditLog)
    if action:
        query = query.filter(AuditLog.action.ilike(f"%{action}%"))
    if resource_type:
        query = query.filter(AuditLog.resource_type == resource_type)
    if user_id is not None:
        query = query.filter(AuditLog.user_id == user_id)
    if created_from is not None:
        query = query.filter(AuditLog.created_at >= created_from)
    if created_to is not None:
        query = query.filter(AuditLog.created_at <= created_to)
    total = query.count()
    rows = query.order_by(AuditLog.created_at.desc()).limit(limit).offset(offset).all()
    users_by_id = {
        str(user.id): user
        for user in db.query(User)
        .filter(User.id.in_({row.user_id for row in rows if row.user_id}))
        .all()
    }
    return {
        "total": total,
        "limit": limit,
        "offset": offset,
        "items": [
            {
                "id": str(row.id),
                "action": row.action,
                "resource_type": row.resource_type,
                "resource_id": (str(row.resource_id) if row.resource_id else None),
                "user": (
                    users_by_id[str(row.user_id)].full_name
                    if row.user_id and str(row.user_id) in users_by_id
                    else None
                ),
                "user_id": str(row.user_id) if row.user_id else None,
                "details": row.details,
                "created_at": (row.created_at.isoformat() if row.created_at else None),
            }
            for row in rows
        ],
    }


def _message_out(message: ContactMessage) -> dict:
    return {
        "id": str(message.id),
        "name": message.name,
        "email": message.email,
        "subject": message.subject,
        "message": message.message,
        "status": message.status.value,
        "created_at": message.created_at.isoformat() if message.created_at else None,
    }


@router.get("/contact-messages")
def list_contact_messages(
    status: ContactMessageStatus | None = Query(default=None),
    q: str | None = Query(default=None, max_length=100),
    limit: int = Query(default=20, ge=1, le=50),
    offset: int = Query(default=0, ge=0),
    current_user: User = Depends(require_permission("contact_messages.view")),
    db: Session = Depends(get_db),
):
    """Contact Us inbox (Phase 15 Step 4)."""
    query = db.query(ContactMessage)
    if status is not None:
        query = query.filter(ContactMessage.status == status)
    if q:
        like = f"%{q}%"
        query = query.filter(
            (ContactMessage.name.ilike(like))
            | (ContactMessage.email.ilike(like))
            | (ContactMessage.subject.ilike(like))
        )
    total = query.count()
    rows = (
        query.order_by(ContactMessage.created_at.desc())
        .limit(limit)
        .offset(offset)
        .all()
    )
    return {
        "total": total,
        "limit": limit,
        "offset": offset,
        "items": [_message_out(row) for row in rows],
    }


class ContactMessageUpdate(BaseModel):
    """Mark a message read or resolved."""

    model_config = ConfigDict(extra="forbid")

    status: ContactMessageStatus


@router.patch("/contact-messages/{message_id}")
def update_contact_message(
    message_id: uuid.UUID,
    payload: ContactMessageUpdate,
    current_user: User = Depends(require_permission("contact_messages.view")),
    db: Session = Depends(get_db),
):
    """Mark a contact message read / resolved, with an audit row."""
    message = db.get(ContactMessage, message_id)
    if message is None:
        raise HTTPException(status_code=404, detail="Message not found.")
    old_status = message.status
    if old_status == payload.status:
        return _message_out(message)
    message.status = payload.status
    record_audit(
        db,
        "admin.contact_message_updated",
        current_user.id,
        resource_type="contact_messages",
        resource_id=message.id,
        details={
            "email": message.email,
            "changed": [
                {
                    "field": "status",
                    "old_value": old_status.value,
                    "new_value": payload.status.value,
                }
            ],
        },
    )
    db.commit()
    return _message_out(message)

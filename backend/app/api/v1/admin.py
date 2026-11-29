"""Admin dashboard API (Phase 15 Step 1).

- ``GET /api/v1/admin/overview`` — aggregate counts for the
  dashboard landing page (active students, pending membership
  applications, active members, upcoming events) plus the most
  recent audit activity. Any staff role may read it; a pure
  Member (whose self-service pages live under ``/account``)
  gets 403.
"""

from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.db.models.access import Role, UserRole
from app.db.models.audit import AuditLog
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

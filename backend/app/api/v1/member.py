"""Member self-service profile (Phase 11 Step 1, OD-09).

A logged-in Member updates their OWN student record here — never
anyone else's. Only the five fields OD-09 allows are editable:
``phone``, ``email``, ``current_address``,
``public_directory_consent`` and ``profile_photo_consent``.
Verified fields (student ID, district, …) stay read-only and need
an admin. Every change is audited field by field
(``old_value`` -> ``new_value``), the same pattern as the admin
student edit in Phase 10 Step 2.

The link between the account and the record is
``users.student_id`` (Phase 11 Step 1 migration). An account with
no linked student — including the Founder's Super Admin — gets a
404 here, not an empty profile.
"""

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.api.v1.students import (
    EMAIL_PATTERN,
    _audit_value,
    _check_duplicates,
    _current_position_titles,
    _full_out,
)
from app.core.audit import record_audit
from app.db.models.content import Event, EventRegistration
from app.db.models.identity import Student, User
from app.db.session import get_db

router = APIRouter(prefix="/members", tags=["members"])


class MemberProfileUpdate(BaseModel):
    """The five OD-09 fields a Member may change about themself."""

    model_config = ConfigDict(extra="forbid")

    phone: str | None = Field(default=None, max_length=20)
    email: str | None = Field(default=None, max_length=255, pattern=EMAIL_PATTERN)
    current_address: str | None = None
    public_directory_consent: bool | None = None
    profile_photo_consent: bool | None = None


def _own_student_or_404(current_user: User, db: Session) -> Student:
    """The caller's linked, active student record — else 404."""
    if current_user.student_id is None:
        raise HTTPException(
            status_code=404,
            detail="No student profile is linked to this account.",
        )
    student = db.get(Student, current_user.student_id)
    if student is None or not student.is_active:
        raise HTTPException(
            status_code=404,
            detail="No student profile is linked to this account.",
        )
    return student


@router.get("/me")
def get_my_profile(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Return the caller's own student record (full shape — own data)."""
    student = _own_student_or_404(current_user, db)
    positions = _current_position_titles(db)
    return _full_out(student, positions.get(student.id))


@router.patch("/me")
def update_my_profile(
    request: Request,
    payload: MemberProfileUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Update the caller's own profile (OD-09 fields only)."""
    student = _own_student_or_404(current_user, db)
    changes = payload.model_dump(exclude_unset=True)
    if not changes:
        raise HTTPException(
            status_code=400,
            detail="No editable field was provided.",
        )
    if "email" in changes and changes["email"] is not None:
        changes["email"] = changes["email"].strip().lower()
    _check_duplicates(
        db,
        None,
        changes.get("email"),
        exclude_id=student.id,
    )
    changed_fields = sorted(changes.keys())
    old_values = {field: getattr(student, field) for field in changed_fields}
    for field, value in changes.items():
        setattr(student, field, value)
    record_audit(
        db,
        "members.profile_updated",
        user_id=current_user.id,
        resource_type="student",
        resource_id=student.id,
        details={
            "university_student_id": student.university_student_id,
            "changed": [
                {
                    "field": field,
                    "old_value": _audit_value(old_values[field]),
                    "new_value": _audit_value(changes[field]),
                }
                for field in changed_fields
            ],
        },
        ip_address=request.client.host if request.client else None,
    )
    db.commit()
    db.refresh(student)
    positions = _current_position_titles(db)
    return _full_out(student, positions.get(student.id))


@router.get("/me/registrations")
def get_my_registrations(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """The caller's own event registrations (Phase 15 Step 2).

    A Member has no ``events.*`` permission, so the admin
    registration list is closed to them — this endpoint returns
    only their own registrations, with the event details they
    need to recognise and cancel them.
    """
    student = _own_student_or_404(current_user, db)
    rows = (
        db.query(EventRegistration)
        .join(Event, Event.id == EventRegistration.event_id)
        .filter(EventRegistration.student_id == student.id)
        .order_by(Event.event_date.desc())
        .all()
    )
    return {
        "items": [
            {
                "id": str(row.id),
                "status": row.status.value,
                "registered_at": (
                    row.created_at.isoformat() if row.created_at else None
                ),
                "event": {
                    "id": str(row.event.id),
                    "title": row.event.title,
                    "title_bn": row.event.title_bn,
                    "event_date": row.event.event_date.isoformat(),
                    "end_time": (
                        row.event.end_time.isoformat() if row.event.end_time else None
                    ),
                    "status": row.event.status.value,
                    "location": row.event.location,
                },
            }
            for row in rows
        ]
    }

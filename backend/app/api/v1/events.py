"""Event CRUD & publishing lifecycle (Phase 13 Step 1).

Endpoints:
- POST /events — create (always starts as ``draft``).
- GET /events — list (filters: status, q, upcoming).
- GET /events/{id-or-slug} — detail.
- PATCH /events/{id-or-slug} — edit with field-level audit.
- DELETE /events/{id-or-slug} — only a draft event with no
  registrations can be deleted.

Slug: auto-generated from the title when not supplied
(``mock-sample-orientation-event`` style), unique (409 on a
clash). A title change never renames the slug — URLs stay
stable; the slug itself can be changed explicitly via PATCH.

Status lifecycle:
    draft -> published -> ongoing -> completed
    any non-terminal status -> cancelled
``completed`` and ``cancelled`` are terminal (409 on any
further status change).
"""

import csv
import io
import re
from datetime import datetime, timezone
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import func
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.deps import (
    can_view_student_sensitive,
    get_current_user,
    require_permission,
)
from app.api.v1.students import _audit_value, _basic_out, _full_out
from app.core.audit import record_audit
from app.db.models.content import (
    Event,
    EventRegistration,
    EventStatus,
    RegistrationStatus,
)
from app.db.models.identity import Student, User
from app.db.session import get_db

router = APIRouter(prefix="/events", tags=["events"])

ACTIVE_REGISTRATION_STATUSES = (
    RegistrationStatus.REGISTERED,
    RegistrationStatus.ATTENDED,
)

ALLOWED_TRANSITIONS: dict[EventStatus, set[EventStatus]] = {
    EventStatus.DRAFT: {EventStatus.PUBLISHED, EventStatus.CANCELLED},
    EventStatus.PUBLISHED: {
        EventStatus.ONGOING,
        EventStatus.COMPLETED,
        EventStatus.CANCELLED,
    },
    EventStatus.ONGOING: {EventStatus.COMPLETED, EventStatus.CANCELLED},
    EventStatus.COMPLETED: set(),
    EventStatus.CANCELLED: set(),
}

SLUG_PATTERN = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")


def _slugify(title: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")
    return slug or "event"


def _check_slug_format(slug: str) -> None:
    if not SLUG_PATTERN.match(slug):
        raise HTTPException(
            status_code=400,
            detail=(
                "slug must use lowercase letters, digits and hyphens "
                "only (e.g. annual-sports-day)."
            ),
        )


def _json_value(value):
    if isinstance(value, datetime):
        return value.isoformat()
    if hasattr(value, "value"):
        return value.value
    return _audit_value(value)


def _registration_count(db: Session, event_id: UUID) -> int:
    return (
        db.query(func.count(EventRegistration.id))
        .filter(
            EventRegistration.event_id == event_id,
            EventRegistration.status.in_(ACTIVE_REGISTRATION_STATUSES),
        )
        .scalar()
        or 0
    )


def _event_out(event: Event, db: Session, detail: bool = False) -> dict:
    data = {
        "id": str(event.id),
        "slug": event.slug,
        "title": event.title,
        "title_bn": event.title_bn,
        "event_date": event.event_date.isoformat(),
        "end_time": (event.end_time.isoformat() if event.end_time else None),
        "location": event.location,
        "status": event.status.value,
        "max_participants": event.max_participants,
        "registration_open": event.registration_open,
        "registrations_count": _registration_count(db, event.id),
    }
    if detail:
        data["description"] = event.description
        data["description_bn"] = event.description_bn
        data["cover_image_url"] = event.cover_image_url
        data["created_by_id"] = (
            str(event.created_by_id) if event.created_by_id else None
        )
    return data


def _get_event_or_404(db: Session, event_ref: str) -> Event:
    """Look an event up by UUID id or by slug."""
    event = None
    try:
        event = db.get(Event, UUID(event_ref))
    except ValueError:
        event = None
    if event is None:
        event = db.query(Event).filter_by(slug=event_ref).first()
    if event is None:
        raise HTTPException(status_code=404, detail="Event not found.")
    return event


def _check_times(event_date: datetime, end_time: datetime | None) -> None:
    if end_time is not None and end_time < event_date:
        raise HTTPException(
            status_code=400,
            detail="end_time must be on or after event_date.",
        )


def _unique_slug(db: Session, base: str, exclude_id: UUID | None = None) -> str:
    """Slugify a title and de-duplicate with -2, -3, ..."""
    slug = _slugify(base)[:180]
    candidate = slug
    suffix = 2
    while True:
        query = db.query(Event).filter_by(slug=candidate)
        if exclude_id is not None:
            query = query.filter(Event.id != exclude_id)
        if query.first() is None:
            return candidate
        candidate = f"{slug}-{suffix}"
        suffix += 1


class EventCreate(BaseModel):
    """Create an event — it always starts as a draft."""

    model_config = ConfigDict(extra="forbid")

    title: str = Field(min_length=1, max_length=200)
    title_bn: str | None = Field(default=None, max_length=200)
    slug: str | None = Field(default=None, max_length=200)
    description: str | None = None
    description_bn: str | None = None
    event_date: datetime
    end_time: datetime | None = None
    location: str | None = Field(default=None, max_length=255)
    max_participants: int | None = Field(default=None, ge=1)
    registration_open: bool = True
    cover_image_url: str | None = Field(default=None, max_length=500)


class EventUpdate(BaseModel):
    """Partial event update (any field may change)."""

    model_config = ConfigDict(extra="forbid")

    title: str | None = Field(default=None, min_length=1, max_length=200)
    title_bn: str | None = Field(default=None, max_length=200)
    slug: str | None = Field(default=None, max_length=200)
    description: str | None = None
    description_bn: str | None = None
    event_date: datetime | None = None
    end_time: datetime | None = None
    location: str | None = Field(default=None, max_length=255)
    max_participants: int | None = Field(default=None, ge=1)
    registration_open: bool | None = None
    cover_image_url: str | None = Field(default=None, max_length=500)
    status: EventStatus | None = None


@router.post("", status_code=201)
def create_event(
    request: Request,
    payload: EventCreate,
    current_user: User = Depends(require_permission("events.create")),
    db: Session = Depends(get_db),
):
    """Create an event (draft). Slug is auto-generated from the
    title unless one is supplied."""
    _check_times(payload.event_date, payload.end_time)
    if payload.slug is not None:
        _check_slug_format(payload.slug)
        slug = payload.slug
        if db.query(Event).filter_by(slug=slug).first() is not None:
            raise HTTPException(
                status_code=409,
                detail="An event with this slug already exists.",
            )
    else:
        slug = _unique_slug(db, payload.title)
    event = Event(
        title=payload.title.strip(),
        title_bn=(payload.title_bn or "").strip() or None,
        slug=slug,
        description=(payload.description or "").strip() or None,
        description_bn=(payload.description_bn or "").strip() or None,
        event_date=payload.event_date,
        end_time=payload.end_time,
        location=(payload.location or "").strip() or None,
        max_participants=payload.max_participants,
        registration_open=payload.registration_open,
        cover_image_url=(payload.cover_image_url or "").strip() or None,
        status=EventStatus.DRAFT,
        created_by_id=current_user.id,
    )
    db.add(event)
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=409,
            detail="An event with this slug already exists.",
        )
    record_audit(
        db,
        "events.created",
        user_id=current_user.id,
        resource_type="event",
        resource_id=event.id,
        details={
            "title": event.title,
            "slug": event.slug,
            "status": event.status.value,
        },
        ip_address=request.client.host if request.client else None,
    )
    db.commit()
    db.refresh(event)
    return _event_out(event, db, detail=True)


@router.get("")
def list_events(
    status: EventStatus | None = Query(default=None),
    q: str | None = Query(default=None, max_length=100),
    upcoming: bool = Query(default=False),
    limit: int = Query(default=20, ge=1, le=50),
    offset: int = Query(default=0, ge=0),
    current_user: User = Depends(require_permission("events.view")),
    db: Session = Depends(get_db),
):
    """List events (soonest first), with status/search filters."""
    query = db.query(Event)
    if status is not None:
        query = query.filter(Event.status == status)
    if q:
        query = query.filter(Event.title.ilike(f"%{q}%"))
    if upcoming:
        query = query.filter(Event.event_date >= datetime.now(timezone.utc))
    total = query.count()
    rows = query.order_by(Event.event_date.asc()).limit(limit).offset(offset).all()
    return {
        "total": total,
        "limit": limit,
        "offset": offset,
        "items": [_event_out(row, db) for row in rows],
    }


@router.get("/{event_ref}")
def get_event(
    event_ref: str,
    current_user: User = Depends(require_permission("events.view")),
    db: Session = Depends(get_db),
):
    """One event, by id or by slug."""
    event = _get_event_or_404(db, event_ref)
    return _event_out(event, db, detail=True)


@router.patch("/{event_ref}")
def update_event(
    request: Request,
    event_ref: str,
    payload: EventUpdate,
    current_user: User = Depends(require_permission("events.edit")),
    db: Session = Depends(get_db),
):
    """Edit an event (field-level audit). Status changes follow
    the publishing lifecycle; other fields update freely."""
    event = _get_event_or_404(db, event_ref)
    changes = payload.model_dump(exclude_unset=True)
    if not changes:
        raise HTTPException(
            status_code=400,
            detail="No editable field was provided.",
        )
    if "status" in changes:
        new_status = changes["status"]
        if new_status not in ALLOWED_TRANSITIONS[event.status]:
            raise HTTPException(
                status_code=409,
                detail=(
                    f"Cannot change status from {event.status.value} "
                    f"to {new_status.value}."
                ),
            )
    new_start = changes.get("event_date", event.event_date)
    new_end = changes.get("end_time", event.end_time)
    _check_times(new_start, new_end)
    if "title" in changes:
        changes["title"] = changes["title"].strip()
    if "title_bn" in changes and changes["title_bn"] is not None:
        changes["title_bn"] = changes["title_bn"].strip() or None
    if "slug" in changes and changes["slug"] is not None:
        _check_slug_format(changes["slug"])
        clash = (
            db.query(Event)
            .filter(Event.slug == changes["slug"], Event.id != event.id)
            .first()
        )
        if clash is not None:
            raise HTTPException(
                status_code=409,
                detail="An event with this slug already exists.",
            )
    if "max_participants" in changes and changes["max_participants"] is not None:
        current_count = _registration_count(db, event.id)
        if changes["max_participants"] < current_count:
            raise HTTPException(
                status_code=409,
                detail=(
                    "max_participants cannot be lower than the number "
                    "of registered participants."
                ),
            )
    for field in ("description", "description_bn", "location", "cover_image_url"):
        if field in changes and changes[field] is not None:
            changes[field] = changes[field].strip() or None
    changed_fields = sorted(changes.keys())
    old_values = {field: getattr(event, field) for field in changed_fields}
    for field, value in changes.items():
        setattr(event, field, value)
    record_audit(
        db,
        "events.updated",
        user_id=current_user.id,
        resource_type="event",
        resource_id=event.id,
        details={
            "title": event.title,
            "slug": event.slug,
            "changed": [
                {
                    "field": field,
                    "old_value": _json_value(old_values[field]),
                    "new_value": _json_value(changes[field]),
                }
                for field in changed_fields
            ],
        },
        ip_address=request.client.host if request.client else None,
    )
    db.commit()
    db.refresh(event)
    return _event_out(event, db, detail=True)


@router.delete("/{event_ref}")
def delete_event(
    request: Request,
    event_ref: str,
    current_user: User = Depends(require_permission("events.edit")),
    db: Session = Depends(get_db),
):
    """Delete a draft event that has no registrations."""
    event = _get_event_or_404(db, event_ref)
    if event.status != EventStatus.DRAFT:
        raise HTTPException(
            status_code=409,
            detail="Only a draft event can be deleted.",
        )
    if event.registrations:
        raise HTTPException(
            status_code=409,
            detail="An event with registrations cannot be deleted.",
        )
    record_audit(
        db,
        "events.deleted",
        user_id=current_user.id,
        resource_type="event",
        resource_id=event.id,
        details={
            "title": event.title,
            "slug": event.slug,
            "status": event.status.value,
        },
        ip_address=request.client.host if request.client else None,
    )
    db.delete(event)
    db.commit()
    return {"deleted": True, "id": str(event.id)}


# ---------------------------------------------------------------------------
# Registrations & attendance (Phase 13 Step 2)
# ---------------------------------------------------------------------------


class AdminRegisterRequest(BaseModel):
    """Register any active student (admin/organiser)."""

    student_id: UUID


class AttendanceRequest(BaseModel):
    """Mark a registration attended (only that transition exists)."""

    status: RegistrationStatus


def _registration_out(registration: EventRegistration, privileged: bool) -> dict:
    shape = _full_out if privileged else _basic_out
    return {
        "id": str(registration.id),
        "event_id": str(registration.event_id),
        "student_id": str(registration.student_id),
        "student": shape(registration.student, None),
        "status": registration.status.value,
        "registered_at": registration.created_at.isoformat(),
    }


def _check_registration_allowed(db: Session, event: Event, student: Student) -> None:
    """409 guards shared by self-service and admin registration."""
    if event.status not in (EventStatus.PUBLISHED, EventStatus.ONGOING):
        raise HTTPException(
            status_code=409,
            detail=("Registration is only open for published or ongoing " "events."),
        )
    if not event.registration_open:
        raise HTTPException(
            status_code=409,
            detail="Registration is closed for this event.",
        )
    deadline = event.end_time or event.event_date
    if deadline < datetime.now(timezone.utc):
        raise HTTPException(
            status_code=409,
            detail="The event has already ended.",
        )
    if not student.is_active:
        raise HTTPException(
            status_code=409,
            detail="An inactive student cannot register for an event.",
        )
    if (
        event.max_participants is not None
        and _registration_count(db, event.id) >= event.max_participants
    ):
        raise HTTPException(
            status_code=409,
            detail="This event is full.",
        )


def _register_student(
    request: Request,
    db: Session,
    event: Event,
    student: Student,
    current_user: User,
) -> EventRegistration:
    """Create a registration, or reactivate a cancelled one.

    A cancelled registration does not block re-registration: the
    same row flips back to ``registered`` (the unique constraint
    on (event_id, student_id) stays satisfied).
    """
    _check_registration_allowed(db, event, student)
    existing = (
        db.query(EventRegistration)
        .filter_by(event_id=event.id, student_id=student.id)
        .first()
    )
    if existing is not None:
        if existing.status in ACTIVE_REGISTRATION_STATUSES:
            raise HTTPException(
                status_code=409,
                detail="This student is already registered for the event.",
            )
        existing.status = RegistrationStatus.REGISTERED
        registration = existing
    else:
        registration = EventRegistration(
            event_id=event.id,
            student_id=student.id,
            status=RegistrationStatus.REGISTERED,
        )
        db.add(registration)
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=409,
            detail="This student is already registered for the event.",
        )
    record_audit(
        db,
        "event_registrations.registered",
        user_id=current_user.id,
        resource_type="event_registration",
        resource_id=registration.id,
        details={
            "event_id": str(event.id),
            "event_slug": event.slug,
            "university_student_id": student.university_student_id,
            "status": RegistrationStatus.REGISTERED.value,
        },
        ip_address=request.client.host if request.client else None,
    )
    db.commit()
    db.refresh(registration)
    return registration


def _own_student_or_404(current_user: User) -> Student:
    """The caller's linked student record (self-service only)."""
    if current_user.student_id is None:
        raise HTTPException(
            status_code=404,
            detail="Your account is not linked to a student record.",
        )
    # The relationship is loaded from the same session via the user.
    return current_user.student


@router.post("/{event_ref}/register", status_code=201)
def register_self(
    request: Request,
    event_ref: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Register the caller's own linked student record."""
    event = _get_event_or_404(db, event_ref)
    student = _own_student_or_404(current_user)
    registration = _register_student(request, db, event, student, current_user)
    privileged = can_view_student_sensitive(current_user, db)
    return _registration_out(registration, privileged)


@router.delete("/{event_ref}/register")
def cancel_own_registration(
    request: Request,
    event_ref: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Cancel the caller's own registration (frees the seat)."""
    event = _get_event_or_404(db, event_ref)
    student = _own_student_or_404(current_user)
    registration = (
        db.query(EventRegistration)
        .filter_by(event_id=event.id, student_id=student.id)
        .first()
    )
    if registration is None or (registration.status == RegistrationStatus.CANCELLED):
        raise HTTPException(status_code=404, detail="No active registration found.")
    if registration.status == RegistrationStatus.ATTENDED:
        raise HTTPException(
            status_code=409,
            detail="An attended registration cannot be cancelled.",
        )
    registration.status = RegistrationStatus.CANCELLED
    record_audit(
        db,
        "event_registrations.cancelled",
        user_id=current_user.id,
        resource_type="event_registration",
        resource_id=registration.id,
        details={
            "event_id": str(event.id),
            "event_slug": event.slug,
            "university_student_id": student.university_student_id,
            "changed": [
                {
                    "field": "status",
                    "old_value": RegistrationStatus.REGISTERED.value,
                    "new_value": RegistrationStatus.CANCELLED.value,
                }
            ],
        },
        ip_address=request.client.host if request.client else None,
    )
    db.commit()
    return {"cancelled": True, "id": str(registration.id)}


@router.post("/{event_ref}/registrations", status_code=201)
def register_student_admin(
    request: Request,
    event_ref: str,
    payload: AdminRegisterRequest,
    current_user: User = Depends(require_permission("events.edit")),
    db: Session = Depends(get_db),
):
    """Register any active student (admin/organiser)."""
    event = _get_event_or_404(db, event_ref)
    student = db.get(Student, payload.student_id)
    if student is None:
        raise HTTPException(status_code=404, detail="Student not found.")
    registration = _register_student(request, db, event, student, current_user)
    privileged = can_view_student_sensitive(current_user, db)
    return _registration_out(registration, privileged)


@router.get("/{event_ref}/registrations")
def list_registrations(
    event_ref: str,
    status: RegistrationStatus | None = Query(default=None),
    limit: int = Query(default=20, ge=1, le=50),
    offset: int = Query(default=0, ge=0),
    current_user: User = Depends(require_permission("events.view")),
    db: Session = Depends(get_db),
):
    """Participants of an event, privacy-shaped for the caller."""
    event = _get_event_or_404(db, event_ref)
    query = (
        db.query(EventRegistration)
        .join(Student, Student.id == EventRegistration.student_id)
        .filter(EventRegistration.event_id == event.id)
    )
    if status is not None:
        query = query.filter(EventRegistration.status == status)
    total = query.count()
    rows = query.order_by(Student.full_name.asc()).limit(limit).offset(offset).all()
    privileged = can_view_student_sensitive(current_user, db)
    return {
        "total": total,
        "limit": limit,
        "offset": offset,
        "items": [_registration_out(row, privileged) for row in rows],
    }


@router.patch("/{event_ref}/registrations/{registration_id}")
def mark_attendance(
    request: Request,
    event_ref: str,
    registration_id: UUID,
    payload: AttendanceRequest,
    current_user: User = Depends(require_permission("events.edit")),
    db: Session = Depends(get_db),
):
    """Mark a registration attended (only from ``registered``)."""
    event = _get_event_or_404(db, event_ref)
    if payload.status != RegistrationStatus.ATTENDED:
        raise HTTPException(
            status_code=400,
            detail="Only marking attendance (attended) is supported here.",
        )
    registration = (
        db.query(EventRegistration)
        .filter_by(id=registration_id, event_id=event.id)
        .first()
    )
    if registration is None:
        raise HTTPException(status_code=404, detail="Registration not found.")
    if registration.status != RegistrationStatus.REGISTERED:
        raise HTTPException(
            status_code=409,
            detail=("Only a registered participant can be marked attended."),
        )
    registration.status = RegistrationStatus.ATTENDED
    record_audit(
        db,
        "event_registrations.attended",
        user_id=current_user.id,
        resource_type="event_registration",
        resource_id=registration.id,
        details={
            "event_id": str(event.id),
            "event_slug": event.slug,
            "university_student_id": registration.student.university_student_id,
            "changed": [
                {
                    "field": "status",
                    "old_value": RegistrationStatus.REGISTERED.value,
                    "new_value": RegistrationStatus.ATTENDED.value,
                }
            ],
        },
        ip_address=request.client.host if request.client else None,
    )
    db.commit()
    db.refresh(registration)
    privileged = can_view_student_sensitive(current_user, db)
    return _registration_out(registration, privileged)


@router.get("/{event_ref}/registrations/export")
def export_registrations(
    event_ref: str,
    current_user: User = Depends(require_permission("events.view")),
    db: Session = Depends(get_db),
):
    """Download the participant list as CSV (privacy-shaped)."""
    event = _get_event_or_404(db, event_ref)
    privileged = can_view_student_sensitive(current_user, db)
    if privileged:
        columns = [
            "full_name",
            "full_name_bn",
            "university_student_id",
            "department_code",
            "session",
            "status",
            "phone",
            "email",
            "registered_at",
        ]
    else:
        columns = [
            "full_name",
            "full_name_bn",
            "department_code",
            "session",
            "status",
            "registered_at",
        ]
    rows = (
        db.query(EventRegistration)
        .join(Student, Student.id == EventRegistration.student_id)
        .filter(EventRegistration.event_id == event.id)
        .order_by(Student.full_name.asc())
        .all()
    )

    def generate():
        buffer = io.StringIO()
        writer = csv.DictWriter(buffer, fieldnames=columns)
        writer.writeheader()
        yield buffer.getvalue()
        for row in rows:
            student = row.student
            record = {
                "full_name": student.full_name,
                "full_name_bn": student.full_name_bn or "",
                "department_code": student.department.code,
                "session": student.session,
                "status": row.status.value,
                "registered_at": row.created_at.isoformat(),
            }
            if privileged:
                record["university_student_id"] = student.university_student_id
                record["phone"] = student.phone or ""
                record["email"] = student.email or ""
            writer.writerow(record)
            yield buffer.getvalue()
            buffer.seek(0)
            buffer.truncate(0)

    stamp = datetime.now(timezone.utc).strftime("%Y%m%d")
    return StreamingResponse(
        generate(),
        media_type="text/csv",
        headers={
            "Content-Disposition": (
                f"attachment; filename=event-{event.slug}-" f"registrations-{stamp}.csv"
            )
        },
    )

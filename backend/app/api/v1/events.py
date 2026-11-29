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

import re
from datetime import datetime, timezone
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import func
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.deps import require_permission
from app.api.v1.students import _audit_value
from app.core.audit import record_audit
from app.db.models.content import (
    Event,
    EventRegistration,
    EventStatus,
    RegistrationStatus,
)
from app.db.models.identity import User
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

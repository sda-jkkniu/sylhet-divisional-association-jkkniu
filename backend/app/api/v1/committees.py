"""Committee CRUD & term lifecycle (Phase 12 Step 1).

Endpoints (all under ``/api/v1/committees``):

- ``POST ""`` — create a committee (``committees.manage``).
- ``GET ""`` — list, with ``committee_type``, ``is_current``
  and name filters (``committees.view``).
- ``GET /{id}`` — detail with positions and members
  (``committees.view``). Members are privacy-shaped: executive
  roles see the full student record, others the basic shape.
- ``PATCH /{id}`` — edit, with field-level audit
  (``committees.manage``).
- ``DELETE /{id}`` — delete an empty, non-current committee
  (``committees.manage``).

The ``is_current`` rule is per ``committee_type`` (Founder
clarification): one active Executive committee AND one active
Advisory council may coexist. Marking a committee current
archives only the previous current committee of the SAME type.
"""

from datetime import date
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.orm import Session

from app.api.deps import can_view_student_sensitive, require_permission
from app.api.v1.students import _audit_value, _basic_out, _full_out
from app.core.audit import record_audit
from app.db.models.committee import (
    Committee,
    CommitteeType,
)
from app.db.models.identity import User
from app.db.session import get_db

router = APIRouter(prefix="/committees", tags=["committees"])


class CommitteeCreate(BaseModel):
    """Create a committee (term dates are required)."""

    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1, max_length=150)
    name_bn: str | None = Field(default=None, max_length=150)
    committee_type: CommitteeType = CommitteeType.EXECUTIVE
    term_start: date
    term_end: date
    is_current: bool = False
    description: str | None = None


class CommitteeUpdate(BaseModel):
    """Partial committee update (any field may change)."""

    model_config = ConfigDict(extra="forbid")

    name: str | None = Field(default=None, min_length=1, max_length=150)
    name_bn: str | None = Field(default=None, max_length=150)
    committee_type: CommitteeType | None = None
    term_start: date | None = None
    term_end: date | None = None
    is_current: bool | None = None
    description: str | None = None


def _json_value(value):
    """Audit-safe value: dates as ISO strings, enums as values."""
    if isinstance(value, date):
        return value.isoformat()
    if hasattr(value, "value"):
        return value.value
    return _audit_value(value)


def _committee_out(committee: Committee, detail: bool = False) -> dict:
    data = {
        "id": str(committee.id),
        "name": committee.name,
        "name_bn": committee.name_bn,
        "committee_type": committee.committee_type.value,
        "term_start": committee.term_start.isoformat(),
        "term_end": committee.term_end.isoformat(),
        "is_current": committee.is_current,
        "description": committee.description,
        "positions_count": len(committee.positions),
        "members_count": len(committee.members),
    }
    if detail:
        data["positions"] = [
            {
                "id": str(position.id),
                "title": position.title,
                "title_bn": position.title_bn,
                "max_members": position.max_members,
                "sort_order": position.sort_order,
                "members_count": len(position.members),
            }
            for position in sorted(
                committee.positions,
                key=lambda p: (p.sort_order, p.title),
            )
        ]
        data["members"] = [
            {
                "id": str(member.id),
                "student_id": str(member.student_id),
                "position": {
                    "id": str(member.position.id),
                    "title": member.position.title,
                },
                "assigned_at": member.created_at.isoformat(),
            }
            for member in sorted(
                committee.members,
                key=lambda m: (m.position.sort_order, m.position.title),
            )
        ]
    return data


def _committee_detail_out(
    committee: Committee, db: Session, current_user: User
) -> dict:
    """Detail with members privacy-shaped for the caller."""
    privileged = can_view_student_sensitive(current_user, db)
    data = _committee_out(committee, detail=True)
    shape = _full_out if privileged else _basic_out
    # Same order as _committee_out's members list, so the zip lines up.
    members = sorted(
        committee.members,
        key=lambda m: (m.position.sort_order, m.position.title),
    )
    for member_out, member in zip(data["members"], members):
        member_out["student"] = shape(member.student, member.position.title)
    return data


def _check_term(term_start: date, term_end: date) -> None:
    """A term must end on or after the day it starts."""
    if term_end < term_start:
        raise HTTPException(
            status_code=400,
            detail="term_end must be on or after term_start.",
        )


def _archive_same_type_currents(
    db: Session,
    committee: Committee,
    current_user: User,
    request: Request,
) -> list[str]:
    """Archive the previous current committee(s) of the same type.

    Only the same ``committee_type`` is touched — an Executive
    committee going current never archives the Advisory council.
    Returns the archived committees' ids.
    """
    archived = []
    others = (
        db.query(Committee)
        .filter(
            Committee.id != committee.id,
            Committee.committee_type == committee.committee_type,
            Committee.is_current.is_(True),
        )
        .all()
    )
    for other in others:
        other.is_current = False
        record_audit(
            db,
            "committees.current_changed",
            user_id=current_user.id,
            resource_type="committee",
            resource_id=other.id,
            details={
                "name": other.name,
                "committee_type": other.committee_type.value,
                "changed": [
                    {
                        "field": "is_current",
                        "old_value": True,
                        "new_value": False,
                    }
                ],
            },
            ip_address=request.client.host if request.client else None,
        )
        archived.append(str(other.id))
    return archived


def _get_committee_or_404(db: Session, committee_id: UUID) -> Committee:
    committee = db.get(Committee, committee_id)
    if committee is None:
        raise HTTPException(status_code=404, detail="Committee not found.")
    return committee


@router.post("", status_code=201)
def create_committee(
    request: Request,
    payload: CommitteeCreate,
    current_user: User = Depends(require_permission("committees.manage")),
    db: Session = Depends(get_db),
):
    """Create a committee (Executive, Advisory or other)."""
    _check_term(payload.term_start, payload.term_end)
    committee = Committee(
        name=payload.name.strip(),
        name_bn=(payload.name_bn or "").strip() or None,
        committee_type=payload.committee_type,
        term_start=payload.term_start,
        term_end=payload.term_end,
        is_current=payload.is_current,
        description=(payload.description or "").strip() or None,
    )
    db.add(committee)
    db.flush()
    archived = []
    if committee.is_current:
        archived = _archive_same_type_currents(db, committee, current_user, request)
    record_audit(
        db,
        "committees.created",
        user_id=current_user.id,
        resource_type="committee",
        resource_id=committee.id,
        details={
            "name": committee.name,
            "committee_type": committee.committee_type.value,
            "archived_previous": archived,
        },
        ip_address=request.client.host if request.client else None,
    )
    db.commit()
    db.refresh(committee)
    return _committee_out(committee, detail=True)


@router.get("")
def list_committees(
    q: str | None = Query(default=None, max_length=100),
    committee_type: CommitteeType | None = Query(default=None),
    is_current: bool | None = Query(default=None),
    limit: int = Query(default=20, ge=1),
    offset: int = Query(default=0, ge=0),
    current_user: User = Depends(require_permission("committees.view")),
    db: Session = Depends(get_db),
):
    """List committees, with type / current / name filters."""
    query = db.query(Committee)
    if committee_type is not None:
        query = query.filter(Committee.committee_type == committee_type)
    if is_current is not None:
        query = query.filter(Committee.is_current.is_(is_current))
    if q:
        query = query.filter(Committee.name.ilike(f"%{q}%"))
    total = query.count()
    limit = min(max(limit, 1), 50)
    rows = query.order_by(Committee.term_start.desc()).offset(offset).limit(limit).all()
    return {
        "total": total,
        "limit": limit,
        "offset": offset,
        "items": [_committee_out(row) for row in rows],
    }


@router.get("/{committee_id}")
def get_committee(
    committee_id: UUID,
    current_user: User = Depends(require_permission("committees.view")),
    db: Session = Depends(get_db),
):
    """Committee detail, with positions and members."""
    committee = _get_committee_or_404(db, committee_id)
    return _committee_detail_out(committee, db, current_user)


@router.patch("/{committee_id}")
def update_committee(
    request: Request,
    committee_id: UUID,
    payload: CommitteeUpdate,
    current_user: User = Depends(require_permission("committees.manage")),
    db: Session = Depends(get_db),
):
    """Edit a committee (field-level audit)."""
    committee = _get_committee_or_404(db, committee_id)
    changes = payload.model_dump(exclude_unset=True)
    if not changes:
        raise HTTPException(
            status_code=400,
            detail="No editable field was provided.",
        )
    if "name" in changes:
        changes["name"] = changes["name"].strip()
    if "name_bn" in changes and changes["name_bn"] is not None:
        changes["name_bn"] = changes["name_bn"].strip() or None
    if "description" in changes and changes["description"] is not None:
        changes["description"] = changes["description"].strip() or None
    new_start = changes.get("term_start", committee.term_start)
    new_end = changes.get("term_end", committee.term_end)
    _check_term(new_start, new_end)
    changed_fields = sorted(changes.keys())
    old_values = {field: getattr(committee, field) for field in changed_fields}
    for field, value in changes.items():
        setattr(committee, field, value)
    archived = []
    if committee.is_current:
        archived = _archive_same_type_currents(db, committee, current_user, request)
    record_audit(
        db,
        "committees.updated",
        user_id=current_user.id,
        resource_type="committee",
        resource_id=committee.id,
        details={
            "name": committee.name,
            "committee_type": committee.committee_type.value,
            "archived_previous": archived,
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
    db.refresh(committee)
    return _committee_out(committee, detail=True)


@router.delete("/{committee_id}")
def delete_committee(
    request: Request,
    committee_id: UUID,
    current_user: User = Depends(require_permission("committees.manage")),
    db: Session = Depends(get_db),
):
    """Delete an empty, non-current committee.

    History is preserved: a committee with positions or members,
    or the current committee of its type, cannot be deleted.
    """
    committee = _get_committee_or_404(db, committee_id)
    if committee.is_current:
        raise HTTPException(
            status_code=409,
            detail="The current committee cannot be deleted.",
        )
    if committee.positions or committee.members:
        raise HTTPException(
            status_code=409,
            detail="A committee with positions or members cannot be deleted.",
        )
    record_audit(
        db,
        "committees.deleted",
        user_id=current_user.id,
        resource_type="committee",
        resource_id=committee.id,
        details={
            "name": committee.name,
            "committee_type": committee.committee_type.value,
            "term_start": committee.term_start.isoformat(),
            "term_end": committee.term_end.isoformat(),
        },
        ip_address=request.client.host if request.client else None,
    )
    db.delete(committee)
    db.commit()
    return {"deleted": True, "id": str(committee.id)}

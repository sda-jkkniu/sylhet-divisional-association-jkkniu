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
from sqlalchemy import func
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.deps import can_view_student_sensitive, require_permission
from app.api.v1.students import _audit_value, _basic_out, _full_out
from app.core.audit import record_audit
from app.db.models.committee import (
    Committee,
    CommitteeMember,
    CommitteePosition,
    CommitteeType,
)
from app.db.models.identity import Student, User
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


def _position_out(position: CommitteePosition) -> dict:
    return {
        "id": str(position.id),
        "committee_id": str(position.committee_id),
        "title": position.title,
        "title_bn": position.title_bn,
        "max_members": position.max_members,
        "sort_order": position.sort_order,
        "members_count": len(position.members),
    }


def _member_out(member: CommitteeMember, privileged: bool) -> dict:
    shape = _full_out if privileged else _basic_out
    return {
        "id": str(member.id),
        "committee_id": str(member.committee_id),
        "student_id": str(member.student_id),
        "position": {
            "id": str(member.position.id),
            "title": member.position.title,
        },
        "student": shape(member.student, member.position.title),
        "assigned_at": member.created_at.isoformat(),
    }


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
            _position_out(position)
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
    members = sorted(
        committee.members,
        key=lambda m: (m.position.sort_order, m.position.title),
    )
    data["members"] = [_member_out(member, privileged) for member in members]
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


# ---------------------------------------------------------------------------
# Positions (Phase 12 Step 2)
# ---------------------------------------------------------------------------


class PositionCreate(BaseModel):
    """Create a position inside a committee."""

    model_config = ConfigDict(extra="forbid")

    title: str = Field(min_length=1, max_length=100)
    title_bn: str | None = Field(default=None, max_length=100)
    max_members: int | None = Field(default=None, ge=1)
    sort_order: int = Field(default=0)


class PositionUpdate(BaseModel):
    """Partial position update."""

    model_config = ConfigDict(extra="forbid")

    title: str | None = Field(default=None, min_length=1, max_length=100)
    title_bn: str | None = Field(default=None, max_length=100)
    max_members: int | None = Field(default=None, ge=1)
    sort_order: int | None = None


def _get_position_or_404(
    db: Session, committee: Committee, position_id: UUID
) -> CommitteePosition:
    position = (
        db.query(CommitteePosition)
        .filter_by(id=position_id, committee_id=committee.id)
        .first()
    )
    if position is None:
        raise HTTPException(
            status_code=404, detail="Position not found in this committee."
        )
    return position


@router.post("/{committee_id}/positions", status_code=201)
def create_position(
    request: Request,
    committee_id: UUID,
    payload: PositionCreate,
    current_user: User = Depends(require_permission("committees.manage")),
    db: Session = Depends(get_db),
):
    """Add a position to a committee."""
    committee = _get_committee_or_404(db, committee_id)
    position = CommitteePosition(
        committee_id=committee.id,
        title=payload.title.strip(),
        title_bn=(payload.title_bn or "").strip() or None,
        max_members=payload.max_members,
        sort_order=payload.sort_order,
    )
    db.add(position)
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=409,
            detail="A position with this title already exists in the committee.",
        )
    record_audit(
        db,
        "committee_positions.created",
        user_id=current_user.id,
        resource_type="committee_position",
        resource_id=position.id,
        details={
            "committee_id": str(committee.id),
            "committee_name": committee.name,
            "title": position.title,
            "max_members": position.max_members,
        },
        ip_address=request.client.host if request.client else None,
    )
    db.commit()
    db.refresh(position)
    return _position_out(position)


@router.patch("/{committee_id}/positions/{position_id}")
def update_position(
    request: Request,
    committee_id: UUID,
    position_id: UUID,
    payload: PositionUpdate,
    current_user: User = Depends(require_permission("committees.manage")),
    db: Session = Depends(get_db),
):
    """Edit a position (field-level audit)."""
    committee = _get_committee_or_404(db, committee_id)
    position = _get_position_or_404(db, committee, position_id)
    changes = payload.model_dump(exclude_unset=True)
    if not changes:
        raise HTTPException(
            status_code=400,
            detail="No editable field was provided.",
        )
    if "title" in changes:
        changes["title"] = changes["title"].strip()
        clash = (
            db.query(CommitteePosition)
            .filter(
                CommitteePosition.committee_id == committee.id,
                CommitteePosition.id != position.id,
                func.lower(CommitteePosition.title) == changes["title"].lower(),
            )
            .first()
        )
        if clash is not None:
            raise HTTPException(
                status_code=409,
                detail="A position with this title already exists in the committee.",
            )
    if "title_bn" in changes and changes["title_bn"] is not None:
        changes["title_bn"] = changes["title_bn"].strip() or None
    if "max_members" in changes and changes["max_members"] is not None:
        if len(position.members) > changes["max_members"]:
            raise HTTPException(
                status_code=409,
                detail=(
                    "max_members cannot be lower than the number of "
                    "members already in this position."
                ),
            )
    changed_fields = sorted(changes.keys())
    old_values = {field: getattr(position, field) for field in changed_fields}
    for field, value in changes.items():
        setattr(position, field, value)
    record_audit(
        db,
        "committee_positions.updated",
        user_id=current_user.id,
        resource_type="committee_position",
        resource_id=position.id,
        details={
            "committee_id": str(committee.id),
            "title": position.title,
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
    db.refresh(position)
    return _position_out(position)


@router.delete("/{committee_id}/positions/{position_id}")
def delete_position(
    request: Request,
    committee_id: UUID,
    position_id: UUID,
    current_user: User = Depends(require_permission("committees.manage")),
    db: Session = Depends(get_db),
):
    """Delete a position that has no members assigned."""
    committee = _get_committee_or_404(db, committee_id)
    position = _get_position_or_404(db, committee, position_id)
    if position.members:
        raise HTTPException(
            status_code=409,
            detail="A position with members cannot be deleted.",
        )
    record_audit(
        db,
        "committee_positions.deleted",
        user_id=current_user.id,
        resource_type="committee_position",
        resource_id=position.id,
        details={
            "committee_id": str(committee.id),
            "title": position.title,
        },
        ip_address=request.client.host if request.client else None,
    )
    db.delete(position)
    db.commit()
    return {"deleted": True, "id": str(position.id)}


# ---------------------------------------------------------------------------
# Member assignments (Phase 12 Step 2)
# ---------------------------------------------------------------------------


class MemberAssignRequest(BaseModel):
    """Assign a student to a position."""

    student_id: UUID
    position_id: UUID


class MemberChangeRequest(BaseModel):
    """Move a member to another position in the same committee."""

    position_id: UUID


def _check_term_overlap(
    db: Session,
    student_id: UUID,
    committee: Committee,
    title: str,
    exclude_member_id: UUID | None = None,
) -> None:
    """409 when the student already holds this title in an
    overlapping-term committee (another committee only)."""
    query = (
        db.query(CommitteeMember)
        .join(
            CommitteePosition,
            CommitteePosition.id == CommitteeMember.position_id,
        )
        .join(Committee, Committee.id == CommitteeMember.committee_id)
        .filter(
            CommitteeMember.student_id == student_id,
            CommitteeMember.committee_id != committee.id,
            func.lower(CommitteePosition.title) == title.lower(),
            Committee.term_start <= committee.term_end,
            Committee.term_end >= committee.term_start,
        )
    )
    if exclude_member_id is not None:
        query = query.filter(CommitteeMember.id != exclude_member_id)
    if query.first() is not None:
        raise HTTPException(
            status_code=409,
            detail=(
                "This student already holds the same position in "
                "another committee whose term overlaps this one."
            ),
        )


def _check_capacity(db: Session, position: CommitteePosition) -> None:
    """409 when the position's max_members is already reached."""
    if position.max_members is not None and (
        len(position.members) >= position.max_members
    ):
        raise HTTPException(
            status_code=409,
            detail=f"The position '{position.title}' is already full.",
        )


@router.post("/{committee_id}/members", status_code=201)
def assign_member(
    request: Request,
    committee_id: UUID,
    payload: MemberAssignRequest,
    current_user: User = Depends(require_permission("committees.manage")),
    db: Session = Depends(get_db),
):
    """Assign a student to a position in this committee."""
    committee = _get_committee_or_404(db, committee_id)
    position = _get_position_or_404(db, committee, payload.position_id)
    student = db.get(Student, payload.student_id)
    if student is None:
        raise HTTPException(status_code=404, detail="Student not found.")
    if not student.is_active:
        raise HTTPException(
            status_code=409,
            detail="An inactive student cannot be assigned to a position.",
        )
    existing = (
        db.query(CommitteeMember)
        .filter_by(committee_id=committee.id, student_id=student.id)
        .first()
    )
    if existing is not None:
        raise HTTPException(
            status_code=409,
            detail="This student already holds a position in this committee.",
        )
    _check_capacity(db, position)
    _check_term_overlap(db, student.id, committee, position.title)
    member = CommitteeMember(
        committee_id=committee.id,
        position_id=position.id,
        student_id=student.id,
    )
    db.add(member)
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=409,
            detail="This student already holds a position in this committee.",
        )
    record_audit(
        db,
        "committee_members.assigned",
        user_id=current_user.id,
        resource_type="committee_member",
        resource_id=member.id,
        details={
            "committee_id": str(committee.id),
            "committee_name": committee.name,
            "university_student_id": student.university_student_id,
            "position": position.title,
        },
        ip_address=request.client.host if request.client else None,
    )
    db.commit()
    db.refresh(member)
    privileged = can_view_student_sensitive(current_user, db)
    return _member_out(member, privileged)


@router.patch("/{committee_id}/members/{member_id}")
def change_member_position(
    request: Request,
    committee_id: UUID,
    member_id: UUID,
    payload: MemberChangeRequest,
    current_user: User = Depends(require_permission("committees.manage")),
    db: Session = Depends(get_db),
):
    """Move a member to another position in the same committee."""
    committee = _get_committee_or_404(db, committee_id)
    member = (
        db.query(CommitteeMember)
        .filter_by(id=member_id, committee_id=committee.id)
        .first()
    )
    if member is None:
        raise HTTPException(status_code=404, detail="Committee member not found.")
    new_position = _get_position_or_404(db, committee, payload.position_id)
    if new_position.id == member.position_id:
        raise HTTPException(
            status_code=400,
            detail="The member already holds this position.",
        )
    _check_capacity(db, new_position)
    _check_term_overlap(
        db,
        member.student_id,
        committee,
        new_position.title,
        exclude_member_id=member.id,
    )
    old_title = member.position.title
    member.position_id = new_position.id
    record_audit(
        db,
        "committee_members.position_changed",
        user_id=current_user.id,
        resource_type="committee_member",
        resource_id=member.id,
        details={
            "committee_id": str(committee.id),
            "university_student_id": member.student.university_student_id,
            "changed": [
                {
                    "field": "position",
                    "old_value": old_title,
                    "new_value": new_position.title,
                }
            ],
        },
        ip_address=request.client.host if request.client else None,
    )
    db.commit()
    db.refresh(member)
    privileged = can_view_student_sensitive(current_user, db)
    return _member_out(member, privileged)


@router.delete("/{committee_id}/members/{member_id}")
def remove_member(
    request: Request,
    committee_id: UUID,
    member_id: UUID,
    current_user: User = Depends(require_permission("committees.manage")),
    db: Session = Depends(get_db),
):
    """Remove a member from the committee (obyaahoti)."""
    committee = _get_committee_or_404(db, committee_id)
    member = (
        db.query(CommitteeMember)
        .filter_by(id=member_id, committee_id=committee.id)
        .first()
    )
    if member is None:
        raise HTTPException(status_code=404, detail="Committee member not found.")
    record_audit(
        db,
        "committee_members.removed",
        user_id=current_user.id,
        resource_type="committee_member",
        resource_id=member.id,
        details={
            "committee_id": str(committee.id),
            "committee_name": committee.name,
            "university_student_id": member.student.university_student_id,
            "position": member.position.title,
        },
        ip_address=request.client.host if request.client else None,
    )
    db.delete(member)
    db.commit()
    return {"deleted": True, "id": str(member.id)}

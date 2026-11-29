"""Student management API (Phase 10 Step 1).

Full CRUD for student records, replacing the Phase 6 placeholder:

- ``POST /students`` — create (``students.create``).
- ``GET /students`` — list with pagination, search and filters
  (``students.view``).
- ``GET /students/{id}`` — detail (``students.view``).
- ``PATCH /students/{id}`` — edit, including status change and
  reactivation (``students.edit``).
- ``DELETE /students/{id}`` — soft-delete: sets ``is_active`` false,
  never hard-deletes (``students.edit``).

Privacy (Founder decision, Phase 10 Step 1): ``students.view`` is
held by Member too, so sensitive fields — phone, email, university
student ID, district, upazila, addresses — are returned ONLY to
executive/admin roles (Super Admin, President, General Secretary,
Student/Data Manager; see ``can_view_student_sensitive`` in deps).
Any other viewer (Member) gets the basic shape only. Inactive
students are hidden from non-privileged viewers entirely.

Duplicate protection: ``university_student_id`` and ``email`` are
unique in the database; the API pre-checks both and answers 409
(``conflict``) instead of letting the insert fail. Step 2 hardens
this: IDs are trimmed and compared case-insensitively, emails are
trimmed and lowercased on write, functional unique indexes enforce
it at the database level, and a caught ``IntegrityError`` answers
409 for races. Every edit records a field-level audit trail
(``old_value`` -> ``new_value`` per changed field).
"""

from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import func, or_
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.deps import can_view_student_sensitive, require_permission
from app.core.audit import record_audit
from app.db.models.committee import Committee, CommitteeMember, CommitteePosition
from app.db.models.identity import Student, StudentStatus, User
from app.db.models.reference import Department, District
from app.db.session import get_db

router = APIRouter(prefix="/students", tags=["students"])

MAX_PAGE_SIZE = 50

EMAIL_PATTERN = r"^[^@\s]+@[^@\s]+\.[^@\s]+$"


def _clamp_limit(limit: int) -> int:
    """Cap the page size at 50 instead of rejecting the request."""
    return max(1, min(limit, MAX_PAGE_SIZE))


def _current_position_titles(db: Session) -> dict[UUID, str]:
    """Student id -> current committee position title (admin view).

    Unlike the public API, this does NOT filter by directory
    consent — admins see the real committee assignment.
    """
    rows = (
        db.query(CommitteeMember.student_id, CommitteePosition.title)
        .join(
            CommitteePosition,
            CommitteePosition.id == CommitteeMember.position_id,
        )
        .join(Committee, Committee.id == CommitteeMember.committee_id)
        .filter(Committee.is_current.is_(True))
        .all()
    )
    return {student_id: title for student_id, title in rows}


def _basic_out(student: Student, position_title: str | None) -> dict:
    """Basic student shape — safe for any ``students.view`` holder."""
    return {
        "id": student.id,
        "full_name": student.full_name,
        "full_name_bn": student.full_name_bn,
        "department": {
            "code": student.department.code,
            "name": student.department.name,
        },
        "session": student.session,
        "status": student.status.value,
        "committee_position": position_title,
        "photo_url": (
            student.profile_photo_url if student.profile_photo_consent else None
        ),
        "is_active": student.is_active,
    }


def _full_out(student: Student, position_title: str | None) -> dict:
    """Full student shape — executive/admin roles only."""
    body = _basic_out(student, position_title)
    body.update(
        {
            "university_student_id": student.university_student_id,
            "phone": student.phone,
            "email": student.email,
            "district": {"name": student.district.name},
            "upazila": student.upazila,
            "current_address": student.current_address,
            "permanent_address": student.permanent_address,
            "public_directory_consent": student.public_directory_consent,
            "profile_photo_consent": student.profile_photo_consent,
        }
    )
    return body


def _shape_out(student: Student, position_title: str | None, privileged: bool) -> dict:
    return (
        _full_out(student, position_title)
        if privileged
        else _basic_out(student, position_title)
    )


class StudentCreate(BaseModel):
    """Fields for creating a student record."""

    full_name: str = Field(min_length=1, max_length=150)
    full_name_bn: str | None = Field(default=None, max_length=150)
    department_id: UUID
    session: str = Field(min_length=1, max_length=20)
    district_id: UUID
    upazila: str | None = Field(default=None, max_length=100)
    university_student_id: str = Field(min_length=1, max_length=50)
    phone: str | None = Field(default=None, max_length=20)
    email: str | None = Field(default=None, max_length=255, pattern=EMAIL_PATTERN)
    current_address: str | None = None
    permanent_address: str | None = None
    status: StudentStatus = StudentStatus.CURRENT
    profile_photo_url: str | None = Field(default=None, max_length=500)
    public_directory_consent: bool = False
    profile_photo_consent: bool = False

    @field_validator("university_student_id", mode="before")
    @classmethod
    def _trim_student_id(cls, value):
        """Student IDs are stored trimmed (Step 2)."""
        return value.strip() if isinstance(value, str) else value

    @field_validator("email", mode="before")
    @classmethod
    def _normalize_email(cls, value):
        """Emails are stored trimmed and lowercased (Step 2)."""
        return value.strip().lower() if isinstance(value, str) else value


class StudentUpdate(BaseModel):
    """Partial update — every field is optional."""

    full_name: str | None = Field(default=None, min_length=1, max_length=150)
    full_name_bn: str | None = Field(default=None, max_length=150)
    department_id: UUID | None = None
    session: str | None = Field(default=None, min_length=1, max_length=20)
    district_id: UUID | None = None
    upazila: str | None = Field(default=None, max_length=100)
    university_student_id: str | None = Field(default=None, min_length=1, max_length=50)
    phone: str | None = Field(default=None, max_length=20)
    email: str | None = Field(default=None, max_length=255, pattern=EMAIL_PATTERN)
    current_address: str | None = None
    permanent_address: str | None = None
    status: StudentStatus | None = None
    profile_photo_url: str | None = Field(default=None, max_length=500)
    public_directory_consent: bool | None = None
    profile_photo_consent: bool | None = None
    is_active: bool | None = None

    @field_validator("university_student_id", mode="before")
    @classmethod
    def _trim_student_id(cls, value):
        """Student IDs are stored trimmed (Step 2)."""
        return value.strip() if isinstance(value, str) else value

    @field_validator("email", mode="before")
    @classmethod
    def _normalize_email(cls, value):
        """Emails are stored trimmed and lowercased (Step 2)."""
        return value.strip().lower() if isinstance(value, str) else value


def _get_department_or_400(db: Session, department_id: UUID) -> Department:
    department = db.get(Department, department_id)
    if department is None:
        raise HTTPException(status_code=400, detail="Unknown department.")
    return department


def _get_district_or_400(db: Session, district_id: UUID) -> District:
    district = db.get(District, district_id)
    if district is None:
        raise HTTPException(status_code=400, detail="Unknown district.")
    return district


def _audit_value(value):
    """Make a field value JSON-safe for the audit trail."""
    if value is None or isinstance(value, (str, bool, int, float)):
        return value
    if isinstance(value, StudentStatus):
        return value.value
    return str(value)


def _check_duplicates(
    db: Session,
    university_student_id: str | None,
    email: str | None,
    exclude_id: UUID | None = None,
) -> None:
    """Raise 409 when the student ID or email is already taken.

    Comparison is case-insensitive and whitespace-insensitive
    (Step 2): "MOCK-2020-001", "mock-2020-001" and "  MOCK-2020-001 "
    are the same ID; emails compare lowercased and trimmed.
    """
    if university_student_id is not None:
        wanted = university_student_id.strip().upper()
        query = db.query(Student).filter(
            func.upper(func.btrim(Student.university_student_id)) == wanted
        )
        if exclude_id is not None:
            query = query.filter(Student.id != exclude_id)
        if query.first() is not None:
            raise HTTPException(
                status_code=409,
                detail="A student with this student ID already exists.",
            )
    if email is not None:
        wanted = email.strip().lower()
        query = db.query(Student).filter(
            func.lower(func.btrim(Student.email)) == wanted
        )
        if exclude_id is not None:
            query = query.filter(Student.id != exclude_id)
        if query.first() is not None:
            raise HTTPException(
                status_code=409,
                detail="A student with this email already exists.",
            )


@router.post("", status_code=201)
def create_student(
    payload: StudentCreate,
    request: Request,
    current_user: User = Depends(require_permission("students.create")),
    db: Session = Depends(get_db),
):
    """Create a student record (Super Admin, Student/Data Manager)."""
    _get_department_or_400(db, payload.department_id)
    _get_district_or_400(db, payload.district_id)
    _check_duplicates(db, payload.university_student_id, payload.email)
    student = Student(**payload.model_dump())
    db.add(student)
    try:
        db.flush()
    except IntegrityError:
        # Race with another request between the pre-check and the
        # insert — the functional unique index caught it. Answer
        # 409 instead of 500.
        db.rollback()
        raise HTTPException(
            status_code=409,
            detail="A student with this student ID or email already exists.",
        )
    record_audit(
        db,
        "students.created",
        user_id=current_user.id,
        resource_type="student",
        resource_id=student.id,
        details={"university_student_id": student.university_student_id},
        ip_address=request.client.host if request.client else None,
    )
    db.commit()
    db.refresh(student)
    positions = _current_position_titles(db)
    return _full_out(student, positions.get(student.id))


def _student_list_query(
    db: Session,
    privileged: bool,
    q: str | None = None,
    department: str | None = None,
    session: str | None = None,
    district: str | None = None,
    status: StudentStatus | None = None,
    include_inactive: bool = False,
):
    """Shared filtered student query (list endpoint + CSV export).

    The ``privileged`` flag drives the privacy rules: only
    executive/admin roles see inactive students (and only when they
    ask for them) and may search by student ID or email.
    """
    query = db.query(Student).join(Department, Department.id == Student.department_id)
    if not (privileged and include_inactive):
        query = query.filter(Student.is_active.is_(True))
    if q:
        # Members may only search by name — searching by student ID
        # or email would reveal whether a restricted value exists.
        terms = [
            Student.full_name.ilike(f"%{q}%"),
            Student.full_name_bn.ilike(f"%{q}%"),
        ]
        if privileged:
            terms += [
                Student.university_student_id.ilike(f"%{q}%"),
                Student.email.ilike(f"%{q}%"),
            ]
        query = query.filter(or_(*terms))
    if department:
        query = query.filter(func.upper(Department.code) == department.upper())
    if session:
        query = query.filter(Student.session == session)
    if district:
        query = query.join(District, District.id == Student.district_id).filter(
            func.lower(District.name) == district.lower()
        )
    if status is not None:
        query = query.filter(Student.status == status)
    return query


@router.get("")
def list_students(
    q: str | None = Query(default=None, description="Search by name"),
    department: str | None = Query(
        default=None, description="Department code, e.g. STAT"
    ),
    session: str | None = Query(default=None, description="Academic session"),
    district: str | None = Query(
        default=None, description="District name, e.g. Sylhet"
    ),
    status: StudentStatus | None = Query(default=None),
    include_inactive: bool = Query(
        default=False,
        description="Privileged roles only; ignored for other viewers.",
    ),
    limit: int = Query(default=20, ge=1),
    offset: int = Query(default=0, ge=0),
    current_user: User = Depends(require_permission("students.view")),
    db: Session = Depends(get_db),
):
    """List students, paginated, with search and filters."""
    privileged = can_view_student_sensitive(current_user, db)
    query = _student_list_query(
        db,
        privileged=privileged,
        q=q,
        department=department,
        session=session,
        district=district,
        status=status,
        include_inactive=include_inactive,
    )
    total = query.count()
    limit = _clamp_limit(limit)
    rows = query.order_by(Student.full_name).offset(offset).limit(limit).all()
    positions = _current_position_titles(db)
    return {
        "total": total,
        "limit": limit,
        "offset": offset,
        "items": [_shape_out(row, positions.get(row.id), privileged) for row in rows],
    }


@router.get("/{student_id}")
def get_student(
    student_id: UUID,
    current_user: User = Depends(require_permission("students.view")),
    db: Session = Depends(get_db),
):
    """Student detail — shape depends on the viewer's role."""
    privileged = can_view_student_sensitive(current_user, db)
    student = db.get(Student, student_id)
    if student is None or (not student.is_active and not privileged):
        raise HTTPException(status_code=404, detail="Student not found.")
    positions = _current_position_titles(db)
    return _shape_out(student, positions.get(student.id), privileged)


@router.patch("/{student_id}")
def update_student(
    student_id: UUID,
    payload: StudentUpdate,
    request: Request,
    current_user: User = Depends(require_permission("students.edit")),
    db: Session = Depends(get_db),
):
    """Edit a student record (Super Admin, Student/Data Manager)."""
    student = db.get(Student, student_id)
    if student is None:
        raise HTTPException(status_code=404, detail="Student not found.")
    changes = payload.model_dump(exclude_unset=True)
    if "department_id" in changes:
        _get_department_or_400(db, changes["department_id"])
    if "district_id" in changes:
        _get_district_or_400(db, changes["district_id"])
    _check_duplicates(
        db,
        changes.get("university_student_id"),
        changes.get("email"),
        exclude_id=student.id,
    )
    changed_fields = sorted(changes.keys())
    old_values = {field: getattr(student, field) for field in changed_fields}
    for field, value in changes.items():
        setattr(student, field, value)
    try:
        db.flush()
    except IntegrityError:
        # Race with another request between the pre-check and the
        # update — the functional unique index caught it.
        db.rollback()
        raise HTTPException(
            status_code=409,
            detail="A student with this student ID or email already exists.",
        )
    record_audit(
        db,
        "students.updated",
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


@router.delete("/{student_id}")
def deactivate_student(
    student_id: UUID,
    request: Request,
    current_user: User = Depends(require_permission("students.edit")),
    db: Session = Depends(get_db),
):
    """Soft-delete: deactivate the student (idempotent)."""
    student = db.get(Student, student_id)
    if student is None:
        raise HTTPException(status_code=404, detail="Student not found.")
    if student.is_active:
        student.is_active = False
        record_audit(
            db,
            "students.deactivated",
            user_id=current_user.id,
            resource_type="student",
            resource_id=student.id,
            details={
                "university_student_id": student.university_student_id,
                "changed": [
                    {
                        "field": "is_active",
                        "old_value": True,
                        "new_value": False,
                    }
                ],
            },
            ip_address=request.client.host if request.client else None,
        )
        db.commit()
        db.refresh(student)
    positions = _current_position_titles(db)
    return _full_out(student, positions.get(student.id))


class LinkUserRequest(BaseModel):
    """Link an existing login account to a student record."""

    user_id: UUID


@router.post("/{student_id}/link-user")
def link_user_to_student(
    request: Request,
    student_id: UUID,
    payload: LinkUserRequest,
    current_user: User = Depends(require_permission("students.edit")),
    db: Session = Depends(get_db),
):
    """Link a login account to a student (Phase 11 Step 1).

    One account belongs to at most one student and one student has
    at most one account — both directions are checked here and
    enforced by the unique constraint on ``users.student_id``.
    """
    student = db.get(Student, student_id)
    if student is None:
        raise HTTPException(status_code=404, detail="Student not found.")
    user = db.get(User, payload.user_id)
    if user is None:
        raise HTTPException(status_code=404, detail="User not found.")
    if user.student_id is not None and user.student_id != student.id:
        raise HTTPException(
            status_code=409,
            detail="This user account is already linked to another student.",
        )
    if student.user_account is not None and student.user_account.id != user.id:
        raise HTTPException(
            status_code=409,
            detail="This student is already linked to another user account.",
        )
    user.student_id = student.id
    record_audit(
        db,
        "students.user_linked",
        user_id=current_user.id,
        resource_type="student",
        resource_id=student.id,
        details={
            "university_student_id": student.university_student_id,
            "linked_user_id": str(user.id),
            "linked_user_email": user.email,
        },
        ip_address=request.client.host if request.client else None,
    )
    db.commit()
    db.refresh(student)
    positions = _current_position_titles(db)
    return _full_out(student, positions.get(student.id))

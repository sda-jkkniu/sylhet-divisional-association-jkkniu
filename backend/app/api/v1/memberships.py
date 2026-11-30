"""Membership application & approval (Phase 11 Step 2).

Endpoints (all under ``/api/v1/memberships``):

- ``POST /apply`` — public, no login (FR-MEM-02). Creates the
  student record when new, a pending membership and the two
  mandatory documents (Student ID + address proof, <=5 MB each,
  PDF/JPG/PNG/WebP). Files live in a private ``uploads/`` folder
  that is never served publicly; only reviewers download them.
  Rate-limited to 5 applications per hour per IP. A student can
  have at most one live (pending / under review / active)
  application at a time (Partial Unique Index).
- ``GET ""`` / ``GET /{id}`` — reviewer list and detail
  (``memberships.view``).
- ``POST /{id}/under-review`` — pending -> under review
  (``memberships.review``).
- ``POST /{id}/approve`` — pending/under review -> active
  (``memberships.review``). Assigns the Membership ID
  (``SDA-M-YYYY-NNNN``), a 1-year term, creates or links the
  student's User account, grants the ``Member`` role and returns a
  one-time temporary password exactly once. The password is never
  stored in plain text, never logged and never written to any
  audit row.
- ``POST /{id}/reject`` — pending/under review -> rejected
  (``memberships.review``); a reason is mandatory. A rejected
  student may apply again.
- ``GET /{id}/documents/{document_id}`` — private document
  download (``memberships.review`` only).
- ``POST /{id}/renew`` — active or expired -> active for one
  more year (``memberships.review``; Step 3).
- ``POST /{id}/suspend`` / ``POST /{id}/reactivate`` — active
  <-> suspended, both with a mandatory reason
  (``memberships.review``; Step 3).
- ``POST /expire-overdue`` — flip every active membership past
  its ``valid_until`` to expired (``memberships.review``; Step 3).
- ``GET /{id}/history`` — full status timeline
  (``MembershipHistory``) plus the membership's audit rows
  (``memberships.view``; Step 3).

Every status change writes a ``MembershipHistory`` row and an
audit row (``memberships.applied`` / ``.under_review`` /
``.approved`` / ``.rejected`` / ``.renewed`` / ``.suspended`` /
``.reactivated`` / ``.expired``), with the ``old_value`` ->
``new_value`` field pattern for the changed fields.
"""

import re
import secrets
import string
from datetime import datetime, timedelta, timezone
from pathlib import Path
from uuid import UUID

from fastapi import (
    APIRouter,
    Depends,
    File,
    Form,
    HTTPException,
    Query,
    Request,
    UploadFile,
)
from fastapi.responses import FileResponse, RedirectResponse
from pydantic import BaseModel, Field
from sqlalchemy import func, or_
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.deps import require_permission
from app.api.v1.students import (
    EMAIL_PATTERN,
    _current_position_titles,
    _full_out,
)
from app.core.audit import record_audit
from app.core.config import get_settings
from app.core.email import approval_email, approval_email_existing_account, send_email
from app.core.rate_limit import check_rate_limit
from app.core.security import hash_password
from app.core.uploads import save_upload, signed_private_url
from app.db.models.access import Role, UserRole
from app.db.models.audit import AuditLog
from app.db.models.identity import Student, StudentStatus, User
from app.db.models.membership import (
    Membership,
    MembershipDocument,
    MembershipDocumentType,
    MembershipHistory,
    MembershipStatus,
)
from app.db.models.reference import Department, District
from app.db.session import get_db

router = APIRouter(prefix="/memberships", tags=["memberships"])

settings = get_settings()

# Private storage for application documents. Never served as
# static files; only the authenticated download endpoint below
# reads from here. Tests point this at a tmp dir.
UPLOADS_ROOT = Path(__file__).resolve().parents[3] / "uploads" / "memberships"

MAX_DOCUMENT_BYTES = 5 * 1024 * 1024
ALLOWED_EXTENSIONS = {".pdf", ".jpg", ".jpeg", ".png", ".webp"}
APPLY_RATE_LIMIT = 5
APPLY_RATE_WINDOW_SECONDS = 3600
STATUS_RATE_LIMIT = 10
STATUS_RATE_WINDOW_SECONDS = 3600
MEMBERSHIP_TERM_DAYS = 365
LIVE_STATUSES = (
    MembershipStatus.PENDING,
    MembershipStatus.UNDER_REVIEW,
    MembershipStatus.ACTIVE,
)
_TEMP_ALPHABET = string.ascii_letters + string.digits + "!@#$%^&*"


def _generate_temp_password(length: int = 16) -> str:
    """One-time strong temporary password (never stored plain)."""
    return "".join(secrets.choice(_TEMP_ALPHABET) for _ in range(length))


def _next_sequence(db: Session, prefix: str, column) -> int:
    """Next running number for IDs starting with ``prefix``.

    ``no_autoflush`` matters: a pending membership with an ID
    already assigned must not be flushed into the count (it would
    count itself and skip a number).
    """
    with db.no_autoflush:
        values = [
            row[0] for row in db.query(column).filter(column.like(f"{prefix}%")).all()
        ]
    numbers = [
        int(value[len(prefix) :]) for value in values if value[len(prefix) :].isdigit()
    ]
    return (max(numbers) if numbers else 0) + 1


def _new_application_id(db: Session, offset: int = 0) -> str:
    year = datetime.now(timezone.utc).year
    prefix = f"SDA-{year}-"
    return (
        f"{prefix}"
        f"{_next_sequence(db, prefix, Membership.application_id) + offset:04d}"
    )


def _new_membership_number(db: Session) -> str:
    year = datetime.now(timezone.utc).year
    prefix = f"SDA-M-{year}-"
    return f"{prefix}{_next_sequence(db, prefix, Membership.membership_number):04d}"


def _safe_filename(name: str) -> str:
    """Strip directories and unsafe characters from an upload name."""
    base = Path(name or "document").name
    cleaned = re.sub(r"[^A-Za-z0-9._-]", "_", base)
    return cleaned[:100] or "document"


async def _validate_document(file: UploadFile, field: str) -> bytes:
    """Read and validate one uploaded document (<=5 MB, known type)."""
    extension = Path(file.filename or "").suffix.lower()
    if extension not in ALLOWED_EXTENSIONS:
        raise HTTPException(
            status_code=400,
            detail=(
                f"{field} must be a PDF, JPG or PNG file " f"(got '{file.filename}')."
            ),
        )
    content = await file.read()
    if len(content) > MAX_DOCUMENT_BYTES:
        raise HTTPException(
            status_code=413,
            detail=f"{field} is larger than the 5 MB limit.",
        )
    if not content:
        raise HTTPException(
            status_code=400,
            detail=f"{field} is empty.",
        )
    return content


def _store_document(
    db: Session,
    membership: Membership,
    doc_type: MembershipDocumentType,
    filename: str,
    content: bytes,
) -> MembershipDocument:
    """Store one document (local disk or Cloudinary private asset).

    Local mode keeps the old layout exactly (tests patch this
    module's UPLOADS_ROOT at a tmp dir): ``uploads/memberships/<id>/``
    with a random prefix, and ``file_url`` is that relative path.
    Cloudinary mode stores the delivery reference instead; the
    download endpoint turns it into a signed, expiring URL.
    """
    suffix = Path(filename).suffix.lower()
    if settings.cloudinary_configured:
        file_url = save_upload(
            "memberships", membership.id, content, suffix, private=True
        )
    else:
        folder = UPLOADS_ROOT / str(membership.id)
        folder.mkdir(parents=True, exist_ok=True)
        stored_name = f"{secrets.token_hex(6)}_{_safe_filename(filename)}"
        (folder / stored_name).write_bytes(content)
        file_url = f"uploads/memberships/{membership.id}/{stored_name}"
    document = MembershipDocument(
        membership_id=membership.id,
        document_type=doc_type,
        file_url=file_url,
        file_name=_safe_filename(filename),
        file_size=len(content),
    )
    db.add(document)
    return document


def _status_change_details(
    membership: Membership,
    old_status: MembershipStatus | None,
    new_status: MembershipStatus,
    **extra,
):
    """Audit details with the old -> new field pattern (Phase 10 Step 2)."""
    details = {
        "application_id": membership.application_id,
        "changed": [
            {
                "field": "status",
                "old_value": old_status.value if old_status else None,
                "new_value": new_status.value,
            }
        ],
    }
    details.update(extra)
    return details


def _add_history(
    db: Session,
    membership: Membership,
    old_status: MembershipStatus | None,
    new_status: MembershipStatus,
    changed_by_id: UUID | None,
    note: str | None = None,
) -> None:
    db.add(
        MembershipHistory(
            membership_id=membership.id,
            old_status=old_status,
            new_status=new_status,
            changed_by_id=changed_by_id,
            note=note,
        )
    )


def _membership_out(membership: Membership, db: Session, detail: bool = False):
    positions = _current_position_titles(db)
    data = {
        "id": str(membership.id),
        "application_id": membership.application_id,
        "membership_number": membership.membership_number,
        "status": membership.status.value,
        "applied_at": membership.applied_at.isoformat(),
        "reviewed_at": (
            membership.reviewed_at.isoformat() if membership.reviewed_at else None
        ),
        "rejection_reason": membership.rejection_reason,
        "valid_from": (
            membership.valid_from.isoformat() if membership.valid_from else None
        ),
        "valid_until": (
            membership.valid_until.isoformat() if membership.valid_until else None
        ),
        "student": _full_out(membership.student, positions.get(membership.student_id)),
    }
    if detail:
        data["documents"] = [
            {
                "id": str(doc.id),
                "document_type": doc.document_type.value,
                "file_name": doc.file_name,
                "file_size": doc.file_size,
            }
            for doc in membership.documents
        ]
        data["history"] = [
            {
                "old_status": h.old_status.value if h.old_status else None,
                "new_status": h.new_status.value,
                "note": h.note,
                "created_at": h.created_at.isoformat(),
            }
            for h in sorted(membership.history, key=lambda h: h.created_at)
        ]
    return data


def _get_membership_or_404(db: Session, membership_id: UUID) -> Membership:
    membership = db.get(Membership, membership_id)
    if membership is None:
        raise HTTPException(status_code=404, detail="Membership not found.")
    return membership


@router.post("/apply", status_code=201)
async def apply_for_membership(
    request: Request,
    full_name: str = Form(min_length=1, max_length=150),
    full_name_bn: str | None = Form(default=None, max_length=150),
    department_code: str = Form(min_length=1, max_length=20),
    session: str = Form(min_length=1, max_length=20),
    district_name: str = Form(min_length=1, max_length=100),
    upazila: str | None = Form(default=None, max_length=100),
    university_student_id: str = Form(min_length=1, max_length=50),
    phone: str | None = Form(default=None, max_length=20),
    email: str | None = Form(default=None, max_length=255),
    current_address: str | None = Form(default=None),
    permanent_address: str | None = Form(default=None),
    status: StudentStatus = Form(default=StudentStatus.CURRENT),
    public_directory_consent: bool = Form(default=False),
    profile_photo_consent: bool = Form(default=False),
    student_id_document: UploadFile = File(...),
    address_proof_document: UploadFile = File(...),
    db: Session = Depends(get_db),
):
    """Submit a membership application (public, no login)."""
    client_ip = request.client.host if request.client else "unknown"
    check_rate_limit(
        f"membership-apply:{client_ip}",
        APPLY_RATE_LIMIT,
        APPLY_RATE_WINDOW_SECONDS,
    )
    # Validate both documents BEFORE writing anything.
    student_id_bytes = await _validate_document(
        student_id_document, "student_id_document"
    )
    address_bytes = await _validate_document(
        address_proof_document, "address_proof_document"
    )
    department = (
        db.query(Department)
        .filter(func.upper(Department.code) == department_code.strip().upper())
        .first()
    )
    if department is None:
        raise HTTPException(
            status_code=400,
            detail=f"Unknown department code '{department_code}'.",
        )
    district = (
        db.query(District)
        .filter(func.lower(District.name) == district_name.strip().lower())
        .first()
    )
    if district is None:
        raise HTTPException(
            status_code=400, detail=f"Unknown district '{district_name}'."
        )
    clean_email = (email or "").strip().lower() or None
    if clean_email is not None and not re.match(EMAIL_PATTERN, clean_email):
        raise HTTPException(
            status_code=400, detail="email is not a valid email address."
        )
    clean_id = university_student_id.strip()
    student = (
        db.query(Student)
        .filter(
            func.upper(func.btrim(Student.university_student_id)) == clean_id.upper()
        )
        .first()
    )
    if student is None:
        if clean_email is not None:
            clash = (
                db.query(Student)
                .filter(func.lower(func.btrim(Student.email)) == clean_email)
                .first()
            )
            if clash is not None:
                raise HTTPException(
                    status_code=409,
                    detail="A student with this email already exists.",
                )
        student = Student(
            full_name=full_name.strip(),
            full_name_bn=(full_name_bn or "").strip() or None,
            department_id=department.id,
            session=session.strip(),
            district_id=district.id,
            upazila=(upazila or "").strip() or None,
            university_student_id=clean_id,
            phone=(phone or "").strip() or None,
            email=clean_email,
            current_address=(current_address or "").strip() or None,
            permanent_address=(permanent_address or "").strip() or None,
            status=status,
            public_directory_consent=public_directory_consent,
            profile_photo_consent=profile_photo_consent,
        )
        db.add(student)
        db.flush()
    else:
        # A returning applicant restates their OD-08 choices.
        student.public_directory_consent = public_directory_consent
        student.profile_photo_consent = profile_photo_consent
    live = (
        db.query(Membership)
        .filter(
            Membership.student_id == student.id,
            Membership.status.in_(LIVE_STATUSES),
        )
        .first()
    )
    if live is not None:
        raise HTTPException(
            status_code=409,
            detail="This student already has a pending or active membership.",
        )
    membership = Membership(
        student_id=student.id,
        status=MembershipStatus.PENDING,
        application_id=_new_application_id(db),
        applied_at=datetime.now(timezone.utc),
    )
    db.add(membership)
    # Application ID, with a retry loop for the rare race.
    for attempt in range(3):
        membership.application_id = _new_application_id(db, offset=attempt)
        try:
            with db.begin_nested():
                db.flush()
            break
        except IntegrityError:
            continue
    else:
        raise HTTPException(
            status_code=500,
            detail="Could not generate an application ID.",
        )
    _store_document(
        db,
        membership,
        MembershipDocumentType.STUDENT_ID,
        student_id_document.filename or "student-id",
        student_id_bytes,
    )
    _store_document(
        db,
        membership,
        MembershipDocumentType.ADDRESS_PROOF,
        address_proof_document.filename or "address-proof",
        address_bytes,
    )
    _add_history(
        db,
        membership,
        None,
        MembershipStatus.PENDING,
        None,
        note="Application submitted.",
    )
    record_audit(
        db,
        "memberships.applied",
        user_id=None,
        resource_type="membership",
        resource_id=membership.id,
        details={
            "application_id": membership.application_id,
            "university_student_id": student.university_student_id,
        },
        ip_address=client_ip,
    )
    db.commit()
    db.refresh(membership)
    return _membership_out(membership, db, detail=False)


@router.get("")
def list_memberships(
    q: str | None = Query(default=None, max_length=100),
    status: MembershipStatus | None = Query(default=None),
    limit: int = Query(default=20, ge=1),
    offset: int = Query(default=0, ge=0),
    current_user: User = Depends(require_permission("memberships.view")),
    db: Session = Depends(get_db),
):
    """List memberships (reviewers), with status filter and search."""
    query = db.query(Membership).join(Student, Student.id == Membership.student_id)
    if status is not None:
        query = query.filter(Membership.status == status)
    if q:
        term = f"%{q}%"
        query = query.filter(
            or_(
                Membership.application_id.ilike(term),
                Membership.membership_number.ilike(term),
                Student.full_name.ilike(term),
                Student.university_student_id.ilike(term),
            )
        )
    total = query.count()
    limit = min(max(limit, 1), 50)
    rows = (
        query.order_by(Membership.applied_at.desc()).offset(offset).limit(limit).all()
    )
    return {
        "total": total,
        "limit": limit,
        "offset": offset,
        "items": [_membership_out(row, db, detail=False) for row in rows],
    }


@router.get("/status")
def get_application_status(
    request: Request,
    application_id: str = Query(min_length=1, max_length=50),
    db: Session = Depends(get_db),
):
    """Public application-status lookup (Phase 16 Step 1).

    No login — anyone with the application number can check.
    Only the status and review outcome are returned; no
    student details (name, phone, email) ever leave here.
    """
    client_ip = request.client.host if request.client else "unknown"
    check_rate_limit(
        f"membership-status:{client_ip}",
        STATUS_RATE_LIMIT,
        STATUS_RATE_WINDOW_SECONDS,
    )
    membership = (
        db.query(Membership)
        .filter(
            func.upper(func.btrim(Membership.application_id))
            == application_id.strip().upper()
        )
        .first()
    )
    if membership is None:
        raise HTTPException(status_code=404, detail="No application with this number.")
    return {
        "application_id": membership.application_id,
        "membership_number": membership.membership_number,
        "status": membership.status.value,
        "applied_at": membership.applied_at.isoformat(),
        "reviewed_at": (
            membership.reviewed_at.isoformat() if membership.reviewed_at else None
        ),
        "rejection_reason": membership.rejection_reason,
        "valid_from": (
            membership.valid_from.isoformat() if membership.valid_from else None
        ),
        "valid_until": (
            membership.valid_until.isoformat() if membership.valid_until else None
        ),
    }


@router.get("/{membership_id}")
def get_membership(
    membership_id: UUID,
    current_user: User = Depends(require_permission("memberships.view")),
    db: Session = Depends(get_db),
):
    """Membership detail, with documents and status history."""
    membership = _get_membership_or_404(db, membership_id)
    return _membership_out(membership, db, detail=True)


class RejectRequest(BaseModel):
    """A rejection must carry a reason."""

    reason: str = Field(min_length=1, max_length=1000)


@router.post("/{membership_id}/under-review")
def mark_under_review(
    request: Request,
    membership_id: UUID,
    current_user: User = Depends(require_permission("memberships.review")),
    db: Session = Depends(get_db),
):
    """Move a pending application to under review."""
    membership = _get_membership_or_404(db, membership_id)
    if membership.status != MembershipStatus.PENDING:
        raise HTTPException(
            status_code=409,
            detail="Only a pending application can move to under review.",
        )
    _add_history(
        db,
        membership,
        membership.status,
        MembershipStatus.UNDER_REVIEW,
        current_user.id,
    )
    membership.status = MembershipStatus.UNDER_REVIEW
    record_audit(
        db,
        "memberships.under_review",
        user_id=current_user.id,
        resource_type="membership",
        resource_id=membership.id,
        details=_status_change_details(
            membership, MembershipStatus.PENDING, MembershipStatus.UNDER_REVIEW
        ),
        ip_address=request.client.host if request.client else None,
    )
    db.commit()
    db.refresh(membership)
    return _membership_out(membership, db, detail=True)


def _ensure_member_role(db: Session, user: User) -> None:
    """Grant the Member role when the user does not have it yet."""
    role = db.query(Role).filter_by(name="member").one()
    if db.query(UserRole).filter_by(user_id=user.id, role_id=role.id).first() is None:
        db.add(UserRole(user_id=user.id, role_id=role.id))


@router.post("/{membership_id}/approve")
def approve_membership(
    request: Request,
    membership_id: UUID,
    current_user: User = Depends(require_permission("memberships.review")),
    db: Session = Depends(get_db),
):
    """Approve: Membership ID + 1-year term + account + Member role.

    The temporary password is returned exactly once, in this
    response only. It is never stored in plain text, never logged
    and never written to any audit row.

    When the student already has a linked account (Batch 1), no
    new password is generated or sent: the existing password and
    ``must_change_password`` state are preserved, and the member
    gets a separate email telling them to log in with their
    existing password (or use Forgot password).
    """
    membership = _get_membership_or_404(db, membership_id)
    if membership.status not in (
        MembershipStatus.PENDING,
        MembershipStatus.UNDER_REVIEW,
    ):
        raise HTTPException(
            status_code=409,
            detail="Only a pending or under-review application can be approved.",
        )
    student = membership.student
    if not student.email:
        raise HTTPException(
            status_code=400,
            detail=("The student has no email address. " "Add one before approving."),
        )
    now = datetime.now(timezone.utc)
    old_status = membership.status
    membership.status = MembershipStatus.ACTIVE
    membership.reviewed_at = now
    membership.reviewed_by_id = current_user.id
    membership.valid_from = now
    membership.valid_until = now + timedelta(days=MEMBERSHIP_TERM_DAYS)
    # Membership number, with a retry loop for the rare race.
    number_prefix = f"SDA-M-{now.year}-"
    for attempt in range(3):
        sequence = (
            _next_sequence(db, number_prefix, Membership.membership_number) + attempt
        )
        membership.membership_number = f"{number_prefix}{sequence:04d}"
        try:
            with db.begin_nested():
                db.flush()
            break
        except IntegrityError:
            continue
    else:
        raise HTTPException(
            status_code=500,
            detail="Could not generate a membership number.",
        )
    temp_password = None
    user = student.user_account
    # A linked account keeps its password (Batch 1): the flag
    # decides which approval email is sent below.
    linked_account = user is not None
    if user is None:
        existing = (
            db.query(User)
            .filter(func.lower(User.email) == student.email.lower())
            .first()
        )
        if existing is not None:
            if existing.student_id is not None and existing.student_id != student.id:
                raise HTTPException(
                    status_code=409,
                    detail=(
                        "An account with this email is already linked "
                        "to another student."
                    ),
                )
            existing.student_id = student.id
            # A reused account gets a fresh one-time password too,
            # so the approve response always carries a working
            # temporary password (previously it returned None and
            # the member had no way in — Phase 15 Step 1 fix).
            temp_password = _generate_temp_password()
            existing.password_hash = hash_password(temp_password)
            existing.must_change_password = True
            user = existing
        else:
            temp_password = _generate_temp_password()
            user = User(
                email=student.email,
                password_hash=hash_password(temp_password),
                full_name=student.full_name,
                student_id=student.id,
                must_change_password=True,
            )
            db.add(user)
            db.flush()
    _ensure_member_role(db, user)
    _add_history(
        db,
        membership,
        old_status,
        MembershipStatus.ACTIVE,
        current_user.id,
        note=f"Approved by {current_user.email}.",
    )
    record_audit(
        db,
        "memberships.approved",
        user_id=current_user.id,
        resource_type="membership",
        resource_id=membership.id,
        details=_status_change_details(
            membership,
            old_status,
            MembershipStatus.ACTIVE,
            membership_number=membership.membership_number,
            user_id=str(user.id),
        ),
        ip_address=request.client.host if request.client else None,
    )
    db.commit()
    db.refresh(membership)
    # Best-effort approval email (never fails the approval).
    # Linked account: no new password exists, so the member gets a
    # separate email explaining to use their existing password (or
    # Forgot password). New / reused-unlinked account: the member
    # gets the one-time password + login link by email too.
    # Without a Resend key this logs a warning and sends nothing.
    if linked_account:
        send_email(
            user.email,
            *approval_email_existing_account(
                name=student.full_name,
                membership_number=membership.membership_number or "",
                login_url=f"{settings.frontend_url}/login",
                reset_url=f"{settings.frontend_url}/forgot-password",
            ),
        )
    else:
        send_email(
            user.email,
            *approval_email(
                name=student.full_name,
                membership_number=membership.membership_number or "",
                temp_password=temp_password,
                login_url=f"{settings.frontend_url}/login",
            ),
        )
    result = _membership_out(membership, db, detail=True)
    result["temporary_password"] = temp_password
    result["user_email"] = user.email
    return result


@router.post("/{membership_id}/reject")
def reject_membership(
    request: Request,
    membership_id: UUID,
    payload: RejectRequest,
    current_user: User = Depends(require_permission("memberships.review")),
    db: Session = Depends(get_db),
):
    """Reject an application (a reason is mandatory)."""
    membership = _get_membership_or_404(db, membership_id)
    if membership.status not in (
        MembershipStatus.PENDING,
        MembershipStatus.UNDER_REVIEW,
    ):
        raise HTTPException(
            status_code=409,
            detail="Only a pending or under-review application can be rejected.",
        )
    old_status = membership.status
    membership.status = MembershipStatus.REJECTED
    membership.reviewed_at = datetime.now(timezone.utc)
    membership.reviewed_by_id = current_user.id
    membership.rejection_reason = payload.reason.strip()
    _add_history(
        db,
        membership,
        old_status,
        MembershipStatus.REJECTED,
        current_user.id,
        note=payload.reason.strip(),
    )
    record_audit(
        db,
        "memberships.rejected",
        user_id=current_user.id,
        resource_type="membership",
        resource_id=membership.id,
        details=_status_change_details(
            membership,
            old_status,
            MembershipStatus.REJECTED,
            rejection_reason=payload.reason.strip(),
        ),
        ip_address=request.client.host if request.client else None,
    )
    db.commit()
    db.refresh(membership)
    return _membership_out(membership, db, detail=True)


class ReasonRequest(BaseModel):
    """A status change that must carry a reason."""

    reason: str = Field(min_length=1, max_length=1000)


class NoteRequest(BaseModel):
    """An optional note for a status change."""

    note: str | None = Field(default=None, max_length=1000)


@router.post("/{membership_id}/renew")
def renew_membership(
    request: Request,
    membership_id: UUID,
    payload: NoteRequest | None = None,
    current_user: User = Depends(require_permission("memberships.review")),
    db: Session = Depends(get_db),
):
    """Renew an active or expired membership for one more year.

    Active: the term extends from the current ``valid_until``.
    Expired: a fresh term starts now. Suspended, pending and
    rejected memberships cannot be renewed.
    """
    membership = _get_membership_or_404(db, membership_id)
    if membership.status not in (
        MembershipStatus.ACTIVE,
        MembershipStatus.EXPIRED,
    ):
        raise HTTPException(
            status_code=409,
            detail="Only an active or expired membership can be renewed.",
        )
    now = datetime.now(timezone.utc)
    old_status = membership.status
    old_valid_until = membership.valid_until
    if (
        old_status == MembershipStatus.EXPIRED
        or old_valid_until is None
        or old_valid_until < now
    ):
        membership.valid_from = now
        membership.valid_until = now + timedelta(days=MEMBERSHIP_TERM_DAYS)
    else:
        membership.valid_until = old_valid_until + timedelta(days=MEMBERSHIP_TERM_DAYS)
    membership.status = MembershipStatus.ACTIVE
    note = payload.note.strip() if payload and payload.note else None
    _add_history(
        db,
        membership,
        old_status,
        MembershipStatus.ACTIVE,
        current_user.id,
        note=note,
    )
    details = _status_change_details(membership, old_status, MembershipStatus.ACTIVE)
    details["changed"].append(
        {
            "field": "valid_until",
            "old_value": (old_valid_until.isoformat() if old_valid_until else None),
            "new_value": membership.valid_until.isoformat(),
        }
    )
    if note:
        details["note"] = note
    record_audit(
        db,
        "memberships.renewed",
        user_id=current_user.id,
        resource_type="membership",
        resource_id=membership.id,
        details=details,
        ip_address=request.client.host if request.client else None,
    )
    db.commit()
    db.refresh(membership)
    return _membership_out(membership, db, detail=True)


@router.post("/{membership_id}/suspend")
def suspend_membership(
    request: Request,
    membership_id: UUID,
    payload: ReasonRequest,
    current_user: User = Depends(require_permission("memberships.review")),
    db: Session = Depends(get_db),
):
    """Suspend an active membership (reason mandatory)."""
    membership = _get_membership_or_404(db, membership_id)
    if membership.status != MembershipStatus.ACTIVE:
        raise HTTPException(
            status_code=409,
            detail="Only an active membership can be suspended.",
        )
    membership.status = MembershipStatus.SUSPENDED
    _add_history(
        db,
        membership,
        MembershipStatus.ACTIVE,
        MembershipStatus.SUSPENDED,
        current_user.id,
        note=payload.reason.strip(),
    )
    record_audit(
        db,
        "memberships.suspended",
        user_id=current_user.id,
        resource_type="membership",
        resource_id=membership.id,
        details=_status_change_details(
            membership,
            MembershipStatus.ACTIVE,
            MembershipStatus.SUSPENDED,
            reason=payload.reason.strip(),
        ),
        ip_address=request.client.host if request.client else None,
    )
    db.commit()
    db.refresh(membership)
    return _membership_out(membership, db, detail=True)


@router.post("/{membership_id}/reactivate")
def reactivate_membership(
    request: Request,
    membership_id: UUID,
    payload: ReasonRequest,
    current_user: User = Depends(require_permission("memberships.review")),
    db: Session = Depends(get_db),
):
    """Reactivate a suspended membership (reason mandatory)."""
    membership = _get_membership_or_404(db, membership_id)
    if membership.status != MembershipStatus.SUSPENDED:
        raise HTTPException(
            status_code=409,
            detail="Only a suspended membership can be reactivated.",
        )
    membership.status = MembershipStatus.ACTIVE
    _add_history(
        db,
        membership,
        MembershipStatus.SUSPENDED,
        MembershipStatus.ACTIVE,
        current_user.id,
        note=payload.reason.strip(),
    )
    record_audit(
        db,
        "memberships.reactivated",
        user_id=current_user.id,
        resource_type="membership",
        resource_id=membership.id,
        details=_status_change_details(
            membership,
            MembershipStatus.SUSPENDED,
            MembershipStatus.ACTIVE,
            reason=payload.reason.strip(),
        ),
        ip_address=request.client.host if request.client else None,
    )
    db.commit()
    db.refresh(membership)
    return _membership_out(membership, db, detail=True)


@router.post("/expire-overdue")
def expire_overdue_memberships(
    request: Request,
    current_user: User = Depends(require_permission("memberships.review")),
    db: Session = Depends(get_db),
):
    """Flip every active membership past its valid_until to expired.

    One MembershipHistory row and one audit row per membership.
    Intended to be called by an admin (or a cron in Phase 17).
    """
    now = datetime.now(timezone.utc)
    overdue = (
        db.query(Membership)
        .filter(
            Membership.status == MembershipStatus.ACTIVE,
            Membership.valid_until.isnot(None),
            Membership.valid_until < now,
        )
        .all()
    )
    expired_ids = []
    for membership in overdue:
        _add_history(
            db,
            membership,
            MembershipStatus.ACTIVE,
            MembershipStatus.EXPIRED,
            current_user.id,
            note="Membership term expired.",
        )
        membership.status = MembershipStatus.EXPIRED
        record_audit(
            db,
            "memberships.expired",
            user_id=current_user.id,
            resource_type="membership",
            resource_id=membership.id,
            details=_status_change_details(
                membership,
                MembershipStatus.ACTIVE,
                MembershipStatus.EXPIRED,
            ),
            ip_address=request.client.host if request.client else None,
        )
        expired_ids.append(str(membership.id))
    db.commit()
    return {"expired_count": len(expired_ids), "expired_ids": expired_ids}


@router.get("/{membership_id}/history")
def get_membership_history(
    membership_id: UUID,
    current_user: User = Depends(require_permission("memberships.view")),
    db: Session = Depends(get_db),
):
    """Full status timeline + audit log for one membership."""
    membership = _get_membership_or_404(db, membership_id)
    history = sorted(membership.history, key=lambda h: h.created_at)
    audits = (
        db.query(AuditLog)
        .filter(
            AuditLog.resource_type == "membership",
            AuditLog.resource_id == membership.id,
        )
        .order_by(AuditLog.created_at)
        .all()
    )
    return {
        "membership_id": str(membership.id),
        "application_id": membership.application_id,
        "membership_number": membership.membership_number,
        "current_status": membership.status.value,
        "history": [
            {
                "old_status": h.old_status.value if h.old_status else None,
                "new_status": h.new_status.value,
                "note": h.note,
                "changed_by_id": (str(h.changed_by_id) if h.changed_by_id else None),
                "created_at": h.created_at.isoformat(),
            }
            for h in history
        ],
        "audit": [
            {
                "action": a.action,
                "user_id": str(a.user_id) if a.user_id else None,
                "details": a.details,
                "created_at": a.created_at.isoformat(),
            }
            for a in audits
        ],
    }


@router.get("/{membership_id}/documents/{document_id}")
def download_document(
    membership_id: UUID,
    document_id: UUID,
    current_user: User = Depends(require_permission("memberships.review")),
    db: Session = Depends(get_db),
):
    """Download one private application document (reviewers only)."""
    membership = _get_membership_or_404(db, membership_id)
    document = (
        db.query(MembershipDocument)
        .filter_by(id=document_id, membership_id=membership.id)
        .first()
    )
    if document is None:
        raise HTTPException(status_code=404, detail="Document not found.")
    if settings.cloudinary_configured:
        # Private Cloudinary asset: redirect to a signed URL that
        # expires after 1 hour (never serves the raw reference).
        url = signed_private_url(document.file_url, Path(document.file_name).suffix)
        if url is None:
            raise HTTPException(status_code=404, detail="Document not found.")
        return RedirectResponse(url, status_code=302)
    # Resolve inside the private uploads root (the stored file_url is
    # relative, e.g. uploads/memberships/<id>/<name>).
    path = (UPLOADS_ROOT / str(membership.id) / Path(document.file_url).name).resolve()
    if not path.is_relative_to(UPLOADS_ROOT.resolve()):
        raise HTTPException(status_code=404, detail="Document not found.")
    if not path.is_file():
        raise HTTPException(status_code=404, detail="Document not found.")
    return FileResponse(path, filename=document.file_name)

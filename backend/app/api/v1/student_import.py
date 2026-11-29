"""Bulk student import / export (Phase 10 Step 3).

Endpoints (all under ``/api/v1/students``):

- ``GET /import/template`` — empty sample CSV (or XLSX with
  ``?format=xlsx``) with the exact column headers the importer
  expects, plus one clearly fake example row.
- ``POST /import/preview`` — validate a CSV/XLSX file (max 5 MB)
  and report which rows are valid, which are not and why, and which
  are duplicates (inside the file or against the database).
  Reads only — it never writes to the database.
- ``POST /import`` — insert only the rows that pass validation and
  write one ``students.imported`` audit row per inserted student.
- ``GET /export`` — download the currently filtered student list
  as CSV, with the same privacy shaping as the list endpoint.

Import columns (the template is the contract; headers match
case-insensitively, extra columns are ignored):

- required: ``full_name``, ``department_code``, ``session``,
  ``district_name``, ``university_student_id``
- optional: ``full_name_bn``, ``upazila``, ``phone``, ``email``,
  ``current_address``, ``permanent_address``, ``status``
  (``current``/``alumni``, default ``current``),
  ``public_directory_consent``, ``profile_photo_consent``
  (``TRUE``/``FALSE``, default ``FALSE``)

``department_code`` is the department code (``STAT``, ``CSE`` …),
``district_name`` is the district name (``Sylhet`` …). Student IDs
are trimmed and compared case-insensitively; emails are trimmed
and lowercased — the same rules as the single-create endpoint.
"""

import csv
import io
import re
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, File, HTTPException, Query, Request, UploadFile
from fastapi.responses import Response, StreamingResponse
from openpyxl import Workbook, load_workbook
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.api.deps import can_view_student_sensitive, require_permission
from app.api.v1.students import (
    EMAIL_PATTERN,
    StudentStatus,
    _student_list_query,
)
from app.core.audit import record_audit
from app.db.models.identity import Student, User
from app.db.models.reference import Department, District
from app.db.session import get_db

router = APIRouter(prefix="/students", tags=["students"])

MAX_UPLOAD_BYTES = 5 * 1024 * 1024
MAX_ROWS = 1000

IMPORT_COLUMNS = [
    "full_name",
    "full_name_bn",
    "department_code",
    "session",
    "district_name",
    "upazila",
    "university_student_id",
    "phone",
    "email",
    "current_address",
    "permanent_address",
    "status",
    "public_directory_consent",
    "profile_photo_consent",
]

REQUIRED_COLUMNS = [
    "full_name",
    "department_code",
    "session",
    "district_name",
    "university_student_id",
]

TEMPLATE_EXAMPLE = {
    "full_name": "[MOCK] Example Student",
    "full_name_bn": "[MOCK] উদাহরণ শিক্ষার্থী",
    "department_code": "STAT",
    "session": "2022-23",
    "district_name": "Sylhet",
    "upazila": "Sylhet Sadar",
    "university_student_id": "MOCK-2022-999",
    "phone": "+8801000000999",
    "email": "example-student@example.invalid",
    "current_address": "[MOCK] Example Hall, JKKNIU",
    "permanent_address": "[MOCK] Example Village, Sylhet",
    "status": "current",
    "public_directory_consent": "FALSE",
    "profile_photo_consent": "FALSE",
}

_TRUE_VALUES = {"true", "1", "yes", "y"}
_FALSE_VALUES = {"false", "0", "no", "n", ""}


def _parse_bool(raw: str, field: str, errors: list[str]) -> bool:
    """Parse a TRUE/FALSE cell; append an error and return False."""
    value = (raw or "").strip().lower()
    if value in _TRUE_VALUES:
        return True
    if value in _FALSE_VALUES:
        return False
    errors.append(f"{field} must be TRUE or FALSE, got '{raw}'.")
    return False


def _cell_text(value) -> str:
    """Render an openpyxl cell value as stripped text."""
    if value is None:
        return ""
    if isinstance(value, bool):
        return "TRUE" if value else "FALSE"
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value).strip()


def _read_csv(content: bytes) -> list[dict[str, str]]:
    """Parse CSV bytes into raw row dicts (headers normalised)."""
    try:
        text = content.decode("utf-8-sig")
    except UnicodeDecodeError:
        raise HTTPException(
            status_code=400,
            detail="The CSV file must be UTF-8 encoded.",
        )
    reader = csv.DictReader(io.StringIO(text))
    if reader.fieldnames is None:
        raise HTTPException(
            status_code=400,
            detail="The file has no header row.",
        )
    headers = [name.strip().lower() for name in reader.fieldnames]
    missing = [c for c in REQUIRED_COLUMNS if c not in headers]
    if missing:
        raise HTTPException(
            status_code=400,
            detail=f"Missing required column(s): {', '.join(missing)}.",
        )
    rows = []
    for raw in reader:
        row = {}
        for header, value in zip(headers, raw.values()):
            if header in IMPORT_COLUMNS:
                row[header] = (value or "").strip()
        if any(row.values()):
            rows.append(row)
    return rows


def _read_xlsx(content: bytes) -> list[dict[str, str]]:
    """Parse XLSX bytes into raw row dicts (headers normalised)."""
    try:
        workbook = load_workbook(io.BytesIO(content), read_only=True, data_only=True)
    except Exception:
        raise HTTPException(
            status_code=400,
            detail="The file could not be read as an Excel workbook.",
        )
    sheet = workbook.active
    rows_iter = sheet.iter_rows(values_only=True)
    try:
        header_cells = next(rows_iter)
    except StopIteration:
        raise HTTPException(
            status_code=400,
            detail="The file has no header row.",
        )
    headers = [_cell_text(cell).lower() for cell in header_cells if _cell_text(cell)]
    missing = [c for c in REQUIRED_COLUMNS if c not in headers]
    if missing:
        raise HTTPException(
            status_code=400,
            detail=f"Missing required column(s): {', '.join(missing)}.",
        )
    rows = []
    for cells in rows_iter:
        row = {}
        for header, cell in zip(headers, cells):
            if header in IMPORT_COLUMNS:
                row[header] = _cell_text(cell)
        if any(row.values()):
            rows.append(row)
    return rows


async def _read_upload(file: UploadFile) -> list[dict[str, str]]:
    """Read and parse an uploaded CSV/XLSX file (max 5 MB)."""
    filename = (file.filename or "").lower()
    if not (filename.endswith(".csv") or filename.endswith(".xlsx")):
        raise HTTPException(
            status_code=400,
            detail="Only .csv and .xlsx files are accepted.",
        )
    content = await file.read()
    if len(content) > MAX_UPLOAD_BYTES:
        raise HTTPException(
            status_code=413,
            detail="The file is larger than the 5 MB limit.",
        )
    if filename.endswith(".csv"):
        rows = _read_csv(content)
    else:
        rows = _read_xlsx(content)
    if not rows:
        raise HTTPException(
            status_code=400,
            detail="The file has no data rows.",
        )
    if len(rows) > MAX_ROWS:
        raise HTTPException(
            status_code=400,
            detail=f"The file has more than the {MAX_ROWS}-row limit.",
        )
    return rows


def _validate_rows(db: Session, raw_rows: list[dict[str, str]]) -> list[dict]:
    """Validate every row; return per-row results with cleaned data.

    Each result: ``{"row_number", "valid", "errors", "data"}`` where
    ``row_number`` counts the header as row 1 and ``data`` is the
    cleaned payload (``department_id``/``district_id`` resolved to
    UUIDs) when the row is valid, else ``None``.
    """
    departments = {dept.code.upper(): dept for dept in db.query(Department).all()}
    districts = {dist.name.strip().lower(): dist for dist in db.query(District).all()}
    # Duplicates already in the database (bulk lookup, normalised).
    wanted_ids = {
        (row.get("university_student_id") or "").strip().upper()
        for row in raw_rows
        if (row.get("university_student_id") or "").strip()
    }
    existing_ids = set()
    if wanted_ids:
        existing_ids = {
            row[0]
            for row in db.query(func.upper(func.btrim(Student.university_student_id)))
            .filter(
                func.upper(func.btrim(Student.university_student_id)).in_(wanted_ids)
            )
            .all()
        }
    wanted_emails = {
        (row.get("email") or "").strip().lower()
        for row in raw_rows
        if (row.get("email") or "").strip()
    }
    existing_emails = set()
    if wanted_emails:
        existing_emails = {
            row[0]
            for row in db.query(func.lower(func.btrim(Student.email)))
            .filter(func.lower(func.btrim(Student.email)).in_(wanted_emails))
            .all()
        }
    seen_ids: set[str] = set()
    seen_emails: set[str] = set()
    results = []
    for index, raw in enumerate(raw_rows):
        row_number = index + 2  # header is row 1
        errors: list[str] = []
        full_name = (raw.get("full_name") or "").strip()
        if not full_name:
            errors.append("full_name is required.")
        elif len(full_name) > 150:
            errors.append("full_name is longer than 150 characters.")
        department_code = (raw.get("department_code") or "").strip().upper()
        department = departments.get(department_code) if department_code else None
        if not department_code:
            errors.append("department_code is required.")
        elif department is None:
            errors.append(f"Unknown department code '{department_code}'.")
        session = (raw.get("session") or "").strip()
        if not session:
            errors.append("session is required.")
        district_name = (raw.get("district_name") or "").strip().lower()
        district = districts.get(district_name) if district_name else None
        if not district_name:
            errors.append("district_name is required.")
        elif district is None:
            errors.append(f"Unknown district '{raw.get('district_name') or ''}'.")
        student_id = (raw.get("university_student_id") or "").strip()
        if not student_id:
            errors.append("university_student_id is required.")
        elif len(student_id) > 50:
            errors.append("university_student_id is longer than 50 characters.")
        elif student_id.upper() in seen_ids:
            errors.append(
                f"university_student_id '{student_id}' appears twice in the file."
            )
        elif student_id.upper() in existing_ids:
            errors.append(f"university_student_id '{student_id}' already exists.")
        email = (raw.get("email") or "").strip().lower()
        if email:
            if not re.match(EMAIL_PATTERN, email):
                errors.append(f"email '{email}' is not a valid email address.")
            elif email in seen_emails:
                errors.append(f"email '{email}' appears twice in the file.")
            elif email in existing_emails:
                errors.append(f"email '{email}' already exists.")
        status_raw = (raw.get("status") or "current").strip().lower()
        status = StudentStatus.CURRENT
        if status_raw == "alumni":
            status = StudentStatus.ALUMNI
        elif status_raw != "current":
            errors.append("status must be 'current' or 'alumni'.")
        public_consent = _parse_bool(
            raw.get("public_directory_consent") or "",
            "public_directory_consent",
            errors,
        )
        photo_consent = _parse_bool(
            raw.get("profile_photo_consent") or "",
            "profile_photo_consent",
            errors,
        )
        seen_ids.add(student_id.upper())
        if email:
            seen_emails.add(email)
        data = None
        if not errors:
            data = {
                "full_name": full_name,
                "full_name_bn": (raw.get("full_name_bn") or "").strip() or None,
                "department_id": department.id,
                "session": session,
                "district_id": district.id,
                "upazila": (raw.get("upazila") or "").strip() or None,
                "university_student_id": student_id,
                "phone": (raw.get("phone") or "").strip() or None,
                "email": email or None,
                "current_address": (raw.get("current_address") or "").strip() or None,
                "permanent_address": (raw.get("permanent_address") or "").strip()
                or None,
                "status": status,
                "profile_photo_url": None,
                "public_directory_consent": public_consent,
                "profile_photo_consent": photo_consent,
            }
        results.append(
            {
                "row_number": row_number,
                "valid": not errors,
                "errors": errors,
                "data": data,
            }
        )
    return results


def _template_csv_bytes() -> bytes:
    buffer = io.StringIO()
    writer = csv.DictWriter(buffer, fieldnames=IMPORT_COLUMNS)
    writer.writeheader()
    writer.writerow(TEMPLATE_EXAMPLE)
    return buffer.getvalue().encode("utf-8")


def _template_xlsx_bytes() -> bytes:
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "Students"
    sheet.append(IMPORT_COLUMNS)
    sheet.append([TEMPLATE_EXAMPLE[c] for c in IMPORT_COLUMNS])
    buffer = io.BytesIO()
    workbook.save(buffer)
    return buffer.getvalue()


@router.get("/import/template")
def download_import_template(
    format: str = Query(default="csv", pattern="^(csv|xlsx)$"),
    current_user: User = Depends(require_permission("students.view")),
    db: Session = Depends(get_db),
):
    """Download the empty import template (CSV, or XLSX)."""
    if format == "xlsx":
        return Response(
            content=_template_xlsx_bytes(),
            media_type=(
                "application/vnd.openxmlformats-officedocument." "spreadsheetml.sheet"
            ),
            headers={
                "Content-Disposition": (
                    'attachment; filename="students-import-template.xlsx"'
                )
            },
        )
    return Response(
        content=_template_csv_bytes(),
        media_type="text/csv",
        headers={
            "Content-Disposition": (
                'attachment; filename="students-import-template.csv"'
            )
        },
    )


@router.post("/import/preview")
async def preview_import(
    file: UploadFile = File(...),
    current_user: User = Depends(require_permission("students.create")),
    db: Session = Depends(get_db),
):
    """Validate an import file without writing anything."""
    raw_rows = await _read_upload(file)
    results = _validate_rows(db, raw_rows)
    valid = [r for r in results if r["valid"]]
    return {
        "filename": file.filename,
        "total_rows": len(results),
        "valid_rows": len(valid),
        "invalid_rows": len(results) - len(valid),
        "rows": results,
    }


@router.post("/import")
async def import_students(
    request: Request,
    file: UploadFile = File(...),
    current_user: User = Depends(require_permission("students.create")),
    db: Session = Depends(get_db),
):
    """Insert only the rows that pass validation; audit each one."""
    raw_rows = await _read_upload(file)
    results = _validate_rows(db, raw_rows)
    inserted_ids: list[str] = []
    failed = []
    for result in results:
        if not result["valid"]:
            failed.append(
                {"row_number": result["row_number"], "errors": result["errors"]}
            )
            continue
        data = result["data"]
        student = Student(**data)
        db.add(student)
        try:
            # Savepoint per row: a race duplicate fails only this row.
            with db.begin_nested():
                db.flush()
        except Exception:
            failed.append(
                {
                    "row_number": result["row_number"],
                    "errors": [
                        "A student with this student ID or email already exists."
                    ],
                }
            )
            continue
        record_audit(
            db,
            "students.imported",
            user_id=current_user.id,
            resource_type="student",
            resource_id=student.id,
            details={
                "university_student_id": student.university_student_id,
                "source": "bulk_import",
                "filename": file.filename,
            },
            ip_address=request.client.host if request.client else None,
        )
        inserted_ids.append(str(student.id))
    db.commit()
    return {
        "filename": file.filename,
        "total_rows": len(results),
        "inserted": len(inserted_ids),
        "skipped": len(failed),
        "inserted_ids": inserted_ids,
        "errors": failed,
    }


@router.get("/export")
def export_students(
    q: str | None = Query(default=None, max_length=100),
    department: str | None = Query(default=None, max_length=20),
    session: str | None = Query(default=None, max_length=20),
    district: str | None = Query(default=None, max_length=100),
    status: StudentStatus | None = Query(default=None),
    include_inactive: bool = Query(default=False),
    current_user: User = Depends(require_permission("students.view")),
    db: Session = Depends(get_db),
):
    """Download the filtered student list as CSV.

    Columns follow the same privacy rule as the list endpoint:
    a Member gets only the basic columns; executive/admin roles
    get the full set (which round-trips through the importer).
    """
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
    students = query.order_by(Student.full_name).all()
    if privileged:
        columns = IMPORT_COLUMNS
    else:
        columns = [
            "full_name",
            "full_name_bn",
            "department_code",
            "session",
            "status",
        ]
    buffer = io.StringIO()
    writer = csv.DictWriter(buffer, fieldnames=columns)
    writer.writeheader()
    for student in students:
        row = {
            "full_name": student.full_name,
            "full_name_bn": student.full_name_bn or "",
            "department_code": student.department.code,
            "session": student.session,
            "district_name": student.district.name,
            "upazila": student.upazila or "",
            "university_student_id": student.university_student_id,
            "phone": student.phone or "",
            "email": student.email or "",
            "current_address": student.current_address or "",
            "permanent_address": student.permanent_address or "",
            "status": student.status.value,
            "public_directory_consent": (
                "TRUE" if student.public_directory_consent else "FALSE"
            ),
            "profile_photo_consent": (
                "TRUE" if student.profile_photo_consent else "FALSE"
            ),
        }
        writer.writerow({c: row[c] for c in columns})
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d")
    return StreamingResponse(
        iter([buffer.getvalue()]),
        media_type="text/csv",
        headers={
            "Content-Disposition": (
                f'attachment; filename="students-export-{stamp}.csv"'
            )
        },
    )

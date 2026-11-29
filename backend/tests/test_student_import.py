"""Tests for Phase 10 Step 3 — bulk student import/export.

Each test gets a fresh throwaway database (``sda_test_import``)
seeded with the mock data from ``scripts/seed.py`` — 3 students,
4 departments, 4 districts. Nothing here touches the dev database.
"""

import csv
import io

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import NullPool

import app.db.models  # noqa: F401  (registers models with Base.metadata)
from app.core.config import get_settings
from app.core.security import hash_password
from app.db.base import Base
from app.db.models.access import Role, UserRole
from app.db.models.audit import AuditLog
from app.db.models.identity import Student, User
from app.main import app
from scripts.seed import run_seed

TEST_DB = "sda_test_import"
PASSWORD = "TestPass123"


@pytest.fixture(scope="module")
def engine():
    """Create the throwaway database once per module."""
    base_url = get_settings().database_url.rsplit("/", 1)[0]
    admin = create_engine(f"{base_url}/postgres", isolation_level="AUTOCOMMIT")
    with admin.connect() as conn:
        conn.execute(text(f'DROP DATABASE IF EXISTS "{TEST_DB}"'))
        conn.execute(text(f'CREATE DATABASE "{TEST_DB}"'))
    test_engine = create_engine(f"{base_url}/{TEST_DB}", poolclass=NullPool)
    Base.metadata.create_all(test_engine)
    yield test_engine
    test_engine.dispose()
    with admin.connect() as conn:
        conn.execute(text(f'DROP DATABASE IF EXISTS "{TEST_DB}"'))
    admin.dispose()


@pytest.fixture
def db(engine):
    """Wipe and re-seed before every test."""
    session = sessionmaker(bind=engine)()
    for table in (
        "membership_history",
        "membership_documents",
        "memberships",
        "event_registrations",
        "committee_members",
        "gallery_media",
        "gallery_albums",
        "events",
        "notices",
        "news",
        "committee_positions",
        "committees",
        "audit_logs",
        "user_roles",
        "refresh_tokens",
        "password_reset_tokens",
        "users",
        "students",
    ):
        session.execute(text(f"DELETE FROM {table}"))
    session.commit()
    run_seed(session)
    yield session
    session.close()


@pytest.fixture
def client(db):
    """Test client wired to the throwaway database."""
    from app.db.session import get_db

    app.dependency_overrides[get_db] = lambda: db
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()


def make_user(db, email="test@example.invalid", password=PASSWORD):
    """Create a user with a bcrypt-hashed password (or reuse it)."""
    existing = db.query(User).filter_by(email=email).first()
    if existing is not None:
        return existing
    user = User(
        email=email, password_hash=hash_password(password), full_name="Test User"
    )
    db.add(user)
    db.commit()
    return user


def make_user_with_role(db, role_name, email):
    """Create a user and assign one role (seed provides roles)."""
    user = make_user(db, email=email)
    role = db.query(Role).filter_by(name=role_name).one()
    if db.query(UserRole).filter_by(user_id=user.id, role_id=role.id).first() is None:
        db.add(UserRole(user_id=user.id, role_id=role.id))
        db.commit()
    return user


def login_as(client, db, role_name, email):
    """Log in as a user with one role; cookies are kept by the client."""
    make_user_with_role(db, role_name, email)
    resp = client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": PASSWORD},
    )
    assert resp.status_code == 200, resp.text


def csv_bytes(rows):
    """Build CSV bytes from a list of row dicts."""
    buffer = io.StringIO()
    writer = csv.DictWriter(
        buffer,
        fieldnames=[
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
        ],
    )
    writer.writeheader()
    for row in rows:
        writer.writerow(row)
    return buffer.getvalue().encode("utf-8")


def valid_row(**overrides):
    row = {
        "full_name": "[MOCK] Import Student",
        "full_name_bn": "",
        "department_code": "STAT",
        "session": "2022-23",
        "district_name": "Sylhet",
        "upazila": "Sylhet Sadar",
        "university_student_id": "MOCK-2022-200",
        "phone": "+8801000000200",
        "email": "import-student@example.invalid",
        "current_address": "",
        "permanent_address": "",
        "status": "current",
        "public_directory_consent": "FALSE",
        "profile_photo_consent": "FALSE",
    }
    row.update(overrides)
    return row


def test_template_csv_has_correct_headers(client, db):
    login_as(client, db, "super_admin", "sa@example.invalid")
    resp = client.get("/api/v1/students/import/template")
    assert resp.status_code == 200, resp.text
    assert "text/csv" in resp.headers["content-type"]
    assert "attachment" in resp.headers["content-disposition"]
    reader = csv.DictReader(io.StringIO(resp.text))
    assert "university_student_id" in reader.fieldnames
    assert "department_code" in reader.fieldnames
    assert "district_name" in reader.fieldnames
    assert "public_directory_consent" in reader.fieldnames
    rows = list(reader)
    assert len(rows) == 1
    assert rows[0]["university_student_id"] == "MOCK-2022-999"


def test_template_xlsx(client, db):
    from openpyxl import load_workbook

    login_as(client, db, "super_admin", "sa@example.invalid")
    resp = client.get("/api/v1/students/import/template?format=xlsx")
    assert resp.status_code == 200, resp.text
    assert "spreadsheetml" in resp.headers["content-type"]
    workbook = load_workbook(io.BytesIO(resp.content), read_only=True)
    rows = list(workbook.active.iter_rows(values_only=True))
    assert rows[0][0] == "full_name"
    assert "university_student_id" in rows[0]
    assert rows[1][6] == "MOCK-2022-999"


def test_preview_csv_mixed_rows_writes_nothing(client, db):
    login_as(client, db, "super_admin", "sa@example.invalid")
    content = csv_bytes(
        [
            valid_row(),
            valid_row(
                full_name="[MOCK] Bad Department",
                university_student_id="MOCK-2022-201",
                department_code="XXXX",
            ),
            valid_row(
                full_name="[MOCK] Already There",
                university_student_id="MOCK-2020-001",
                email="other@example.invalid",
            ),
            valid_row(
                full_name="[MOCK] Same ID Again",
                university_student_id="mock-2022-200",
                email="second@example.invalid",
            ),
        ]
    )
    resp = client.post(
        "/api/v1/students/import/preview",
        files={"file": ("students.csv", content, "text/csv")},
    )
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["total_rows"] == 4
    assert body["valid_rows"] == 1
    assert body["invalid_rows"] == 3
    assert body["rows"][0]["valid"] is True
    assert body["rows"][0]["row_number"] == 2
    assert any("XXXX" in e for e in body["rows"][1]["errors"])
    assert any("already exists" in e for e in body["rows"][2]["errors"])
    assert any("twice in the file" in e for e in body["rows"][3]["errors"])
    # Preview writes nothing.
    assert db.query(Student).count() == 3


def test_preview_xlsx(client, db):
    from openpyxl import Workbook

    login_as(client, db, "super_admin", "sa@example.invalid")
    workbook = Workbook()
    sheet = workbook.active
    sheet.append(
        [
            "full_name",
            "department_code",
            "session",
            "district_name",
            "university_student_id",
        ]
    )
    sheet.append(["[MOCK] Xlsx Student", "CSE", "2021-22", "Habiganj", "MOCK-2021-300"])
    buffer = io.BytesIO()
    workbook.save(buffer)
    resp = client.post(
        "/api/v1/students/import/preview",
        files={
            "file": (
                "students.xlsx",
                buffer.getvalue(),
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            )
        },
    )
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["total_rows"] == 1
    assert body["valid_rows"] == 1
    assert body["rows"][0]["data"]["university_student_id"] == "MOCK-2021-300"


def test_import_inserts_only_valid_rows_and_audits(client, db):
    login_as(client, db, "student_data_manager", "sdm@example.invalid")
    content = csv_bytes(
        [
            valid_row(),
            valid_row(
                full_name="[MOCK] Bad District",
                university_student_id="MOCK-2022-201",
                district_name="Dhaka",
            ),
        ]
    )
    resp = client.post(
        "/api/v1/students/import",
        files={"file": ("students.csv", content, "text/csv")},
    )
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["inserted"] == 1
    assert body["skipped"] == 1
    assert len(body["inserted_ids"]) == 1
    assert db.query(Student).count() == 4
    created = db.query(Student).filter_by(university_student_id="MOCK-2022-200").one()
    assert created.email == "import-student@example.invalid"
    row = db.query(AuditLog).filter_by(action="students.imported").one()
    assert row.details["university_student_id"] == "MOCK-2022-200"
    assert row.details["source"] == "bulk_import"


def test_preview_and_import_forbidden_for_member(client, db):
    login_as(client, db, "member", "member@example.invalid")
    content = csv_bytes([valid_row()])
    resp = client.post(
        "/api/v1/students/import/preview",
        files={"file": ("students.csv", content, "text/csv")},
    )
    assert resp.status_code == 403
    resp = client.post(
        "/api/v1/students/import",
        files={"file": ("students.csv", content, "text/csv")},
    )
    assert resp.status_code == 403


def test_export_csv_full_shape_for_sa_and_basic_for_member(client, db):
    login_as(client, db, "super_admin", "sa@example.invalid")
    resp = client.get("/api/v1/students/export")
    assert resp.status_code == 200, resp.text
    assert "text/csv" in resp.headers["content-type"]
    assert "attachment" in resp.headers["content-disposition"]
    reader = csv.DictReader(io.StringIO(resp.text))
    assert "email" in reader.fieldnames
    assert "university_student_id" in reader.fieldnames
    rows = list(reader)
    assert len(rows) == 3
    assert {r["university_student_id"] for r in rows} == {
        "MOCK-2020-001",
        "MOCK-2021-002",
        "MOCK-2019-003",
    }
    # Filtered export.
    resp = client.get("/api/v1/students/export?department=CSE")
    rows = list(csv.DictReader(io.StringIO(resp.text)))
    assert len(rows) == 0
    # A Member gets only the basic columns — no sensitive data.
    login_as(client, db, "member", "member@example.invalid")
    resp = client.get("/api/v1/students/export")
    assert resp.status_code == 200, resp.text
    reader = csv.DictReader(io.StringIO(resp.text))
    assert "email" not in reader.fieldnames
    assert "phone" not in reader.fieldnames
    assert "university_student_id" not in reader.fieldnames
    assert "full_name" in reader.fieldnames
    assert len(list(reader)) == 3


def test_import_file_too_large(client, db):
    login_as(client, db, "super_admin", "sa@example.invalid")
    content = b"full_name,department_code,session,district_name,university_student_id\n"
    content += b"x" * (5 * 1024 * 1024)
    resp = client.post(
        "/api/v1/students/import/preview",
        files={"file": ("big.csv", content, "text/csv")},
    )
    assert resp.status_code == 413


def test_import_wrong_extension_and_missing_column(client, db):
    login_as(client, db, "super_admin", "sa@example.invalid")
    resp = client.post(
        "/api/v1/students/import/preview",
        files={"file": ("students.txt", b"hello", "text/plain")},
    )
    assert resp.status_code == 400
    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow(["full_name", "department_code", "session"])
    writer.writerow(["[MOCK] No District", "STAT", "2022-23"])
    resp = client.post(
        "/api/v1/students/import/preview",
        files={"file": ("students.csv", buffer.getvalue().encode(), "text/csv")},
    )
    assert resp.status_code == 400
    assert "district_name" in resp.text

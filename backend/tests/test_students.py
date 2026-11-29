"""Tests for Phase 10 Step 1 (Student CRUD + privacy).

Runs against a throwaway PostgreSQL database (``sda_test_students``),
created and dropped by the fixture — never the development database.
Each test starts from the seed's base state (4 districts, 4
departments, 9 roles, 22 permissions, 3 [MOCK] students).
"""

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session
from sqlalchemy.pool import NullPool

import app.db.models  # noqa: F401  (registers models with Base.metadata)
from app.core.config import get_settings
from app.core.security import hash_password
from app.db.base import Base
from app.db.models.access import Role, UserRole
from app.db.models.audit import AuditLog
from app.db.models.identity import Student, User
from app.db.models.reference import Department, District
from app.db.session import get_db
from app.main import app
from scripts.seed import run_seed

TEST_DB = "sda_test_students"
PASSWORD = "test-password-123"

# Restricted keys — must NEVER appear in a Member's response.
SENSITIVE_KEYS = {
    "phone",
    "email",
    "university_student_id",
    "district",
    "upazila",
    "current_address",
    "permanent_address",
}


@pytest.fixture(scope="module")
def engine():
    """Create sda_test_students, create all tables, drop afterwards."""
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


@pytest.fixture()
def db(engine):
    """Fresh seed state per test."""
    session = Session(engine)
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
    session.rollback()
    session.close()


@pytest.fixture()
def client(db):
    """TestClient whose get_db dependency uses the test database."""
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


def login(client, email="test@example.invalid", password=PASSWORD):
    """Log in; returns the response (cookies land in the jar)."""
    return client.post(
        "/api/v1/auth/login", json={"email": email, "password": password}
    )


def login_as(client, db, role_name, email):
    """Create a user with a role and log in as them."""
    make_user_with_role(db, role_name, email)
    assert login(client, email=email).status_code == 200
    return email


def student_payload(db, **overrides):
    """A valid create payload (Statistics, Sylhet, current)."""
    department = db.query(Department).filter_by(code="STAT").one()
    district = db.query(District).filter_by(name="Sylhet").one()
    payload = {
        "full_name": "[MOCK] New Student",
        "department_id": str(department.id),
        "session": "2022-23",
        "district_id": str(district.id),
        "university_student_id": "MOCK-2022-100",
        "phone": "+8801000000100",
        "email": "new-student@example.invalid",
    }
    payload.update(overrides)
    return payload


def seed_student_ids(db):
    """university_student_id -> id for the 3 seeded mock students."""
    return {s.university_student_id: s.id for s in db.query(Student).all()}


def test_create_student_as_sdm_201_and_audit(client, db):
    login_as(client, db, "student_data_manager", "sdm@example.invalid")
    resp = client.post("/api/v1/students", json=student_payload(db))
    assert resp.status_code == 201, resp.text
    body = resp.json()
    assert body["university_student_id"] == "MOCK-2022-100"
    assert body["phone"] == "+8801000000100"
    assert body["is_active"] is True
    assert db.query(AuditLog).filter_by(action="students.created").count() == 1


def test_create_student_duplicate_id_and_email_409(client, db):
    login_as(client, db, "super_admin", "sa@example.invalid")
    resp = client.post(
        "/api/v1/students",
        json=student_payload(db, university_student_id="MOCK-2020-001"),
    )
    assert resp.status_code == 409, resp.text
    assert resp.json()["error"]["code"] == "conflict"
    resp = client.post(
        "/api/v1/students",
        json=student_payload(
            db,
            university_student_id="MOCK-2022-101",
            email="mock-student-2@example.invalid",
        ),
    )
    assert resp.status_code == 409, resp.text


def test_create_student_unknown_department_or_district_400(client, db):
    login_as(client, db, "super_admin", "sa@example.invalid")
    import uuid

    resp = client.post(
        "/api/v1/students",
        json=student_payload(db, department_id=str(uuid.uuid4())),
    )
    assert resp.status_code == 400, resp.text
    resp = client.post(
        "/api/v1/students",
        json=student_payload(db, district_id=str(uuid.uuid4())),
    )
    assert resp.status_code == 400, resp.text


def test_create_student_forbidden_for_member_and_president(client, db):
    login_as(client, db, "member", "member@example.invalid")
    assert client.post("/api/v1/students", json=student_payload(db)).status_code == 403
    login_as(client, db, "president", "president@example.invalid")
    assert client.post("/api/v1/students", json=student_payload(db)).status_code == 403
    client.cookies.clear()
    assert client.post("/api/v1/students", json=student_payload(db)).status_code == 401


def test_list_as_member_has_basic_shape_only(client, db):
    login_as(client, db, "member", "member@example.invalid")
    resp = client.get("/api/v1/students")
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["total"] == 3
    for item in body["items"]:
        assert not (SENSITIVE_KEYS & set(item.keys())), item.keys()
        assert item["full_name"]
        assert item["department"]["code"] == "STAT"
        assert item["status"] in ("current", "alumni")


def test_list_as_super_admin_has_full_shape(client, db):
    login_as(client, db, "super_admin", "sa@example.invalid")
    resp = client.get("/api/v1/students")
    assert resp.status_code == 200, resp.text
    assert resp.json()["total"] == 3
    item = resp.json()["items"][0]
    assert SENSITIVE_KEYS <= set(item.keys()), item.keys()
    assert item["district"]["name"] in (
        "Sylhet",
        "Maulvibazar",
        "Sunamganj",
        "Habiganj",
    )


def test_list_filters_and_search(client, db):
    login_as(client, db, "super_admin", "sa@example.invalid")
    assert client.get("/api/v1/students?department=STAT").json()["total"] == 3
    assert client.get("/api/v1/students?department=CSE").json()["total"] == 0
    assert client.get("/api/v1/students?session=2020-21").json()["total"] == 1
    assert client.get("/api/v1/students?district=Sylhet").json()["total"] == 2
    assert client.get("/api/v1/students?district=Maulvibazar").json()["total"] == 1
    assert client.get("/api/v1/students?status=alumni").json()["total"] == 1
    assert client.get("/api/v1/students?q=Alumnus").json()["total"] == 1
    assert client.get("/api/v1/students?q=MOCK-2021-002").json()["total"] == 1


def test_list_search_by_student_id_hidden_from_member(client, db):
    """A Member searching by student ID learns nothing (name-only)."""
    login_as(client, db, "member", "member@example.invalid")
    assert client.get("/api/v1/students?q=MOCK-2021-002").json()["total"] == 0
    assert client.get("/api/v1/students?q=Test%20Student").json()["total"] == 2


def test_list_pagination_cap(client, db):
    login_as(client, db, "super_admin", "sa@example.invalid")
    body = client.get("/api/v1/students?limit=100").json()
    assert body["limit"] == 50
    assert body["total"] == 3
    assert client.get("/api/v1/students?limit=2&offset=2").json()["total"] == 3
    assert len(client.get("/api/v1/students?limit=2&offset=2").json()["items"]) == 1


def test_get_detail_member_vs_admin(client, db):
    ids = seed_student_ids(db)
    target = str(ids["MOCK-2020-001"])
    login_as(client, db, "member", "member@example.invalid")
    resp = client.get(f"/api/v1/students/{target}")
    assert resp.status_code == 200, resp.text
    assert not (SENSITIVE_KEYS & set(resp.json().keys()))
    login_as(client, db, "president", "president@example.invalid")
    resp = client.get(f"/api/v1/students/{target}")
    assert resp.status_code == 200, resp.text
    assert resp.json()["phone"] == "+8801000000001"
    import uuid

    assert client.get(f"/api/v1/students/{uuid.uuid4()}").status_code == 404


def test_patch_as_sdm_200_and_audit(client, db):
    login_as(client, db, "student_data_manager", "sdm@example.invalid")
    ids = seed_student_ids(db)
    target = str(ids["MOCK-2020-001"])
    resp = client.patch(
        f"/api/v1/students/{target}",
        json={"phone": "+8801000000999", "status": "alumni"},
    )
    assert resp.status_code == 200, resp.text
    assert resp.json()["phone"] == "+8801000000999"
    assert resp.json()["status"] == "alumni"
    row = db.query(AuditLog).filter_by(action="students.updated").one()
    changed = {c["field"]: c for c in row.details["changed"]}
    assert set(changed) == {"phone", "status"}
    assert changed["phone"]["old_value"] == "+8801000000001"
    assert changed["phone"]["new_value"] == "+8801000000999"
    assert changed["status"]["old_value"] == "current"
    assert changed["status"]["new_value"] == "alumni"


def test_patch_duplicate_email_409_and_forbidden_roles(client, db):
    login_as(client, db, "super_admin", "sa@example.invalid")
    ids = seed_student_ids(db)
    target = str(ids["MOCK-2020-001"])
    resp = client.patch(
        f"/api/v1/students/{target}", json={"email": "mock-student-2@example.invalid"}
    )
    assert resp.status_code == 409, resp.text
    login_as(client, db, "member", "member@example.invalid")
    resp = client.patch(f"/api/v1/students/{target}", json={"phone": "x"})
    assert resp.status_code == 403, resp.text
    login_as(client, db, "president", "president@example.invalid")
    resp = client.patch(f"/api/v1/students/{target}", json={"phone": "x"})
    assert resp.status_code == 403, resp.text


def test_deactivate_soft_delete_and_reactivate(client, db):
    login_as(client, db, "super_admin", "sa@example.invalid")
    ids = seed_student_ids(db)
    target = str(ids["MOCK-2020-001"])
    resp = client.delete(f"/api/v1/students/{target}")
    assert resp.status_code == 200, resp.text
    assert resp.json()["is_active"] is False
    assert db.query(AuditLog).filter_by(action="students.deactivated").count() == 1
    # Hidden from the default list, visible with include_inactive.
    assert client.get("/api/v1/students").json()["total"] == 2
    assert client.get("/api/v1/students?include_inactive=true").json()["total"] == 3
    # A Member cannot see the deactivated student at all.
    login_as(client, db, "member", "member@example.invalid")
    assert client.get("/api/v1/students").json()["total"] == 2
    assert client.get("/api/v1/students?include_inactive=true").json()["total"] == 2
    assert client.get(f"/api/v1/students/{target}").status_code == 404
    # Reactivate via PATCH.
    login_as(client, db, "super_admin", "sa@example.invalid")
    resp = client.patch(f"/api/v1/students/{target}", json={"is_active": True})
    assert resp.status_code == 200, resp.text
    assert resp.json()["is_active"] is True
    assert client.get("/api/v1/students").json()["total"] == 3


def test_deactivate_forbidden_for_member(client, db):
    login_as(client, db, "member", "member@example.invalid")
    ids = seed_student_ids(db)
    target = str(ids["MOCK-2020-001"])
    assert client.delete(f"/api/v1/students/{target}").status_code == 403


def test_create_student_id_trimmed_and_case_insensitive_duplicate(client, db):
    """Step 2: '  MOCK-2022-100 ' and 'mock-2022-100' are the same ID."""
    login_as(client, db, "super_admin", "sa@example.invalid")
    resp = client.post(
        "/api/v1/students",
        json=student_payload(db, university_student_id="  MOCK-2022-100 "),
    )
    assert resp.status_code == 201, resp.text
    assert resp.json()["university_student_id"] == "MOCK-2022-100"
    resp = client.post(
        "/api/v1/students",
        json=student_payload(
            db,
            university_student_id="mock-2022-100",
            email="another@example.invalid",
        ),
    )
    assert resp.status_code == 409, resp.text
    assert resp.json()["error"]["code"] == "conflict"


def test_create_email_trimmed_lowercased_and_case_insensitive_duplicate(client, db):
    """Step 2: '  New@Example.INVALID ' is stored as 'new@example.invalid'."""
    login_as(client, db, "super_admin", "sa@example.invalid")
    resp = client.post(
        "/api/v1/students",
        json=student_payload(db, email="  New@Example.INVALID "),
    )
    assert resp.status_code == 201, resp.text
    assert resp.json()["email"] == "new@example.invalid"
    resp = client.post(
        "/api/v1/students",
        json=student_payload(
            db,
            university_student_id="MOCK-2022-101",
            email="NEW@example.invalid",
        ),
    )
    assert resp.status_code == 409, resp.text


def test_patch_duplicate_id_different_case_409(client, db):
    """Step 2: PATCH to an existing ID in another case is a 409."""
    login_as(client, db, "super_admin", "sa@example.invalid")
    ids = seed_student_ids(db)
    target = str(ids["MOCK-2021-002"])
    resp = client.patch(
        f"/api/v1/students/{target}",
        json={"university_student_id": "  mock-2020-001 "},
    )
    assert resp.status_code == 409, resp.text


def test_consent_flags_update_and_audit(client, db):
    """Step 2: consent flags update via PATCH, audited old -> new."""
    login_as(client, db, "student_data_manager", "sdm@example.invalid")
    ids = seed_student_ids(db)
    # Student 2 starts with both consents False.
    target = str(ids["MOCK-2021-002"])
    resp = client.patch(
        f"/api/v1/students/{target}",
        json={
            "public_directory_consent": True,
            "profile_photo_consent": True,
        },
    )
    assert resp.status_code == 200, resp.text
    assert resp.json()["public_directory_consent"] is True
    assert resp.json()["profile_photo_consent"] is True
    row = db.query(AuditLog).filter_by(action="students.updated").one()
    changed = {c["field"]: c for c in row.details["changed"]}
    assert changed["public_directory_consent"]["old_value"] is False
    assert changed["public_directory_consent"]["new_value"] is True
    assert changed["profile_photo_consent"]["old_value"] is False
    assert changed["profile_photo_consent"]["new_value"] is True


def test_deactivate_audit_records_old_and_new(client, db):
    """Step 2: soft-delete audit shows is_active true -> false."""
    login_as(client, db, "super_admin", "sa@example.invalid")
    ids = seed_student_ids(db)
    target = str(ids["MOCK-2020-001"])
    assert client.delete(f"/api/v1/students/{target}").status_code == 200
    row = db.query(AuditLog).filter_by(action="students.deactivated").one()
    assert row.details["changed"] == [
        {"field": "is_active", "old_value": True, "new_value": False}
    ]

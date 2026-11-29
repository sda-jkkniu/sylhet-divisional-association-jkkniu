"""Tests for Phase 11 Step 1 — User <-> Student link + Member self-service.

Runs against a throwaway PostgreSQL database (``sda_test_member``),
created and dropped by the fixture — never the development database.
Each test starts from the seed's base state (3 [MOCK] students,
9 roles, 22 permissions).
"""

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

TEST_DB = "sda_test_member"
PASSWORD = "TestPass123"


@pytest.fixture(scope="module")
def engine():
    """Create sda_test_member, create all tables, drop afterwards."""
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


def seed_student_ids(db):
    return {row.university_student_id: row.id for row in db.query(Student).all()}


def link(client, db, student_id, user_id):
    login_as(client, db, "super_admin", "sa@example.invalid")
    return client.post(
        f"/api/v1/students/{student_id}/link-user",
        json={"user_id": str(user_id)},
    )


def test_link_user_to_student_and_audit(client, db):
    ids = seed_student_ids(db)
    user = make_user(db, email="member1@example.invalid")
    resp = link(client, db, str(ids["MOCK-2020-001"]), user.id)
    assert resp.status_code == 200, resp.text
    db.expire_all()
    assert db.get(User, user.id).student_id == ids["MOCK-2020-001"]
    row = db.query(AuditLog).filter_by(action="students.user_linked").one()
    assert row.details["university_student_id"] == "MOCK-2020-001"
    assert row.details["linked_user_email"] == "member1@example.invalid"


def test_link_user_conflicts_409(client, db):
    ids = seed_student_ids(db)
    user = make_user(db, email="member1@example.invalid")
    assert link(client, db, str(ids["MOCK-2020-001"]), user.id).status_code == 200
    # Same user to another student.
    resp = link(client, db, str(ids["MOCK-2021-002"]), user.id)
    assert resp.status_code == 409, resp.text
    # Another user to the already-linked student.
    other = make_user(db, email="member2@example.invalid")
    resp = link(client, db, str(ids["MOCK-2020-001"]), other.id)
    assert resp.status_code == 409, resp.text


def test_link_user_not_found_and_forbidden(client, db):
    import uuid

    ids = seed_student_ids(db)
    user = make_user(db, email="member1@example.invalid")
    # Unknown user.
    resp = link(client, db, str(ids["MOCK-2020-001"]), uuid.uuid4())
    assert resp.status_code == 404, resp.text
    # Unknown student.
    resp = link(client, db, str(uuid.uuid4()), user.id)
    assert resp.status_code == 404, resp.text
    # A Member may not link accounts.
    login_as(client, db, "member", "member@example.invalid")
    resp = client.post(
        f"/api/v1/students/{ids['MOCK-2020-001']}/link-user",
        json={"user_id": str(user.id)},
    )
    assert resp.status_code == 403


def test_get_my_profile_as_linked_member(client, db):
    ids = seed_student_ids(db)
    user = make_user(db, email="member1@example.invalid")
    assert link(client, db, str(ids["MOCK-2020-001"]), user.id).status_code == 200
    login_as(client, db, "member", "member1@example.invalid")
    resp = client.get("/api/v1/members/me")
    assert resp.status_code == 200, resp.text
    # Own data: the member sees their own phone and email.
    assert resp.json()["university_student_id"] == "MOCK-2020-001"
    assert resp.json()["phone"] == "+8801000000001"
    assert resp.json()["email"] == "mock-student-1@example.invalid"


def test_get_my_profile_unlinked_404_and_unauthenticated_401(client, db):
    login_as(client, db, "member", "member@example.invalid")
    assert client.get("/api/v1/members/me").status_code == 404
    client.cookies.clear()
    assert client.get("/api/v1/members/me").status_code == 401


def test_patch_my_profile_allowed_fields_and_audit(client, db):
    ids = seed_student_ids(db)
    user = make_user(db, email="member1@example.invalid")
    assert link(client, db, str(ids["MOCK-2021-002"]), user.id).status_code == 200
    login_as(client, db, "member", "member1@example.invalid")
    resp = client.patch(
        "/api/v1/members/me",
        json={
            "phone": "+8801000000999",
            "public_directory_consent": True,
            "profile_photo_consent": True,
        },
    )
    assert resp.status_code == 200, resp.text
    assert resp.json()["phone"] == "+8801000000999"
    assert resp.json()["public_directory_consent"] is True
    row = db.query(AuditLog).filter_by(action="members.profile_updated").one()
    changed = {c["field"]: c for c in row.details["changed"]}
    assert set(changed) == {
        "phone",
        "public_directory_consent",
        "profile_photo_consent",
    }
    assert changed["phone"]["old_value"] == "+8801000000002"
    assert changed["phone"]["new_value"] == "+8801000000999"
    assert changed["profile_photo_consent"]["old_value"] is False
    assert changed["profile_photo_consent"]["new_value"] is True


def test_patch_my_profile_forbidden_field_422_and_duplicate_email_409(client, db):
    ids = seed_student_ids(db)
    user = make_user(db, email="member1@example.invalid")
    assert link(client, db, str(ids["MOCK-2021-002"]), user.id).status_code == 200
    login_as(client, db, "member", "member1@example.invalid")
    # Verified fields are not editable by the member themself.
    resp = client.patch(
        "/api/v1/members/me", json={"district_id": str(ids["MOCK-2020-001"])}
    )
    assert resp.status_code == 422, resp.text
    resp = client.patch(
        "/api/v1/members/me",
        json={"university_student_id": "MOCK-2022-999"},
    )
    assert resp.status_code == 422, resp.text
    # Another student's email is a duplicate.
    resp = client.patch(
        "/api/v1/members/me",
        json={"email": "mock-student-1@example.invalid"},
    )
    assert resp.status_code == 409, resp.text


def test_my_profile_hidden_when_deactivated(client, db):
    ids = seed_student_ids(db)
    user = make_user(db, email="member1@example.invalid")
    assert link(client, db, str(ids["MOCK-2020-001"]), user.id).status_code == 200
    # Deactivate the student as Super Admin.
    login_as(client, db, "super_admin", "sa@example.invalid")
    assert client.delete(f"/api/v1/students/{ids['MOCK-2020-001']}").status_code == 200
    login_as(client, db, "member", "member1@example.invalid")
    assert client.get("/api/v1/members/me").status_code == 404
    assert (
        client.patch("/api/v1/members/me", json={"phone": "+8801000000000"}).status_code
        == 404
    )

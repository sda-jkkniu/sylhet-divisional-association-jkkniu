"""Tests for Phase 13 Step 2 — registration, attendance, export.

Runs against a throwaway PostgreSQL database
(``sda_test_event_registrations``), created and dropped by the
fixture — never the development database. Each test starts from
the seed's base state: 1 [MOCK] published event (2026-12-15,
slug ``mock-sample-orientation-event``) with 1 registration.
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

TEST_DB = "sda_test_event_registrations"
PASSWORD = "TestPass123"


@pytest.fixture(scope="module")
def engine():
    """Create the throwaway DB, create all tables, drop afterwards."""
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


def seed_students(db):
    return {s.university_student_id: s for s in db.query(Student).all()}


def link_student_to_member(client, db, student_id, email):
    """Link a student to a Member user (admin link endpoint)."""
    user = make_user_with_role(db, "member", email)
    resp = client.post(
        f"/api/v1/students/{student_id}/link-user",
        json={"user_id": str(user.id)},
    )
    assert resp.status_code == 200, resp.text
    return user


def make_published_event(client, **overrides):
    """Create an event and publish it; returns its slug."""
    data = {
        "title": "[MOCK] Test Event",
        "event_date": "2027-01-15T10:00:00Z",
        "end_time": "2027-01-15T13:00:00Z",
        "location": "[MOCK] Campus Hall",
        "max_participants": 2,
    }
    data.update(overrides)
    resp = client.post("/api/v1/events", json=data)
    assert resp.status_code == 201, resp.text
    slug = resp.json()["slug"]
    resp = client.patch(f"/api/v1/events/{slug}", json={"status": "published"})
    assert resp.status_code == 200, resp.text
    return slug


def test_self_register_cancel_and_reregister(client, db):
    login_as(client, db, "super_admin", "sa@example.invalid")
    slug = make_published_event(client)
    students = seed_students(db)
    link_student_to_member(
        client, db, students["MOCK-2020-001"].id, "member1@example.invalid"
    )
    # Self-register as the linked member.
    login_as(client, db, "member", "member1@example.invalid")
    resp = client.post(f"/api/v1/events/{slug}/register")
    assert resp.status_code == 201, resp.text
    reg_id = resp.json()["id"]
    assert resp.json()["status"] == "registered"
    # Duplicate -> 409.
    assert client.post(f"/api/v1/events/{slug}/register").status_code == 409
    # Cancel -> the seat frees up; re-register reuses the same row.
    resp = client.delete(f"/api/v1/events/{slug}/register")
    assert resp.status_code == 200, resp.text
    resp = client.post(f"/api/v1/events/{slug}/register")
    assert resp.status_code == 201, resp.text
    assert resp.json()["id"] == reg_id
    assert (
        db.query(AuditLog).filter_by(action="event_registrations.registered").count()
        == 2
    )
    assert (
        db.query(AuditLog).filter_by(action="event_registrations.cancelled").count()
        == 1
    )


def test_self_register_needs_linked_student(client, db):
    login_as(client, db, "super_admin", "sa@example.invalid")
    slug = make_published_event(client)
    # A member with no linked student record -> 404.
    login_as(client, db, "member", "unlinked@example.invalid")
    resp = client.post(f"/api/v1/events/{slug}/register")
    assert resp.status_code == 404, resp.text
    # Unauthenticated -> 401.
    client.cookies.clear()
    assert client.post(f"/api/v1/events/{slug}/register").status_code == 401


def test_registration_guards(client, db):
    login_as(client, db, "super_admin", "sa@example.invalid")
    students = seed_students(db)
    # Draft event -> 409.
    resp = client.post(
        "/api/v1/events",
        json={"title": "[MOCK] Draft Event", "event_date": "2027-02-01T10:00:00Z"},
    )
    draft_slug = resp.json()["slug"]
    resp = client.post(
        f"/api/v1/events/{draft_slug}/registrations",
        json={"student_id": str(students["MOCK-2020-001"].id)},
    )
    assert resp.status_code == 409, resp.text
    # Cancelled event -> 409.
    slug = make_published_event(client)
    client.patch(f"/api/v1/events/{slug}", json={"status": "cancelled"})
    resp = client.post(
        f"/api/v1/events/{slug}/registrations",
        json={"student_id": str(students["MOCK-2020-001"].id)},
    )
    assert resp.status_code == 409, resp.text
    # Registration closed -> 409.
    slug = make_published_event(client)
    client.patch(f"/api/v1/events/{slug}", json={"registration_open": False})
    resp = client.post(
        f"/api/v1/events/{slug}/registrations",
        json={"student_id": str(students["MOCK-2020-001"].id)},
    )
    assert resp.status_code == 409, resp.text
    # Past event -> 409.
    slug = make_published_event(
        client,
        title="[MOCK] Past Event",
        event_date="2026-01-01T10:00:00Z",
        end_time="2026-01-01T13:00:00Z",
    )
    resp = client.post(
        f"/api/v1/events/{slug}/registrations",
        json={"student_id": str(students["MOCK-2020-001"].id)},
    )
    assert resp.status_code == 409, resp.text
    # Full event (max 2) -> the third registration is 409.
    slug = make_published_event(client, max_participants=2)
    for sid in ("MOCK-2020-001", "MOCK-2021-002"):
        resp = client.post(
            f"/api/v1/events/{slug}/registrations",
            json={"student_id": str(students[sid].id)},
        )
        assert resp.status_code == 201, resp.text
    resp = client.post(
        f"/api/v1/events/{slug}/registrations",
        json={"student_id": str(students["MOCK-2019-003"].id)},
    )
    assert resp.status_code == 409, resp.text
    # Inactive student -> 409.
    client.delete(f"/api/v1/students/{students['MOCK-2019-003'].id}")
    slug = make_published_event(client)
    resp = client.post(
        f"/api/v1/events/{slug}/registrations",
        json={"student_id": str(students["MOCK-2019-003"].id)},
    )
    assert resp.status_code == 409, resp.text


def test_admin_register_and_attendance(client, db):
    login_as(client, db, "super_admin", "sa@example.invalid")
    slug = make_published_event(client)
    students = seed_students(db)
    # Admin registers a student; a Member may not.
    resp = client.post(
        f"/api/v1/events/{slug}/registrations",
        json={"student_id": str(students["MOCK-2020-001"].id)},
    )
    assert resp.status_code == 201, resp.text
    reg_id = resp.json()["id"]
    login_as(client, db, "member", "member1@example.invalid")
    assert (
        client.post(
            f"/api/v1/events/{slug}/registrations",
            json={"student_id": str(students["MOCK-2021-002"].id)},
        ).status_code
        == 403
    )
    # Mark attended (only from registered).
    login_as(client, db, "event_manager", "em@example.invalid")
    resp = client.patch(
        f"/api/v1/events/{slug}/registrations/{reg_id}",
        json={"status": "attended"},
    )
    assert resp.status_code == 200, resp.text
    assert resp.json()["status"] == "attended"
    # Again -> 409; a wrong target status -> 400.
    assert (
        client.patch(
            f"/api/v1/events/{slug}/registrations/{reg_id}",
            json={"status": "attended"},
        ).status_code
        == 409
    )
    assert (
        client.patch(
            f"/api/v1/events/{slug}/registrations/{reg_id}",
            json={"status": "cancelled"},
        ).status_code
        == 400
    )
    row = db.query(AuditLog).filter_by(action="event_registrations.attended").one()
    assert row.details["changed"][0]["old_value"] == "registered"
    assert row.details["changed"][0]["new_value"] == "attended"


def test_registration_list_privacy_and_export(client, db):
    login_as(client, db, "super_admin", "sa@example.invalid")
    slug = make_published_event(client)
    students = seed_students(db)
    for sid in ("MOCK-2020-001", "MOCK-2021-002"):
        client.post(
            f"/api/v1/events/{slug}/registrations",
            json={"student_id": str(students[sid].id)},
        )
    # Super Admin sees the full shape (phone visible).
    resp = client.get(f"/api/v1/events/{slug}/registrations")
    assert resp.json()["total"] == 2
    assert resp.json()["items"][0]["student"]["phone"] is not None
    resp = client.get(f"/api/v1/events/{slug}/registrations?status=registered")
    assert resp.json()["total"] == 2
    # Event Manager (events.view, not a sensitive role) sees basics.
    login_as(client, db, "event_manager", "em@example.invalid")
    resp = client.get(f"/api/v1/events/{slug}/registrations")
    assert "phone" not in resp.json()["items"][0]["student"]
    # CSV export: privileged columns for SA, basic for EM.
    login_as(client, db, "super_admin", "sa@example.invalid")
    resp = client.get(f"/api/v1/events/{slug}/registrations/export")
    assert resp.status_code == 200, resp.text
    assert "phone" in resp.text.splitlines()[0]
    assert "MOCK-2020-001" in resp.text
    login_as(client, db, "event_manager", "em@example.invalid")
    resp = client.get(f"/api/v1/events/{slug}/registrations/export")
    assert "phone" not in resp.text.splitlines()[0]
    assert "university_student_id" not in resp.text.splitlines()[0]
    assert "[MOCK] Test Student 1" in resp.text

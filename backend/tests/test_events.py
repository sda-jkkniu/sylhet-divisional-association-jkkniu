"""Tests for Phase 13 Step 1 — event CRUD & publishing lifecycle.

Runs against a throwaway PostgreSQL database (``sda_test_events``),
created and dropped by the fixture — never the development
database. Each test starts from the seed's base state: 1 [MOCK]
published event ("[MOCK] Sample Orientation Event",
2026-12-15 10:00 UTC, slug ``mock-sample-orientation-event``)
with 1 registration.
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
from app.db.models.content import (
    Event,
    EventRegistration,
    RegistrationStatus,
)
from app.db.models.identity import Student, User
from app.main import app
from scripts.seed import run_seed

TEST_DB = "sda_test_events"
PASSWORD = "TestPass123"


@pytest.fixture(scope="module")
def engine():
    """Create sda_test_events, create all tables, drop afterwards."""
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


def event_payload(**overrides):
    data = {
        "title": "[MOCK] Test Event",
        "title_bn": "[MOCK] পরীক্ষামূলক অনুষ্ঠান",
        "description": "[MOCK] A test event.",
        "description_bn": "[MOCK] একটি পরীক্ষামূলক অনুষ্ঠান।",
        "event_date": "2027-01-15T10:00:00Z",
        "end_time": "2027-01-15T13:00:00Z",
        "location": "[MOCK] Campus Hall",
        "max_participants": 50,
    }
    data.update(overrides)
    return data


def seed_event(db):
    return db.query(Event).filter_by(slug="mock-sample-orientation-event").one()


def create_event(client, **overrides):
    return client.post("/api/v1/events", json=event_payload(**overrides))


def test_create_event_auto_slug_and_audit(client, db):
    login_as(client, db, "event_manager", "em@example.invalid")
    resp = create_event(client)
    assert resp.status_code == 201, resp.text
    body = resp.json()
    assert body["slug"] == "mock-test-event"
    assert body["status"] == "draft"
    assert body["registrations_count"] == 0
    assert body["description_bn"] == "[MOCK] একটি পরীক্ষামূলক অনুষ্ঠান।"
    row = db.query(AuditLog).filter_by(action="events.created").one()
    assert row.details["slug"] == "mock-test-event"
    assert row.details["status"] == "draft"
    # The seed event got its slug from the seed (backfill path).
    assert seed_event(db).slug == "mock-sample-orientation-event"


def test_create_slug_rules_and_time_validation(client, db):
    login_as(client, db, "super_admin", "sa@example.invalid")
    resp = create_event(client, slug="annual-sports-day")
    assert resp.status_code == 201, resp.text
    assert resp.json()["slug"] == "annual-sports-day"
    # Duplicate slug -> 409.
    resp = create_event(client, title="Another Title", slug="annual-sports-day")
    assert resp.status_code == 409, resp.text
    # Invalid slug format -> 400.
    resp = create_event(client, slug="Bad Slug!")
    assert resp.status_code == 400, resp.text
    # end_time before event_date -> 400.
    resp = create_event(client, end_time="2027-01-15T09:00:00Z")
    assert resp.status_code == 400, resp.text
    # Same title twice -> the second slug is de-duplicated.
    resp = create_event(client)
    assert resp.json()["slug"] == "mock-test-event"
    resp = create_event(client)
    assert resp.json()["slug"] == "mock-test-event-2"


def test_list_filters_and_detail_by_slug(client, db):
    login_as(client, db, "president", "pr@example.invalid")
    resp = client.get("/api/v1/events")
    assert resp.json()["total"] == 1  # only the seed event
    resp = create_event(client)
    event_id = resp.json()["id"]
    resp = client.get("/api/v1/events?status=draft")
    assert resp.json()["total"] == 1
    resp = client.get("/api/v1/events?q=Orientation")
    assert resp.json()["total"] == 1
    resp = client.get("/api/v1/events?q=Test Event")
    assert resp.json()["total"] == 1
    # Detail by id and by slug return the same event.
    resp = client.get(f"/api/v1/events/{event_id}")
    assert resp.status_code == 200, resp.text
    resp = client.get("/api/v1/events/mock-test-event")
    assert resp.status_code == 200, resp.text
    assert resp.json()["id"] == event_id
    resp = client.get("/api/v1/events/no-such-event")
    assert resp.status_code == 404, resp.text


def test_status_lifecycle(client, db):
    login_as(client, db, "super_admin", "sa@example.invalid")
    resp = create_event(client)
    event_id = resp.json()["id"]
    # draft -> completed is illegal.
    resp = client.patch(f"/api/v1/events/{event_id}", json={"status": "completed"})
    assert resp.status_code == 409, resp.text
    # draft -> published -> ongoing -> completed works.
    for status in ("published", "ongoing", "completed"):
        resp = client.patch(f"/api/v1/events/{event_id}", json={"status": status})
        assert resp.status_code == 200, resp.text
        assert resp.json()["status"] == status
    # completed is terminal.
    resp = client.patch(f"/api/v1/events/{event_id}", json={"status": "cancelled"})
    assert resp.status_code == 409, resp.text
    # cancel works from draft.
    resp = create_event(client, title="[MOCK] Cancel Me")
    cancel_id = resp.json()["id"]
    resp = client.patch(f"/api/v1/events/{cancel_id}", json={"status": "cancelled"})
    assert resp.status_code == 200, resp.text
    row = (
        db.query(AuditLog)
        .filter_by(action="events.updated")
        .order_by(AuditLog.created_at.desc())
        .first()
    )
    changed = {c["field"]: c for c in row.details["changed"]}
    assert changed["status"]["old_value"] == "draft"
    assert changed["status"]["new_value"] == "cancelled"


def test_patch_guards(client, db):
    login_as(client, db, "super_admin", "sa@example.invalid")
    resp = create_event(client, max_participants=2)
    event_id = resp.json()["id"]
    # Title change never renames the slug.
    resp = client.patch(
        f"/api/v1/events/{event_id}",
        json={"title": "[MOCK] Renamed Event"},
    )
    assert resp.status_code == 200, resp.text
    assert resp.json()["slug"] == "mock-test-event"
    # Slug clash -> 409.
    resp = client.patch(
        f"/api/v1/events/{event_id}",
        json={"slug": "mock-sample-orientation-event"},
    )
    assert resp.status_code == 409, resp.text
    # end_time before event_date -> 400.
    resp = client.patch(
        f"/api/v1/events/{event_id}",
        json={"end_time": "2027-01-15T09:00:00Z"},
    )
    assert resp.status_code == 400, resp.text
    # max_participants below the active registration count -> 409.
    students = db.query(Student).all()
    for student in students[:2]:
        db.add(
            EventRegistration(
                event_id=event_id,
                student_id=student.id,
                status=RegistrationStatus.REGISTERED,
            )
        )
    db.commit()
    resp = client.patch(f"/api/v1/events/{event_id}", json={"max_participants": 1})
    assert resp.status_code == 409, resp.text


def test_delete_guards(client, db):
    login_as(client, db, "super_admin", "sa@example.invalid")
    seed = seed_event(db)  # published -> cannot delete
    resp = client.delete(f"/api/v1/events/{seed.id}")
    assert resp.status_code == 409, resp.text
    resp = create_event(client)
    draft_id = resp.json()["id"]
    # Draft with a registration -> cannot delete.
    db.add(
        EventRegistration(
            event_id=draft_id,
            student_id=db.query(Student).first().id,
            status=RegistrationStatus.REGISTERED,
        )
    )
    db.commit()
    resp = client.delete(f"/api/v1/events/{draft_id}")
    assert resp.status_code == 409, resp.text
    # Empty draft deletes.
    resp = create_event(client, title="[MOCK] Empty Draft")
    empty_id = resp.json()["id"]
    resp = client.delete(f"/api/v1/events/{empty_id}")
    assert resp.status_code == 200, resp.text
    assert resp.json()["deleted"] is True
    assert db.get(Event, empty_id) is None
    assert db.query(AuditLog).filter_by(action="events.deleted").count() == 1


def test_event_rbac(client, db):
    # Member has no events.view: 403 on read and write.
    login_as(client, db, "member", "member@example.invalid")
    assert client.get("/api/v1/events").status_code == 403
    assert create_event(client).status_code == 403
    # Unauthenticated.
    client.cookies.clear()
    assert client.get("/api/v1/events").status_code == 401
    # Event Manager can create and edit.
    login_as(client, db, "event_manager", "em@example.invalid")
    assert create_event(client).status_code == 201
    # Technical Team has events.view only: read OK, write 403.
    login_as(client, db, "technical_team", "tt@example.invalid")
    assert client.get("/api/v1/events").status_code == 200
    assert create_event(client).status_code == 403

"""Tests for Phase 13 Step 3 — RBAC, public sync & audit.

Runs against a throwaway PostgreSQL database
(``sda_test_event_sync``), created and dropped by the fixture —
never the development database. Each test starts from the
seed's base state: 1 [MOCK] published event (2026-12-15,
slug ``mock-sample-orientation-event``) with 1 registration
(Student 1, registered).
"""

import json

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
from app.db.models.content import EventRegistration
from app.db.models.identity import Student, User
from app.main import app
from scripts.seed import run_seed

TEST_DB = "sda_test_event_sync"
PASSWORD = "TestPass123"
# Roles that hold events.create / events.edit (per the seed matrix).
WRITE_ROLES = (
    "super_admin",
    "president",
    "general_secretary",
    "website_operations_coordinator",
    "event_manager",
)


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


def create_draft(client, title):
    resp = client.post(
        "/api/v1/events",
        json={"title": title, "event_date": "2027-01-15T10:00:00Z"},
    )
    assert resp.status_code == 201, resp.text
    return resp.json()


def publish(client, slug):
    resp = client.patch(f"/api/v1/events/{slug}", json={"status": "published"})
    assert resp.status_code == 200, resp.text


def test_event_write_rbac_matrix(client, db):
    # Every write role can create, edit and delete.
    for role in WRITE_ROLES:
        login_as(client, db, role, f"{role}@example.invalid")
        body = create_draft(client, f"[MOCK] {role} Event")
        slug = body["slug"]
        resp = client.patch(
            f"/api/v1/events/{slug}", json={"location": "[MOCK] New Hall"}
        )
        assert resp.status_code == 200, (role, resp.text)
        resp = client.delete(f"/api/v1/events/{slug}")
        assert resp.status_code == 200, (role, resp.text)
    # Member: 403 on every write endpoint. Technical Team has
    # events.view only: also 403 on writes. The draft they try
    # to edit/delete was created by the Super Admin first.
    login_as(client, db, "super_admin", "sa@example.invalid")
    draft = create_draft(client, "[MOCK] Denied Event")
    slug = draft["slug"]
    seed_reg = db.query(EventRegistration).one()
    for role in ("member", "technical_team"):
        login_as(client, db, role, f"{role}-deny@example.invalid")
        assert (
            client.post(
                "/api/v1/events",
                json={
                    "title": "[MOCK] Denied",
                    "event_date": "2027-01-15T10:00:00Z",
                },
            ).status_code
            == 403
        )
        assert (
            client.patch(f"/api/v1/events/{slug}", json={"location": "X"}).status_code
            == 403
        )
        assert client.delete(f"/api/v1/events/{slug}").status_code == 403
        assert (
            client.post(
                "/api/v1/events/mock-sample-orientation-event/registrations",
                json={"student_id": str(db.query(Student).first().id)},
            ).status_code
            == 403
        )
        assert (
            client.patch(
                "/api/v1/events/mock-sample-orientation-event"
                f"/registrations/{seed_reg.id}",
                json={"status": "attended"},
            ).status_code
            == 403
        )
    # Unauthenticated: 401 on every write endpoint.
    client.cookies.clear()
    assert (
        client.post(
            "/api/v1/events",
            json={"title": "X", "event_date": "2027-01-15T10:00:00Z"},
        ).status_code
        == 401
    )
    assert (
        client.patch(
            "/api/v1/events/mock-sample-orientation-event",
            json={"location": "X"},
        ).status_code
        == 401
    )
    assert (
        client.delete("/api/v1/events/mock-sample-orientation-event").status_code == 401
    )
    assert (
        client.post(
            "/api/v1/events/mock-sample-orientation-event/registrations",
            json={"student_id": str(db.query(Student).first().id)},
        ).status_code
        == 401
    )
    assert (
        client.patch(
            "/api/v1/events/mock-sample-orientation-event"
            f"/registrations/{seed_reg.id}",
            json={"status": "attended"},
        ).status_code
        == 401
    )


def test_public_event_sync_and_privacy(client, db):
    # The seed event is published with 1 registration: visible,
    # with a bare count and no participant personal information.
    resp = client.get("/api/v1/public/events")
    assert resp.status_code == 200
    assert resp.json()["total"] == 1
    item = resp.json()["items"][0]
    seed_event_id = item["id"]
    assert item["registrations_count"] == 1
    blob = json.dumps(resp.json())
    assert "Test Student 1" not in blob
    assert "MOCK-2020-001" not in blob
    assert "+880" not in blob
    assert "example.invalid" not in blob
    # Detail shows the same count.
    resp = client.get(f"/api/v1/public/events/{seed_event_id}")
    assert resp.status_code == 200
    assert resp.json()["registrations_count"] == 1
    # A draft event is hidden (list + detail 404); a cancelled
    # one too; a completed one is visible.
    login_as(client, db, "super_admin", "sa@example.invalid")
    draft = create_draft(client, "[MOCK] Draft Sync Event")
    resp = client.get("/api/v1/public/events")
    assert resp.json()["total"] == 1
    assert client.get(f"/api/v1/public/events/{draft['id']}").status_code == 404
    publish(client, draft["slug"])
    resp = client.get("/api/v1/public/events")
    assert resp.json()["total"] == 2
    client.patch(f"/api/v1/events/{draft['slug']}", json={"status": "completed"})
    assert client.get("/api/v1/public/events").json()["total"] == 2
    # Cancel a fresh published event (completed is terminal-locked).
    draft2 = create_draft(client, "[MOCK] Cancel Sync Event")
    publish(client, draft2["slug"])
    client.patch(f"/api/v1/events/{draft2['slug']}", json={"status": "cancelled"})
    assert client.get("/api/v1/public/events").json()["total"] == 2
    assert client.get(f"/api/v1/public/events/{draft2['id']}").status_code == 404
    # The count follows registration changes: attended still
    # counts, cancelled does not.
    seed_reg = db.query(EventRegistration).one()
    client.patch(
        "/api/v1/events/mock-sample-orientation-event" f"/registrations/{seed_reg.id}",
        json={"status": "attended"},
    )
    resp = client.get(f"/api/v1/public/events/{seed_event_id}")
    assert resp.json()["registrations_count"] == 1
    # An attended member cannot re-register (409); a second
    # member who cancels drops the count back to 1.
    student = db.query(Student).filter_by(university_student_id="MOCK-2020-001").one()
    user = make_user_with_role(db, "member", "member1@example.invalid")
    resp = client.post(
        f"/api/v1/students/{student.id}/link-user",
        json={"user_id": str(user.id)},
    )
    assert resp.status_code == 200, resp.text
    login_as(client, db, "member", "member1@example.invalid")
    assert (
        client.post("/api/v1/events/mock-sample-orientation-event/register").status_code
        == 409  # already attended
    )
    login_as(client, db, "super_admin", "sa@example.invalid")
    student2 = db.query(Student).filter_by(university_student_id="MOCK-2021-002").one()
    resp = client.post(
        "/api/v1/events/mock-sample-orientation-event/registrations",
        json={"student_id": str(student2.id)},
    )
    assert resp.status_code == 201, resp.text
    resp = client.get(f"/api/v1/public/events/{seed_event_id}")
    assert resp.json()["registrations_count"] == 2
    user2 = make_user_with_role(db, "member", "member2@example.invalid")
    resp = client.post(
        f"/api/v1/students/{student2.id}/link-user",
        json={"user_id": str(user2.id)},
    )
    assert resp.status_code == 200, resp.text
    login_as(client, db, "member", "member2@example.invalid")
    resp = client.delete("/api/v1/events/mock-sample-orientation-event/register")
    assert resp.status_code == 200, resp.text
    resp = client.get(f"/api/v1/public/events/{seed_event_id}")
    assert resp.json()["registrations_count"] == 1


def test_home_upcoming_events_sync(client, db):
    # The seed event (2026-12-15, published) is upcoming.
    resp = client.get("/api/v1/public/home")
    assert resp.status_code == 200
    titles = [e["title"] for e in resp.json()["events"]]
    assert "[MOCK] Sample Orientation Event" in titles
    # A new published event appears; a draft one does not.
    login_as(client, db, "super_admin", "sa@example.invalid")
    draft = create_draft(client, "[MOCK] Home Sync Event")
    resp = client.get("/api/v1/public/home")
    titles = [e["title"] for e in resp.json()["events"]]
    assert "[MOCK] Home Sync Event" not in titles
    publish(client, draft["slug"])
    resp = client.get("/api/v1/public/home")
    titles = [e["title"] for e in resp.json()["events"]]
    assert "[MOCK] Home Sync Event" in titles


def test_event_audit_trail(client, db):
    login_as(client, db, "super_admin", "sa@example.invalid")
    body = create_draft(client, "[MOCK] Audit Event")
    slug = body["slug"]
    row = db.query(AuditLog).filter_by(action="events.created").one()
    assert row.details["slug"] == slug
    assert row.details["status"] == "draft"
    # Publish: status old -> new.
    publish(client, slug)
    row = (
        db.query(AuditLog)
        .filter_by(action="events.updated")
        .order_by(AuditLog.created_at.desc())
        .first()
    )
    changed = {c["field"]: c for c in row.details["changed"]}
    assert changed["status"]["old_value"] == "draft"
    assert changed["status"]["new_value"] == "published"
    # Rename: title old -> new.
    client.patch(
        f"/api/v1/events/{slug}",
        json={"title": "[MOCK] Audit Event Renamed"},
    )
    row = (
        db.query(AuditLog)
        .filter_by(action="events.updated")
        .order_by(AuditLog.created_at.desc())
        .first()
    )
    changed = {c["field"]: c for c in row.details["changed"]}
    assert changed["title"]["old_value"] == "[MOCK] Audit Event"
    assert changed["title"]["new_value"] == "[MOCK] Audit Event Renamed"
    # Register + attend: both audited.
    student = db.query(Student).filter_by(university_student_id="MOCK-2021-002").one()
    resp = client.post(
        f"/api/v1/events/{slug}/registrations",
        json={"student_id": str(student.id)},
    )
    assert resp.status_code == 201, resp.text
    reg_id = resp.json()["id"]
    row = db.query(AuditLog).filter_by(action="event_registrations.registered").one()
    assert row.details["event_slug"] == slug
    assert row.details["university_student_id"] == "MOCK-2021-002"
    client.patch(
        f"/api/v1/events/{slug}/registrations/{reg_id}",
        json={"status": "attended"},
    )
    row = db.query(AuditLog).filter_by(action="event_registrations.attended").one()
    assert row.details["changed"][0]["old_value"] == "registered"
    assert row.details["changed"][0]["new_value"] == "attended"

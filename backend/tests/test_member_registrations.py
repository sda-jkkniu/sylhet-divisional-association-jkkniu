"""Tests for Phase 15 Step 2 — GET /members/me/registrations.

A Member has no ``events.*`` permission, so this endpoint is
their only way to see (and cancel) their own event
registrations. Runs against a throwaway PostgreSQL database
(``sda_test_member_regs``), created and dropped by the
fixture — never the development database. Each test starts
from the seed's base state: 3 [MOCK] students, 1 [MOCK]
event (2026-12-15, published) with Student 1 registered.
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
from app.db.models.identity import Student, User
from app.main import app
from scripts.seed import run_seed

TEST_DB = "sda_test_member_regs"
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


def make_member(db, student_code, email):
    """A Member user linked to one seed student."""
    student = db.query(Student).filter_by(university_student_id=student_code).one()
    user = User(
        email=email,
        password_hash=hash_password(PASSWORD),
        full_name="Test Member",
        student_id=student.id,
    )
    db.add(user)
    db.commit()
    role = db.query(Role).filter_by(name="member").one()
    db.add(UserRole(user_id=user.id, role_id=role.id))
    db.commit()
    return user


def login(client, email):
    resp = client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": PASSWORD},
    )
    assert resp.status_code == 200, resp.text


def test_my_registrations_lists_only_own(client, db):
    make_member(db, "MOCK-2020-001", "member1@example.invalid")
    login(client, "member1@example.invalid")
    resp = client.get("/api/v1/members/me/registrations")
    assert resp.status_code == 200, resp.text
    items = resp.json()["items"]
    assert len(items) == 1
    assert items[0]["status"] == "registered"
    assert items[0]["event"]["title"] == "[MOCK] Sample Orientation Event"
    assert items[0]["event"]["status"] == "published"
    # Another member sees only their own (empty) list.
    client.cookies.clear()
    make_member(db, "MOCK-2021-002", "member2@example.invalid")
    login(client, "member2@example.invalid")
    resp = client.get("/api/v1/members/me/registrations")
    assert resp.status_code == 200, resp.text
    assert resp.json()["items"] == []


def test_my_registrations_cancel_updates_list(client, db):
    make_member(db, "MOCK-2020-001", "member1@example.invalid")
    login(client, "member1@example.invalid")
    event_id = client.get("/api/v1/members/me/registrations").json()["items"][0][
        "event"
    ]["id"]
    resp = client.delete(f"/api/v1/events/{event_id}/register")
    assert resp.status_code == 200, resp.text
    items = client.get("/api/v1/members/me/registrations").json()["items"]
    assert len(items) == 1
    assert items[0]["status"] == "cancelled"


def test_my_registrations_requires_linked_account(client, db):
    # A staff user with no linked student gets 404, not an empty list.
    user = User(
        email="sa@example.invalid",
        password_hash=hash_password(PASSWORD),
        full_name="Super Admin",
    )
    db.add(user)
    db.commit()
    role = db.query(Role).filter_by(name="super_admin").one()
    db.add(UserRole(user_id=user.id, role_id=role.id))
    db.commit()
    login(client, "sa@example.invalid")
    assert client.get("/api/v1/members/me/registrations").status_code == 404
    client.cookies.clear()
    assert client.get("/api/v1/members/me/registrations").status_code == 401

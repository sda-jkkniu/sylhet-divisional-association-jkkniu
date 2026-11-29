"""Tests for Phase 15 Step 1 — admin overview + must_change_password.

Runs against a throwaway PostgreSQL database
(``sda_test_admin``), created and dropped by the fixture —
never the development database. Each test starts from the
seed's base state: 3 [MOCK] students (2 current, 1 alumnus),
2 [MOCK] memberships (1 pending, 1 rejected), 1 published
event (2026-12-15), 1 published notice, 1 published news
article, 1 published gallery album.
"""

from datetime import datetime, timezone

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
from app.db.models.membership import Membership, MembershipStatus
from app.main import app
from scripts.seed import run_seed

TEST_DB = "sda_test_admin"
PASSWORD = "TestPass123"
STAFF_ROLES = [
    "super_admin",
    "president",
    "general_secretary",
    "website_operations_coordinator",
    "student_data_manager",
    "content_editor",
    "event_manager",
    "technical_team",
]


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


def login_as(client, db, role_name, email=None):
    """Log in as a user with one role; cookies are kept by the client."""
    email = email or f"{role_name}@example.invalid"
    make_user_with_role(db, role_name, email)
    resp = client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": PASSWORD},
    )
    assert resp.status_code == 200, resp.text


def test_overview_counts_and_staff_gate(client, db):
    login_as(client, db, "super_admin")
    resp = client.get("/api/v1/admin/overview")
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["students"] == {"total": 3, "current": 2, "alumni": 1}
    assert body["memberships"] == {"pending": 1, "active": 0}
    assert body["events"] == {"upcoming": 1}
    assert body["content"] == {
        "notices_published": 1,
        "news_published": 1,
        "albums_published": 1,
    }
    assert isinstance(body["recent_activity"], list)
    # Every staff role may read the overview; Member may not.
    for role in STAFF_ROLES:
        login_as(client, db, role)
        assert client.get("/api/v1/admin/overview").status_code == 200, role
    login_as(client, db, "member")
    assert client.get("/api/v1/admin/overview").status_code == 403
    client.cookies.clear()
    assert client.get("/api/v1/admin/overview").status_code == 401


def test_login_and_me_carry_roles_permissions_and_flag(client, db):
    login_as(client, db, "super_admin")
    resp = client.get("/api/v1/auth/me")
    assert resp.status_code == 200, resp.text
    user = resp.json()["user"]
    assert user["roles"] == ["super_admin"]
    assert "students.view" in user["permissions"]
    assert "users.manage" in user["permissions"]
    assert user["must_change_password"] is False


def test_temp_password_flag_lifecycle_new_account(client, db):
    # A second pending membership (Student 2) so the test does not
    # depend on the seed's single pending one.
    student2 = db.query(Student).filter_by(university_student_id="MOCK-2021-002").one()
    membership = Membership(
        student_id=student2.id,
        status=MembershipStatus.PENDING,
        application_id="SDA-2026-9999",
        applied_at=datetime.now(timezone.utc),
    )
    db.add(membership)
    db.commit()
    login_as(client, db, "general_secretary")
    resp = client.post(f"/api/v1/memberships/{membership.id}/approve")
    assert resp.status_code == 200, resp.text
    temp_password = resp.json()["temporary_password"]
    assert temp_password
    # The new member logs in with the one-time password.
    client.cookies.clear()
    resp = client.post(
        "/api/v1/auth/login",
        json={
            "email": "mock-student-2@example.invalid",
            "password": temp_password,
        },
    )
    assert resp.status_code == 200, resp.text
    assert resp.json()["user"]["must_change_password"] is True
    assert resp.json()["user"]["roles"] == ["member"]
    # Changing the password clears the flag.
    resp = client.post(
        "/api/v1/auth/change-password",
        json={"current_password": temp_password, "new_password": "NewPass123"},
    )
    assert resp.status_code == 200, resp.text
    client.cookies.clear()
    resp = client.post(
        "/api/v1/auth/login",
        json={
            "email": "mock-student-2@example.invalid",
            "password": "NewPass123",
        },
    )
    assert resp.status_code == 200, resp.text
    assert resp.json()["user"]["must_change_password"] is False


def test_temp_password_works_for_reused_account(client, db):
    # Student 1 already has a login account (with its own password);
    # approving their pending membership must reset it to a working
    # one-time password instead of returning None.
    make_user(db, email="mock-student-1@example.invalid", password="OldPass123")
    membership = db.query(Membership).filter_by(status=MembershipStatus.PENDING).one()
    login_as(client, db, "general_secretary")
    resp = client.post(f"/api/v1/memberships/{membership.id}/approve")
    assert resp.status_code == 200, resp.text
    temp_password = resp.json()["temporary_password"]
    assert temp_password
    client.cookies.clear()
    assert (
        client.post(
            "/api/v1/auth/login",
            json={
                "email": "mock-student-1@example.invalid",
                "password": "OldPass123",
            },
        ).status_code
        == 401
    )
    resp = client.post(
        "/api/v1/auth/login",
        json={
            "email": "mock-student-1@example.invalid",
            "password": temp_password,
        },
    )
    assert resp.status_code == 200, resp.text
    assert resp.json()["user"]["must_change_password"] is True

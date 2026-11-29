"""Tests for Phase 15 Step 4 — admin governance endpoints.

Runs against a throwaway PostgreSQL database
(``sda_test_governance``), created and dropped by the fixture —
never the development database. Each test starts from the
seed's base state.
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
from app.db.models.contact import ContactMessage
from app.db.models.identity import User
from app.main import app
from scripts.seed import run_seed

TEST_DB = "sda_test_governance"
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
        "contact_messages",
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


def test_users_list_super_admin_only(client, db):
    member = make_user_with_role(db, "member", "plain-member@example.invalid")
    login_as(client, db, "super_admin")
    resp = client.get("/api/v1/admin/users")
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["total"] >= 2
    by_email = {row["email"]: row for row in body["items"]}
    assert by_email["plain-member@example.invalid"]["roles"] == ["member"]
    assert by_email["super_admin@example.invalid"]["roles"] == ["super_admin"]
    # General Secretary has no users.manage.
    login_as(client, db, "general_secretary")
    assert client.get("/api/v1/admin/users").status_code == 403
    login_as(client, db, "member")
    assert client.get("/api/v1/admin/users").status_code == 403
    client.cookies.clear()
    assert client.get("/api/v1/admin/users").status_code == 401
    assert member is not None


def test_roles_change_with_audit_and_self_protection(client, db):
    member = make_user_with_role(db, "member", "plain-member@example.invalid")
    login_as(client, db, "super_admin")
    resp = client.patch(
        f"/api/v1/admin/users/{member.id}/roles",
        json={"roles": ["content_editor"]},
    )
    assert resp.status_code == 200, resp.text
    assert resp.json()["roles"] == ["content_editor"]
    audit = (
        db.query(AuditLog)
        .filter_by(action="admin.roles_changed")
        .order_by(AuditLog.created_at.desc())
        .first()
    )
    assert audit is not None
    changed = audit.details["changed"][0]
    assert changed["field"] == "roles"
    assert changed["old_value"] == ["member"]
    assert changed["new_value"] == ["content_editor"]
    # Unknown role -> 400; empty list -> 422.
    assert (
        client.patch(
            f"/api/v1/admin/users/{member.id}/roles",
            json={"roles": ["not_a_role"]},
        ).status_code
        == 400
    )
    assert (
        client.patch(
            f"/api/v1/admin/users/{member.id}/roles", json={"roles": []}
        ).status_code
        == 422
    )
    # A Super Admin cannot remove their own Super Admin role.
    sa = db.query(User).filter_by(email="super_admin@example.invalid").one()
    resp = client.patch(
        f"/api/v1/admin/users/{sa.id}/roles", json={"roles": ["president"]}
    )
    assert resp.status_code == 400, resp.text
    assert "own Super Admin" in resp.json()["error"]["message"]
    # ... but adding another role to themselves is fine.
    resp = client.patch(
        f"/api/v1/admin/users/{sa.id}/roles",
        json={"roles": ["super_admin", "president"]},
    )
    assert resp.status_code == 200, resp.text
    assert resp.json()["roles"] == ["president", "super_admin"]
    # General Secretary has no roles.assign.
    login_as(client, db, "general_secretary")
    assert (
        client.patch(
            f"/api/v1/admin/users/{member.id}/roles",
            json={"roles": ["member"]},
        ).status_code
        == 403
    )


def test_audit_logs_filters_and_gate(client, db):
    # One roles change produces one admin.roles_changed row.
    member = make_user_with_role(db, "member", "plain-member@example.invalid")
    login_as(client, db, "super_admin")
    assert (
        client.patch(
            f"/api/v1/admin/users/{member.id}/roles",
            json={"roles": ["content_editor"]},
        ).status_code
        == 200
    )
    resp = client.get("/api/v1/admin/audit-logs?action=roles_changed")
    assert resp.status_code == 200, resp.text
    assert resp.json()["total"] == 1
    row = resp.json()["items"][0]
    assert row["action"] == "admin.roles_changed"
    assert row["resource_type"] == "users"
    assert row["details"]["changed"][0]["old_value"] == ["member"]
    resp = client.get("/api/v1/admin/audit-logs?resource_type=auth")
    assert resp.status_code == 200, resp.text
    assert resp.json()["total"] >= 1
    assert all(r["resource_type"] == "auth" for r in resp.json()["items"])
    # Technical Team may read the audit viewer; Member may not.
    login_as(client, db, "technical_team")
    assert client.get("/api/v1/admin/audit-logs").status_code == 200
    login_as(client, db, "member")
    assert client.get("/api/v1/admin/audit-logs").status_code == 403
    client.cookies.clear()
    assert client.get("/api/v1/admin/audit-logs").status_code == 401


def test_contact_messages_inbox_and_status_flow(client, db):
    # Anyone may submit through the public form, no login needed.
    resp = client.post(
        "/api/v1/public/contact",
        json={
            "name": "Test Visitor",
            "email": "visitor@example.invalid",
            "subject": "Question",
            "message": "How do I apply for membership?",
        },
    )
    assert resp.status_code == 201, resp.text
    assert resp.json()["received"] is True
    assert (
        client.post(
            "/api/v1/public/contact",
            json={"name": "X", "email": "not-an-email", "message": "Hi"},
        ).status_code
        == 422
    )
    # Super Admin and General Secretary read the inbox; Member cannot.
    login_as(client, db, "super_admin")
    resp = client.get("/api/v1/admin/contact-messages")
    assert resp.status_code == 200, resp.text
    assert resp.json()["total"] == 1
    message = resp.json()["items"][0]
    assert message["status"] == "unread"
    assert message["message"] == "How do I apply for membership?"
    login_as(client, db, "general_secretary")
    assert client.get("/api/v1/admin/contact-messages").status_code == 200
    login_as(client, db, "member")
    assert client.get("/api/v1/admin/contact-messages").status_code == 403
    # Mark read, then resolved — each step writes an audit row.
    login_as(client, db, "super_admin")
    resp = client.patch(
        f"/api/v1/admin/contact-messages/{message['id']}",
        json={"status": "read"},
    )
    assert resp.status_code == 200, resp.text
    assert resp.json()["status"] == "read"
    resp = client.patch(
        f"/api/v1/admin/contact-messages/{message['id']}",
        json={"status": "resolved"},
    )
    assert resp.json()["status"] == "resolved"
    audits = (
        db.query(AuditLog)
        .filter_by(action="admin.contact_message_updated")
        .order_by(AuditLog.created_at.asc())
        .all()
    )
    assert len(audits) == 2
    assert audits[0].details["changed"][0] == {
        "field": "status",
        "old_value": "unread",
        "new_value": "read",
    }
    assert audits[1].details["changed"][0]["new_value"] == "resolved"
    resp = client.get("/api/v1/admin/contact-messages?status=resolved")
    assert resp.json()["total"] == 1
    assert db.query(ContactMessage).filter_by(status="resolved").count() == 1

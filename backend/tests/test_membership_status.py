"""Tests for Phase 11 Step 3 — renewal, status and audit timeline.

Runs against a throwaway PostgreSQL database
(``sda_test_membership_status``), created and dropped by the
fixture — never the development database. Uploaded documents go
to a tmp dir.
"""

from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import NullPool

import app.db.models  # noqa: F401  (registers models with Base.metadata)
from app.api.v1 import memberships as memberships_module
from app.core.config import get_settings
from app.core.rate_limit import reset_rate_limits
from app.core.security import hash_password
from app.db.base import Base
from app.db.models.access import Role, UserRole
from app.db.models.audit import AuditLog
from app.db.models.identity import User
from app.db.models.membership import Membership
from app.main import app
from scripts.seed import run_seed

TEST_DB = "sda_test_membership_status"
PASSWORD = "TestPass123"
PDF_BYTES = b"%PDF-1.4 fake student id"
JPG_BYTES = b"\xff\xd8\xff fake address proof"


@pytest.fixture(scope="module")
def engine():
    """Create sda_test_membership_status, create tables, drop afterwards."""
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
def db(engine, tmp_path, monkeypatch):
    """Wipe and re-seed; point uploads at a tmp dir; reset rate limits."""
    monkeypatch.setattr(memberships_module, "UPLOADS_ROOT", tmp_path / "uploads")
    reset_rate_limits()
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


def apply(client, student_id, email):
    return client.post(
        "/api/v1/memberships/apply",
        data={
            "full_name": "[MOCK] Status Applicant",
            "department_code": "STAT",
            "session": "2022-23",
            "district_name": "Sylhet",
            "university_student_id": student_id,
            "email": email,
        },
        files={
            "student_id_document": ("id.pdf", PDF_BYTES, "application/pdf"),
            "address_proof_document": (
                "proof.jpg",
                JPG_BYTES,
                "image/jpeg",
            ),
        },
    )


def approve(client, db, membership_id):
    login_as(client, db, "student_data_manager", "sdm@example.invalid")
    resp = client.post(f"/api/v1/memberships/{membership_id}/approve")
    assert resp.status_code == 200, resp.text
    return resp.json()


def active_membership(client, db, student_id="MOCK-2022-600"):
    """Apply + approve, returning the membership id."""
    resp = apply(client, student_id, "status-one@example.invalid")
    assert resp.status_code == 201, resp.text
    return approve(client, db, resp.json()["id"])["id"]


def test_renew_active_extends_from_current_valid_until(client, db):
    membership_id = active_membership(client, db)
    before = db.get(Membership, membership_id)
    old_until = before.valid_until
    login_as(client, db, "student_data_manager", "sdm@example.invalid")
    resp = client.post(
        f"/api/v1/memberships/{membership_id}/renew",
        json={"note": "Annual renewal."},
    )
    assert resp.status_code == 200, resp.text
    new_until = datetime.fromisoformat(resp.json()["valid_until"])
    assert new_until == old_until + timedelta(days=365)
    assert resp.json()["status"] == "active"
    row = db.query(AuditLog).filter_by(action="memberships.renewed").one()
    changed = {c["field"]: c for c in row.details["changed"]}
    assert changed["status"]["old_value"] == "active"
    assert changed["valid_until"]["old_value"] == old_until.isoformat()
    assert changed["valid_until"]["new_value"] == new_until.isoformat()


def test_renew_expired_starts_fresh_term(client, db):
    membership_id = active_membership(client, db)
    # Push the term into the past, then let expire-overdue flip it.
    membership = db.get(Membership, membership_id)
    membership.valid_until = datetime.now(timezone.utc) - timedelta(days=1)
    db.commit()
    login_as(client, db, "student_data_manager", "sdm@example.invalid")
    resp = client.post("/api/v1/memberships/expire-overdue")
    assert resp.json()["expired_count"] == 1
    resp = client.post(f"/api/v1/memberships/{membership_id}/renew", json={})
    assert resp.status_code == 200, resp.text
    assert resp.json()["status"] == "active"
    new_until = datetime.fromisoformat(resp.json()["valid_until"])
    assert (new_until - datetime.now(timezone.utc)).days in (364, 365)


def test_renew_pending_409_and_expire_overdue_skips_future(client, db):
    resp = apply(client, "MOCK-2022-601", "status-two@example.invalid")
    assert resp.status_code == 201, resp.text
    pending_id = resp.json()["id"]
    login_as(client, db, "student_data_manager", "sdm@example.invalid")
    resp = client.post(f"/api/v1/memberships/{pending_id}/renew", json={})
    assert resp.status_code == 409, resp.text
    # An active membership with a future valid_until is not expired.
    active_id = active_membership(client, db, "MOCK-2022-602")
    resp = client.post("/api/v1/memberships/expire-overdue")
    assert resp.json()["expired_count"] == 0
    assert db.get(Membership, active_id).status.value == "active"


def test_suspend_and_reactivate_with_reasons(client, db):
    membership_id = active_membership(client, db)
    login_as(client, db, "student_data_manager", "sdm@example.invalid")
    resp = client.post(f"/api/v1/memberships/{membership_id}/suspend", json={})
    assert resp.status_code == 422  # reason is mandatory
    resp = client.post(
        f"/api/v1/memberships/{membership_id}/suspend",
        json={"reason": "Disciplinary review."},
    )
    assert resp.status_code == 200, resp.text
    assert resp.json()["status"] == "suspended"
    # A suspended membership cannot be renewed or suspended again.
    assert (
        client.post(f"/api/v1/memberships/{membership_id}/renew", json={}).status_code
        == 409
    )
    assert (
        client.post(
            f"/api/v1/memberships/{membership_id}/suspend",
            json={"reason": "Again."},
        ).status_code
        == 409
    )
    resp = client.post(
        f"/api/v1/memberships/{membership_id}/reactivate",
        json={"reason": "Review complete."},
    )
    assert resp.status_code == 200, resp.text
    assert resp.json()["status"] == "active"
    row = db.query(AuditLog).filter_by(action="memberships.reactivated").one()
    assert row.details["reason"] == "Review complete."
    assert row.details["changed"][0]["old_value"] == "suspended"


def test_history_timeline_and_audit_log(client, db):
    membership_id = active_membership(client, db)
    login_as(client, db, "general_secretary", "gs@example.invalid")
    client.post(
        f"/api/v1/memberships/{membership_id}/suspend",
        json={"reason": "Audit check."},
    )
    client.post(
        f"/api/v1/memberships/{membership_id}/reactivate",
        json={"reason": "Cleared."},
    )
    resp = client.get(f"/api/v1/memberships/{membership_id}/history")
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["current_status"] == "active"
    assert body["membership_number"] == "SDA-M-2026-0001"
    timeline = [h["new_status"] for h in body["history"]]
    assert timeline == ["pending", "active", "suspended", "active"]
    assert body["history"][2]["note"] == "Audit check."
    actions = [a["action"] for a in body["audit"]]
    assert actions == [
        "memberships.applied",
        "memberships.approved",
        "memberships.suspended",
        "memberships.reactivated",
    ]
    approved = body["audit"][1]
    assert approved["details"]["changed"][0] == {
        "field": "status",
        "old_value": "pending",
        "new_value": "active",
    }
    # A Member may not see the history.
    login_as(client, db, "member", "member@example.invalid")
    assert client.get(f"/api/v1/memberships/{membership_id}/history").status_code == 403


def test_expire_overdue_forbidden_for_president(client, db):
    membership_id = active_membership(client, db)
    membership = db.get(Membership, membership_id)
    membership.valid_until = datetime.now(timezone.utc) - timedelta(days=1)
    db.commit()
    login_as(client, db, "president", "pr@example.invalid")
    resp = client.post("/api/v1/memberships/expire-overdue")
    assert resp.status_code == 403
    assert db.get(Membership, membership_id).status.value == "active"

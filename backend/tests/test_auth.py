"""Tests for Phase 8 Step 1 (core auth).

Runs against a throwaway PostgreSQL database (``sda_test``), created
and dropped by the fixture — never the development database. The
dev database user needs CREATEDB for this (local dev only).
"""

from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session
from sqlalchemy.pool import NullPool

import app.db.models  # noqa: F401  (registers models with Base.metadata)
from app.core.config import get_settings
from app.core.rate_limit import reset_rate_limits
from app.core.security import hash_password, hash_token, verify_password
from app.db.base import Base
from app.db.models.access import Permission, Role, RolePermission, UserRole
from app.db.models.audit import AuditLog
from app.db.models.auth import PasswordResetToken, RefreshToken
from app.db.models.identity import User
from app.db.session import get_db
from app.main import app

TEST_DB = "sda_test"
PASSWORD = "Secret123"


@pytest.fixture(scope="module")
def engine():
    """Create sda_test, create all tables, drop everything afterwards."""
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
    """A fresh session per test; tables emptied before each test."""
    reset_rate_limits()
    session = Session(engine)
    # user_roles first — it references users.
    session.execute(text("DELETE FROM user_roles"))
    session.execute(text("DELETE FROM refresh_tokens"))
    session.execute(text("DELETE FROM password_reset_tokens"))
    session.execute(text("DELETE FROM audit_logs"))
    session.execute(text("DELETE FROM users"))
    session.commit()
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
    """Create a user with a bcrypt-hashed password."""
    user = User(
        email=email, password_hash=hash_password(password), full_name="Test User"
    )
    db.add(user)
    db.commit()
    return user


def login(client, email="test@example.invalid", password=PASSWORD):
    """Log in; returns the response (cookies land in the jar)."""
    return client.post(
        "/api/v1/auth/login", json={"email": email, "password": password}
    )


def test_password_hashing():
    first = hash_password(PASSWORD)
    second = hash_password(PASSWORD)
    assert first != second, "bcrypt must salt — same password, different hash"
    assert verify_password(PASSWORD, first)
    assert verify_password(PASSWORD, second)
    assert not verify_password("WrongPassword", first)
    assert not verify_password(PASSWORD, "not-a-hash")


def test_login_success_sets_cookies_and_me(client, db):
    make_user(db)
    response = login(client)
    assert response.status_code == 200, response.text
    assert response.json()["user"]["email"] == "test@example.invalid"
    assert "password_hash" not in response.text
    access = response.cookies.get("access_token")
    refresh = response.cookies.get("refresh_token")
    assert access and refresh
    assert response.cookies.get("refresh_token") is not None
    me = client.get("/api/v1/auth/me")
    assert me.status_code == 200, me.text
    assert me.json()["user"]["email"] == "test@example.invalid"
    # Audit row for the successful login.
    assert db.query(AuditLog).filter_by(action="auth.login_success").count() == 1


def test_me_with_bearer_header(client, db):
    make_user(db)
    token = login(client).cookies.get("access_token")
    fresh = TestClient(app)
    me = fresh.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert me.status_code == 200, me.text
    assert me.json()["user"]["email"] == "test@example.invalid"


def test_me_without_token_is_401(client):
    assert client.get("/api/v1/auth/me").status_code == 401


def test_login_wrong_password_401_and_audit(client, db):
    make_user(db)
    response = login(client, password="WrongPassword")
    assert response.status_code == 401, response.text
    assert response.json()["error"]["code"] == "unauthorized"
    assert db.query(AuditLog).filter_by(action="auth.login_failed").count() == 1


def test_login_unknown_email_is_401_without_revealing(client, db):
    make_user(db)
    response = login(client, email="nobody@example.invalid")
    assert response.status_code == 401
    assert "Invalid email or password" in response.text


def test_login_lockout_after_5_failures(client, db):
    user = make_user(db)
    for attempt in range(5):
        response = login(client, password="WrongPassword")
        assert response.status_code == 401, f"attempt {attempt + 1}: {response.text}"
    # 6th attempt — even with the right password — is locked out.
    locked = login(client)
    assert locked.status_code == 423, locked.text
    assert locked.json()["error"]["code"] == "account_locked"
    db.refresh(user)
    assert user.locked_until is not None
    assert user.failed_login_attempts == 5
    assert db.query(AuditLog).filter_by(action="auth.login_locked").count() == 1
    # After the lock expires, the right password works again.
    user.locked_until = datetime.now(timezone.utc) - timedelta(minutes=1)
    db.commit()
    assert login(client).status_code == 200


def test_refresh_rotates_and_reuse_is_detected(client, db):
    make_user(db)
    first_login = login(client)
    assert first_login.status_code == 200
    old_refresh = first_login.cookies.get("refresh_token")
    rotated = client.post("/api/v1/auth/refresh")
    assert rotated.status_code == 200, rotated.text
    new_refresh = rotated.cookies.get("refresh_token")
    assert new_refresh != old_refresh
    # Replaying the old (rotated) refresh token: reuse detection.
    # (Sent as an explicit Cookie header so the jar's newer token
    # does not override it.)
    reuse = client.post(
        "/api/v1/auth/refresh",
        headers={"Cookie": f"refresh_token={old_refresh}"},
    )
    assert reuse.status_code == 401, reuse.text
    assert "reuse" in reuse.text.lower()
    assert db.query(AuditLog).filter_by(action="auth.token_reuse_detected").count() == 1
    # The reuse revoked every token — even the fresh one is now dead.
    dead = client.post(
        "/api/v1/auth/refresh",
        headers={"Cookie": f"refresh_token={new_refresh}"},
    )
    assert dead.status_code == 401
    assert db.query(RefreshToken).filter_by(revoked_at=None).count() == 0


def test_refresh_with_expired_token_401(client, db):
    user = make_user(db)
    login(client)
    row = db.query(RefreshToken).filter_by(user_id=user.id).one()
    row.expires_at = datetime.now(timezone.utc) - timedelta(minutes=1)
    db.commit()
    assert client.post("/api/v1/auth/refresh").status_code == 401


def test_logout_revokes_refresh_and_clears_cookies(client, db):
    user = make_user(db)
    logged_in = login(client)
    assert logged_in.status_code == 200
    old_refresh = logged_in.cookies.get("refresh_token")
    response = client.post("/api/v1/auth/logout")
    assert response.status_code == 200, response.text
    assert response.cookies.get("access_token") in (None, "")
    assert db.query(AuditLog).filter_by(action="auth.logout").count() == 1
    assert db.query(RefreshToken).filter_by(revoked_at=None).count() == 0
    # The revoked refresh token no longer works.
    dead = client.post(
        "/api/v1/auth/refresh",
        headers={"Cookie": f"refresh_token={old_refresh}"},
    )
    assert dead.status_code == 401
    # The user row is untouched by logout.
    assert db.query(User).filter_by(id=user.id).one().is_active


def test_change_password(client, db):
    make_user(db)
    assert login(client).status_code == 200
    wrong = client.post(
        "/api/v1/auth/change-password",
        json={"current_password": "WrongPassword", "new_password": "NewSecret1"},
    )
    assert wrong.status_code == 401
    changed = client.post(
        "/api/v1/auth/change-password",
        json={"current_password": PASSWORD, "new_password": "NewSecret1"},
    )
    assert changed.status_code == 200, changed.text
    assert db.query(AuditLog).filter_by(action="auth.password_changed").count() == 1
    # All refresh tokens were revoked — a refresh now fails.
    assert client.post("/api/v1/auth/refresh").status_code == 401
    # Old password dead, new password works.
    assert login(client, password=PASSWORD).status_code == 401
    assert login(client, password="NewSecret1").status_code == 200


def test_change_password_rejects_short_password(client, db):
    make_user(db)
    assert login(client).status_code == 200
    response = client.post(
        "/api/v1/auth/change-password",
        json={"current_password": PASSWORD, "new_password": "short"},
    )
    assert response.status_code == 422


# ---------------------------------------------------------------------------
# Phase 8 Step 2 — RBAC + password reset
# ---------------------------------------------------------------------------


def make_user_with_role(db, role_name, email):
    """Seed roles/permissions, create a user, assign one role."""
    from scripts.seed import run_seed

    run_seed(db)
    user = make_user(db, email=email)
    role = db.query(Role).filter_by(name=role_name).one()
    db.add(UserRole(user_id=user.id, role_id=role.id))
    db.commit()
    return user


def test_rbac_member_can_view_students_but_not_memberships(client, db):
    make_user_with_role(db, "member", "member@example.invalid")
    assert login(client, email="member@example.invalid").status_code == 200
    # Member has students.view — the real list now answers 200 with
    # the basic (privacy-safe) shape.
    assert client.get("/api/v1/students").status_code == 200
    denied = client.get("/api/v1/memberships")
    assert denied.status_code == 403, denied.text
    assert denied.json()["error"]["code"] == "forbidden"
    assert client.get("/api/v1/committees").status_code == 403
    assert db.query(AuditLog).filter_by(action="auth.permission_denied").count() == 2


def test_rbac_president_matrix(client, db):
    make_user_with_role(db, "president", "president@example.invalid")
    assert login(client, email="president@example.invalid").status_code == 200
    assert client.get("/api/v1/students").status_code == 200
    # President has memberships.view — the real list now answers 200.
    assert client.get("/api/v1/memberships").status_code == 200
    # President has committees.view — the real list now answers 200.
    assert client.get("/api/v1/committees").status_code == 200


def test_rbac_user_without_roles_denied(client, db):
    make_user(db)
    assert login(client).status_code == 200
    assert client.get("/api/v1/students").status_code == 403


def test_rbac_unauthenticated_is_401(client):
    assert client.get("/api/v1/students").status_code == 401


def test_final_matrix_contact_messages_phase2(db):
    """Phase 2: contact_messages.view belongs to SA, GS, WOC only."""
    from scripts.seed import run_seed

    run_seed(db)

    def has(role_name, permission_name):
        return (
            db.query(RolePermission)
            .join(Role, Role.id == RolePermission.role_id)
            .join(Permission, Permission.id == RolePermission.permission_id)
            .filter(
                Role.name == role_name,
                Permission.name == permission_name,
            )
            .first()
            is not None
        )

    assert has("super_admin", "contact_messages.view")
    assert has("general_secretary", "contact_messages.view")
    assert has("website_operations_coordinator", "contact_messages.view")
    assert not has("president", "contact_messages.view")
    # 22 + 15 + 17 + 12 + 5 + 8 + 4 + 5 + 1 assignments.
    assert db.query(RolePermission).count() == 89


def test_forgot_password_and_reset_flow(client, db):
    make_user(db)
    logged_in = login(client)
    assert logged_in.status_code == 200
    old_refresh = logged_in.cookies.get("refresh_token")
    forgot = client.post(
        "/api/v1/auth/forgot-password", json={"email": "test@example.invalid"}
    )
    assert forgot.status_code == 200, forgot.text
    token = forgot.json().get("reset_token")
    assert token, "dev environment must return the reset token"
    # The token is stored hashed, never in plain text.
    row = db.query(PasswordResetToken).one()
    assert row.token_hash == hash_token(token)
    assert row.token_hash != token
    assert row.used_at is None
    reset = client.post(
        "/api/v1/auth/reset-password",
        json={"token": token, "new_password": "ResetPass1"},
    )
    assert reset.status_code == 200, reset.text
    assert db.query(AuditLog).filter_by(action="auth.password_reset").count() == 1
    # Old password dead, new password works.
    assert login(client, password=PASSWORD).status_code == 401
    assert login(client, password="ResetPass1").status_code == 200
    # The pre-reset refresh token was revoked by the reset.
    dead = client.post(
        "/api/v1/auth/refresh",
        headers={"Cookie": f"refresh_token={old_refresh}"},
    )
    assert dead.status_code == 401


def test_reset_token_single_use(client, db):
    make_user(db)
    token = client.post(
        "/api/v1/auth/forgot-password", json={"email": "test@example.invalid"}
    ).json()["reset_token"]
    first = client.post(
        "/api/v1/auth/reset-password",
        json={"token": token, "new_password": "ResetPass1"},
    )
    assert first.status_code == 200, first.text
    again = client.post(
        "/api/v1/auth/reset-password",
        json={"token": token, "new_password": "ResetPass2"},
    )
    assert again.status_code == 400
    assert "Invalid or expired" in again.text


def test_reset_token_expired(client, db):
    make_user(db)
    token = client.post(
        "/api/v1/auth/forgot-password", json={"email": "test@example.invalid"}
    ).json()["reset_token"]
    row = db.query(PasswordResetToken).one()
    row.expires_at = datetime.now(timezone.utc) - timedelta(minutes=1)
    db.commit()
    response = client.post(
        "/api/v1/auth/reset-password",
        json={"token": token, "new_password": "ResetPass1"},
    )
    assert response.status_code == 400


def test_reset_unknown_token_400(client, db):
    make_user(db)
    response = client.post(
        "/api/v1/auth/reset-password",
        json={"token": "a" * 64, "new_password": "ResetPass1"},
    )
    assert response.status_code == 400


def test_forgot_password_unknown_email_still_200(client, db):
    response = client.post(
        "/api/v1/auth/forgot-password", json={"email": "nobody@example.invalid"}
    )
    assert response.status_code == 200
    assert "reset_token" not in response.json()


def test_forgot_password_sends_reset_email(client, db, monkeypatch):
    """Phase 17 Step 1 — forgot-password emails the reset link."""
    from app.api.v1 import auth as auth_module

    make_user(db)
    calls = []
    monkeypatch.setattr(
        auth_module,
        "send_email",
        lambda to, subject, html: calls.append((to, subject, html)) or True,
    )
    resp = client.post(
        "/api/v1/auth/forgot-password", json={"email": "test@example.invalid"}
    )
    assert resp.status_code == 200, resp.text
    assert len(calls) == 1
    assert calls[0][0] == "test@example.invalid"
    assert "/reset-password?token=" in calls[0][2]
    assert "reset_token" in resp.json()


# ---------------------------------------------------------------------------
# Batch 1 — forced password change, rate limits
# ---------------------------------------------------------------------------


def test_must_change_password_blocks_protected_endpoints(client, db):
    """A user with must_change_password=true may only call /auth/me
    and /auth/change-password; other protected endpoints get 403
    with the password_change_required code."""
    user = make_user_with_role(db, "member", "member@example.invalid")
    user.must_change_password = True
    db.commit()
    assert login(client, email="member@example.invalid").status_code == 200
    me = client.get("/api/v1/auth/me")
    assert me.status_code == 200, me.text
    assert me.json()["user"]["must_change_password"] is True
    blocked = client.get("/api/v1/students")
    assert blocked.status_code == 403, blocked.text
    assert blocked.json()["error"]["code"] == "password_change_required"
    changed = client.post(
        "/api/v1/auth/change-password",
        json={"current_password": PASSWORD, "new_password": "NewSecret1"},
    )
    assert changed.status_code == 200, changed.text
    assert client.get("/api/v1/students").status_code == 200


def test_login_rate_limit(client, db, monkeypatch):
    """Too many login attempts from one IP get a 429."""
    from app.api.v1 import auth as auth_module

    monkeypatch.setattr(auth_module, "LOGIN_IP_RATE_LIMIT", 3)
    make_user(db)
    for _ in range(3):
        assert login(client, password="WrongPassword").status_code == 401
    limited = login(client)
    assert limited.status_code == 429, limited.text
    assert limited.json()["error"]["code"] == "too_many_requests"


def test_forgot_password_rate_limit(client, db, monkeypatch):
    """Repeated forgot-password requests for one email get a 429 —
    and no further reset email is sent."""
    from app.api.v1 import auth as auth_module

    monkeypatch.setattr(auth_module, "FORGOT_PASSWORD_EMAIL_RATE_LIMIT", 2)
    make_user(db)
    calls = []
    monkeypatch.setattr(
        auth_module,
        "send_email",
        lambda to, subject, html: calls.append((to, subject, html)) or True,
    )
    for _ in range(2):
        resp = client.post(
            "/api/v1/auth/forgot-password", json={"email": "test@example.invalid"}
        )
        assert resp.status_code == 200, resp.text
    limited = client.post(
        "/api/v1/auth/forgot-password", json={"email": "test@example.invalid"}
    )
    assert limited.status_code == 429, limited.text
    assert limited.json()["error"]["code"] == "too_many_requests"
    assert len(calls) == 2


def test_reset_password_rate_limit(client, db, monkeypatch):
    """Too many reset-password submissions from one IP get a 429."""
    from app.api.v1 import auth as auth_module

    monkeypatch.setattr(auth_module, "RESET_PASSWORD_IP_RATE_LIMIT", 2)
    for _ in range(2):
        resp = client.post(
            "/api/v1/auth/reset-password",
            json={"token": "a" * 64, "new_password": "ResetPass1"},
        )
        assert resp.status_code == 400, resp.text
    limited = client.post(
        "/api/v1/auth/reset-password",
        json={"token": "a" * 64, "new_password": "ResetPass1"},
    )
    assert limited.status_code == 429, limited.text
    assert limited.json()["error"]["code"] == "too_many_requests"


def test_forgot_password_production_hides_reset_token(client, db, monkeypatch):
    """In production the reset token is never in the response."""
    from app.api.v1 import auth as auth_module

    make_user(db)
    monkeypatch.setattr(auth_module.settings, "environment", "production")
    resp = client.post(
        "/api/v1/auth/forgot-password", json={"email": "test@example.invalid"}
    )
    assert resp.status_code == 200, resp.text
    assert "reset_token" not in resp.json()

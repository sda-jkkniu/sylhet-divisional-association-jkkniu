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

import app.db.models  # noqa: F401  (registers models with Base.metadata)
from app.core.config import get_settings
from app.core.security import hash_password, verify_password
from app.db.base import Base
from app.db.models.audit import AuditLog
from app.db.models.auth import RefreshToken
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
    test_engine = create_engine(f"{base_url}/{TEST_DB}")
    Base.metadata.create_all(test_engine)
    yield test_engine
    test_engine.dispose()
    with admin.connect() as conn:
        conn.execute(text(f'DROP DATABASE IF EXISTS "{TEST_DB}"'))
    admin.dispose()


@pytest.fixture()
def db(engine):
    """A fresh session per test; tables emptied before each test."""
    session = Session(engine)
    session.execute(text("DELETE FROM refresh_tokens"))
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

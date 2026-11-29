"""Tests for Phase 12 Step 1 — committee CRUD & term lifecycle.

Runs against a throwaway PostgreSQL database (``sda_test_committees``),
created and dropped by the fixture — never the development database.
Each test starts from the seed's base state (1 [MOCK] Executive
committee, current, with 3 positions and 3 members).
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
from app.db.models.committee import Committee
from app.db.models.identity import User
from app.main import app
from scripts.seed import run_seed

TEST_DB = "sda_test_committees"
PASSWORD = "TestPass123"


@pytest.fixture(scope="module")
def engine():
    """Create sda_test_committees, create all tables, drop afterwards."""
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


def committee_payload(**overrides):
    data = {
        "name": "[MOCK] Executive Committee 2026-27",
        "committee_type": "executive",
        "term_start": "2026-10-21",
        "term_end": "2027-12-31",
        "is_current": False,
    }
    data.update(overrides)
    return data


def seed_committee_id(db):
    return db.query(Committee).one().id


def test_create_committee_and_list_filters(client, db):
    login_as(client, db, "super_admin", "sa@example.invalid")
    resp = client.post("/api/v1/committees", json=committee_payload())
    assert resp.status_code == 201, resp.text
    assert resp.json()["committee_type"] == "executive"
    assert resp.json()["is_current"] is False
    resp = client.get("/api/v1/committees?committee_type=executive")
    assert resp.json()["total"] == 2
    resp = client.get("/api/v1/committees?is_current=true")
    assert resp.json()["total"] == 1  # only the seed committee
    resp = client.get("/api/v1/committees?q=2026-27")
    assert resp.json()["total"] == 1


def test_term_end_before_start_400(client, db):
    login_as(client, db, "super_admin", "sa@example.invalid")
    resp = client.post(
        "/api/v1/committees",
        json=committee_payload(term_start="2027-01-01", term_end="2026-01-01"),
    )
    assert resp.status_code == 400, resp.text


def test_per_type_current_rule(client, db):
    login_as(client, db, "super_admin", "sa@example.invalid")
    seed_id = seed_committee_id(db)
    # A new current Executive archives the seed Executive...
    resp = client.post(
        "/api/v1/committees",
        json=committee_payload(is_current=True),
    )
    assert resp.status_code == 201, resp.text
    new_exec_id = resp.json()["id"]
    db.expire_all()
    assert db.get(Committee, seed_id).is_current is False
    assert db.get(Committee, new_exec_id).is_current is True
    # ...but a current Advisory coexists with it untouched.
    resp = client.post(
        "/api/v1/committees",
        json=committee_payload(
            name="[MOCK] Advisory Council 2026-27",
            committee_type="advisory",
            is_current=True,
        ),
    )
    assert resp.status_code == 201, resp.text
    db.expire_all()
    assert db.get(Committee, new_exec_id).is_current is True
    assert db.get(Committee, resp.json()["id"]).is_current is True
    # The archive was audited.
    assert (
        db.query(AuditLog).filter_by(action="committees.current_changed").count() == 1
    )


def test_patch_current_archives_same_type_only(client, db):
    login_as(client, db, "president", "pr@example.invalid")
    seed_id = seed_committee_id(db)
    # Create a past executive and a current advisory.
    resp = client.post("/api/v1/committees", json=committee_payload())
    past_exec_id = resp.json()["id"]
    resp = client.post(
        "/api/v1/committees",
        json=committee_payload(
            name="[MOCK] Advisory Council 2026-27",
            committee_type="advisory",
            is_current=True,
        ),
    )
    advisory_id = resp.json()["id"]
    # Make the past executive current: seed executive archives,
    # advisory stays current.
    resp = client.patch(f"/api/v1/committees/{past_exec_id}", json={"is_current": True})
    assert resp.status_code == 200, resp.text
    db.expire_all()
    assert db.get(Committee, seed_id).is_current is False
    assert db.get(Committee, past_exec_id).is_current is True
    assert db.get(Committee, advisory_id).is_current is True
    row = db.query(AuditLog).filter_by(action="committees.updated").one()
    changed = {c["field"]: c for c in row.details["changed"]}
    assert changed["is_current"]["old_value"] is False
    assert changed["is_current"]["new_value"] is True
    assert len(row.details["archived_previous"]) == 1


def test_patch_term_validation_and_detail_privacy(client, db):
    login_as(client, db, "super_admin", "sa@example.invalid")
    seed_id = seed_committee_id(db)
    resp = client.patch(
        f"/api/v1/committees/{seed_id}",
        json={"term_end": "2025-01-01"},
    )
    assert resp.status_code == 400, resp.text
    # Detail as Super Admin: full member records (phone visible).
    resp = client.get(f"/api/v1/committees/{seed_id}")
    assert resp.status_code == 200, resp.text
    assert len(resp.json()["positions"]) == 3
    assert len(resp.json()["members"]) == 3
    assert resp.json()["members"][0]["student"]["phone"] is not None
    # Detail as President: also privileged, full shape.
    login_as(client, db, "president", "pr@example.invalid")
    resp = client.get(f"/api/v1/committees/{seed_id}")
    assert resp.json()["members"][0]["student"]["phone"] is not None


def test_delete_guards(client, db):
    login_as(client, db, "super_admin", "sa@example.invalid")
    seed_id = seed_committee_id(db)
    # Current committee: 409.
    resp = client.delete(f"/api/v1/committees/{seed_id}")
    assert resp.status_code == 409, resp.text
    # Committee with positions/members (after un-currenting it): 409.
    client.patch(f"/api/v1/committees/{seed_id}", json={"is_current": False})
    resp = client.delete(f"/api/v1/committees/{seed_id}")
    assert resp.status_code == 409, resp.text
    # Empty past committee: deletes.
    resp = client.post("/api/v1/committees", json=committee_payload())
    empty_id = resp.json()["id"]
    resp = client.delete(f"/api/v1/committees/{empty_id}")
    assert resp.status_code == 200, resp.text
    assert resp.json()["deleted"] is True
    assert db.get(Committee, empty_id) is None
    assert db.query(AuditLog).filter_by(action="committees.deleted").count() == 1


def test_committee_rbac(client, db):
    # A Member has neither committees.view nor committees.manage.
    login_as(client, db, "member", "member@example.invalid")
    assert client.get("/api/v1/committees").status_code == 403
    assert (
        client.post("/api/v1/committees", json=committee_payload()).status_code == 403
    )
    # Unauthenticated.
    client.cookies.clear()
    assert client.get("/api/v1/committees").status_code == 401
    # President can manage.
    login_as(client, db, "president", "pr@example.invalid")
    assert (
        client.post("/api/v1/committees", json=committee_payload()).status_code == 201
    )

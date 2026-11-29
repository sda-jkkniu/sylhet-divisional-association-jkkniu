"""Tests for Phase 12 Step 3 — RBAC matrix, public sync, audit.

Runs against a throwaway PostgreSQL database
(``sda_test_committee_sync``), created and dropped by the
fixture — never the development database. Each test starts from
the seed's base state: 1 [MOCK] Executive committee (term
2025-10-21 -> 2026-12-31, current) with positions President /
General Secretary / Treasurer (max_members 1 each) held by the
3 mock students. Consent: Student 1 True/False, Student 2
False/False, Alumnus 1 True/True.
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
from app.db.models.committee import (
    Committee,
    CommitteeMember,
    CommitteePosition,
)
from app.db.models.identity import Student, User
from app.main import app
from scripts.seed import run_seed

TEST_DB = "sda_test_committee_sync"
PASSWORD = "TestPass123"


@pytest.fixture(scope="module")
def engine():
    """Create sda_test_committee_sync, create tables, drop afterwards."""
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


def seed_committee(db):
    return db.query(Committee).one()


def seed_positions(db):
    return {p.title: p for p in db.query(CommitteePosition).all()}


def seed_members(db):
    return {m.student_id: m for m in db.query(CommitteeMember).all()}


def seed_students(db):
    return {s.university_student_id: s for s in db.query(Student).all()}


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


def write_urls(db):
    """(method, url, json) for every committee write endpoint."""
    committee = seed_committee(db)
    positions = seed_positions(db)
    members = seed_members(db)
    students = seed_students(db)
    cid = str(committee.id)
    president = positions["President"]
    member = members[students["MOCK-2020-001"].id]
    return [
        ("post", "/api/v1/committees", committee_payload()),
        (
            "patch",
            f"/api/v1/committees/{cid}",
            {"name": "[MOCK] Renamed"},
        ),
        ("delete", f"/api/v1/committees/{cid}", None),
        (
            "post",
            f"/api/v1/committees/{cid}/positions",
            {"title": "Vice President"},
        ),
        (
            "patch",
            f"/api/v1/committees/{cid}/positions/{president.id}",
            {"title": "Vice President"},
        ),
        (
            "delete",
            f"/api/v1/committees/{cid}/positions/{president.id}",
            None,
        ),
        (
            "post",
            f"/api/v1/committees/{cid}/members",
            {
                "student_id": str(students["MOCK-2019-003"].id),
                "position_id": str(president.id),
            },
        ),
        (
            "patch",
            f"/api/v1/committees/{cid}/members/{member.id}",
            {"position_id": str(president.id)},
        ),
        (
            "delete",
            f"/api/v1/committees/{cid}/members/{member.id}",
            None,
        ),
    ]


def test_committee_write_rbac_matrix(client, db):
    """Every write endpoint: Member 403, unauthenticated 401,
    SA/PR/GS allowed (201/200, or 409 for a guarded action)."""
    urls = write_urls(db)
    login_as(client, db, "member", "member@example.invalid")
    for method, url, payload in urls:
        if payload is None:
            resp = getattr(client, method)(url)
        else:
            resp = getattr(client, method)(url, json=payload)
        assert resp.status_code == 403, (method, url, resp.text)
    client.cookies.clear()
    for method, url, payload in urls:
        if payload is None:
            resp = getattr(client, method)(url)
        else:
            resp = getattr(client, method)(url, json=payload)
        assert resp.status_code == 401, (method, url, resp.text)
    for role in ("super_admin", "president", "general_secretary"):
        login_as(client, db, role, f"{role}@example.invalid")
        for method, url, payload in urls:
            if payload is None:
                resp = getattr(client, method)(url)
            else:
                resp = getattr(client, method)(url, json=payload)
            # Allowed roles never get 401/403; guarded actions may
            # answer 409 (e.g. deleting a non-empty committee).
            assert resp.status_code not in (401, 403), (
                role,
                method,
                url,
                resp.text,
            )


def test_public_committees_sync_and_consent(client, db):
    """New committee/position/member appear in public; members
    without directory consent or deactivated stay hidden."""
    login_as(client, db, "super_admin", "sa@example.invalid")
    # Seed public state: only consenting, active students visible.
    resp = client.get("/api/v1/public/committees")
    assert resp.status_code == 200, resp.text
    assert resp.json()["total"] == 1
    committee = resp.json()["items"][0]
    assert committee["committee_type"] == "executive"
    assert committee["is_current"] is True
    visible = [m["full_name"] for p in committee["positions"] for m in p["members"]]
    assert "[MOCK] Test Student 1" in visible
    assert "[MOCK] Test Alumnus 1" in visible
    assert "[MOCK] Test Student 2" not in visible  # consent False
    # Create a new advisory committee with a position, then add a
    # member who has NOT consented: they must stay hidden.
    resp = client.post(
        "/api/v1/committees",
        json=committee_payload(
            name="[MOCK] Advisory Council 2026-27",
            committee_type="advisory",
            is_current=True,
        ),
    )
    assert resp.status_code == 201, resp.text
    advisory_id = resp.json()["id"]
    resp = client.post(
        f"/api/v1/committees/{advisory_id}/positions",
        json={"title": "Advisor", "max_members": 5, "sort_order": 1},
    )
    advisor_id = resp.json()["id"]
    students = seed_students(db)
    resp = client.post(
        f"/api/v1/committees/{advisory_id}/members",
        json={
            "student_id": str(students["MOCK-2021-002"].id),
            "position_id": advisor_id,
        },
    )
    assert resp.status_code == 201, resp.text
    resp = client.get(f"/api/v1/public/committees/{advisory_id}")
    assert resp.status_code == 200, resp.text
    assert resp.json()["committee_type"] == "advisory"
    assert resp.json()["is_current"] is True
    assert resp.json()["positions"][0]["members"] == []
    # Now give that student consent: they appear on the public page.
    resp = client.patch(
        f"/api/v1/students/{students['MOCK-2021-002'].id}",
        json={"public_directory_consent": True},
    )
    assert resp.status_code == 200, resp.text
    resp = client.get(f"/api/v1/public/committees/{advisory_id}")
    names = [m["full_name"] for p in resp.json()["positions"] for m in p["members"]]
    assert "[MOCK] Test Student 2" in names
    # Deactivate the student: they vanish from the public page again.
    resp = client.delete(f"/api/v1/students/{students['MOCK-2021-002'].id}")
    assert resp.status_code == 200, resp.text
    resp = client.get(f"/api/v1/public/committees/{advisory_id}")
    assert resp.json()["positions"][0]["members"] == []


def test_home_current_committee_prefers_executive(client, db):
    """With a current Executive AND a current Advisory, the
    homepage shows the Executive committee."""
    login_as(client, db, "super_admin", "sa@example.invalid")
    seed = seed_committee(db)
    resp = client.get("/api/v1/public/home")
    assert resp.json()["current_committee"]["id"] == str(seed.id)
    resp = client.post(
        "/api/v1/committees",
        json=committee_payload(
            name="[MOCK] Advisory Council 2026-27",
            committee_type="advisory",
            is_current=True,
        ),
    )
    assert resp.status_code == 201, resp.text
    # The seed executive is still current; home must show it.
    resp = client.get("/api/v1/public/home")
    assert resp.json()["current_committee"]["id"] == str(seed.id)
    assert resp.json()["current_committee"]["committee_type"] == "executive"
    # A new current executive replaces it on the homepage.
    resp = client.post(
        "/api/v1/committees",
        json=committee_payload(is_current=True),
    )
    new_exec_id = resp.json()["id"]
    resp = client.get("/api/v1/public/home")
    assert resp.json()["current_committee"]["id"] == new_exec_id
    # The public list shows both currents, current first.
    resp = client.get("/api/v1/public/committees")
    assert resp.json()["total"] == 3
    currents = [c for c in resp.json()["items"] if c["is_current"]]
    assert len(currents) == 2


def test_committee_audit_trail(client, db):
    """Create + rename + is_current switch leave a complete
    field-level audit trail (old -> new)."""
    login_as(client, db, "super_admin", "sa@example.invalid")
    seed = seed_committee(db)
    resp = client.post(
        "/api/v1/committees",
        json=committee_payload(is_current=True),
    )
    assert resp.status_code == 201, resp.text
    new_id = resp.json()["id"]
    resp = client.patch(
        f"/api/v1/committees/{new_id}",
        json={"name": "[MOCK] Executive Committee 2026-27 (Revised)"},
    )
    assert resp.status_code == 200, resp.text
    created = db.query(AuditLog).filter_by(action="committees.created").one()
    assert created.details["committee_type"] == "executive"
    assert created.details["archived_previous"] == [str(seed.id)]
    switched = db.query(AuditLog).filter_by(action="committees.current_changed").one()
    assert switched.details["changed"][0] == {
        "field": "is_current",
        "old_value": True,
        "new_value": False,
    }
    updated = db.query(AuditLog).filter_by(action="committees.updated").one()
    changed = {c["field"]: c for c in updated.details["changed"]}
    assert changed["name"]["old_value"] == "[MOCK] Executive Committee 2026-27"
    assert (
        changed["name"]["new_value"] == "[MOCK] Executive Committee 2026-27 (Revised)"
    )

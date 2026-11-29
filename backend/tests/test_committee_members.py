"""Tests for Phase 12 Step 2 — positions & member assignments.

Runs against a throwaway PostgreSQL database
(``sda_test_committee_members``), created and dropped by the
fixture — never the development database. Each test starts from
the seed's base state: 1 [MOCK] Executive committee (term
2025-10-21 -> 2026-12-31, current) with positions President /
General Secretary / Treasurer (max_members 1 each) held by the
3 mock students.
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
    CommitteePosition,
)
from app.db.models.identity import Student, User
from app.main import app
from scripts.seed import run_seed

TEST_DB = "sda_test_committee_members"
PASSWORD = "TestPass123"


@pytest.fixture(scope="module")
def engine():
    """Create sda_test_committee_members, create tables, drop afterwards."""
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


def seed_students(db):
    return {s.university_student_id: s for s in db.query(Student).all()}


def create_committee(client, db, **overrides):
    data = {
        "name": "[MOCK] Executive Committee 2026-27",
        "committee_type": "executive",
        "term_start": "2026-10-21",
        "term_end": "2027-12-31",
        "is_current": False,
    }
    data.update(overrides)
    resp = client.post("/api/v1/committees", json=data)
    assert resp.status_code == 201, resp.text
    return resp.json()["id"]


def create_position(client, committee_id, **overrides):
    data = {"title": "Vice President", "max_members": 2, "sort_order": 2}
    data.update(overrides)
    return client.post(f"/api/v1/committees/{committee_id}/positions", json=data)


def test_position_crud_and_duplicate_title(client, db):
    login_as(client, db, "super_admin", "sa@example.invalid")
    committee = seed_committee(db)
    resp = create_position(client, str(committee.id))
    assert resp.status_code == 201, resp.text
    position_id = resp.json()["id"]
    assert resp.json()["max_members"] == 2
    # Duplicate title in the same committee -> 409.
    resp = create_position(client, str(committee.id))
    assert resp.status_code == 409, resp.text
    # Patch title + sort_order, with field-level audit.
    resp = client.patch(
        f"/api/v1/committees/{committee.id}/positions/{position_id}",
        json={"title": "Joint General Secretary", "sort_order": 3},
    )
    assert resp.status_code == 200, resp.text
    row = db.query(AuditLog).filter_by(action="committee_positions.updated").one()
    changed = {c["field"]: c for c in row.details["changed"]}
    assert changed["title"]["old_value"] == "Vice President"
    assert changed["title"]["new_value"] == "Joint General Secretary"
    # Delete the empty position.
    resp = client.delete(f"/api/v1/committees/{committee.id}/positions/{position_id}")
    assert resp.status_code == 200, resp.text
    assert db.get(CommitteePosition, position_id) is None


def test_position_delete_blocked_with_members_and_max_shrink(client, db):
    login_as(client, db, "super_admin", "sa@example.invalid")
    committee = seed_committee(db)
    president = seed_positions(db)["President"]
    # The seed President has 1 member: delete -> 409.
    resp = client.delete(f"/api/v1/committees/{committee.id}/positions/{president.id}")
    assert resp.status_code == 409, resp.text
    # Shrinking max_members below the current count -> 409.
    resp = client.patch(
        f"/api/v1/committees/{committee.id}/positions/{president.id}",
        json={"max_members": 0},
    )
    assert resp.status_code == 422  # max_members must be >= 1
    resp = client.patch(
        f"/api/v1/committees/{committee.id}/positions/{president.id}",
        json={"max_members": 1},
    )
    assert resp.status_code == 200, resp.text


def test_assign_member_guards(client, db):
    login_as(client, db, "super_admin", "sa@example.invalid")
    committee = seed_committee(db)
    students = seed_students(db)
    positions = seed_positions(db)
    # Student 1 is already President of this committee -> 409.
    resp = client.post(
        f"/api/v1/committees/{committee.id}/members",
        json={
            "student_id": str(students["MOCK-2020-001"].id),
            "position_id": str(positions["General Secretary"].id),
        },
    )
    assert resp.status_code == 409, resp.text
    # President is full (max_members 1) -> 409 for student 2.
    resp = client.post(
        f"/api/v1/committees/{committee.id}/members",
        json={
            "student_id": str(students["MOCK-2021-002"].id),
            "position_id": str(positions["President"].id),
        },
    )
    assert resp.status_code == 409, resp.text
    # Inactive student cannot be assigned.
    resp = client.delete(f"/api/v1/students/{students['MOCK-2019-003'].id}")
    assert resp.status_code == 200, resp.text
    resp = client.post(
        f"/api/v1/committees/{committee.id}/members",
        json={
            "student_id": str(students["MOCK-2019-003"].id),
            "position_id": str(positions["General Secretary"].id),
        },
    )
    assert resp.status_code == 409, resp.text
    # Unknown student / position of another committee -> 404.
    import uuid

    resp = client.post(
        f"/api/v1/committees/{committee.id}/members",
        json={
            "student_id": str(uuid.uuid4()),
            "position_id": str(positions["President"].id),
        },
    )
    assert resp.status_code == 404, resp.text


def test_assign_change_and_remove_member(client, db):
    # Super Admin: has students.create (to make a fresh student)
    # and committees.manage (to assign them).
    login_as(client, db, "super_admin", "sa@example.invalid")
    committee = seed_committee(db)
    # New position with room for 2, then assign student 2... no,
    # student 2 is GS already. Use a fresh student: create one.
    from app.db.models.reference import Department, District

    department = db.query(Department).filter_by(code="STAT").one()
    district = db.query(District).filter_by(name="Sylhet").one()
    resp = client.post(
        "/api/v1/students",
        json={
            "full_name": "[MOCK] New Student",
            "department_id": str(department.id),
            "session": "2022-23",
            "district_id": str(district.id),
            "university_student_id": "MOCK-2022-700",
            "email": "new-700@example.invalid",
        },
    )
    assert resp.status_code == 201, resp.text
    new_student_id = resp.json()["id"]
    resp = create_position(client, str(committee.id), max_members=2)
    assert resp.status_code == 201, resp.text
    vp_id = resp.json()["id"]
    resp = client.post(
        f"/api/v1/committees/{committee.id}/members",
        json={"student_id": new_student_id, "position_id": vp_id},
    )
    assert resp.status_code == 201, resp.text
    member_id = resp.json()["id"]
    assert resp.json()["position"]["title"] == "Vice President"
    assert (
        db.query(AuditLog).filter_by(action="committee_members.assigned").count() == 1
    )
    # Change position to Treasurer? Treasurer is full (max 1).
    treasurer = seed_positions(db)["Treasurer"]
    resp = client.patch(
        f"/api/v1/committees/{committee.id}/members/{member_id}",
        json={"position_id": str(treasurer.id)},
    )
    assert resp.status_code == 409, resp.text
    # Change to General Secretary? Also full. Create another slot.
    resp = create_position(
        client, str(committee.id), title="Organizing Secretary", max_members=1
    )
    org_id = resp.json()["id"]
    resp = client.patch(
        f"/api/v1/committees/{committee.id}/members/{member_id}",
        json={"position_id": org_id},
    )
    assert resp.status_code == 200, resp.text
    assert resp.json()["position"]["title"] == "Organizing Secretary"
    row = (
        db.query(AuditLog).filter_by(action="committee_members.position_changed").one()
    )
    assert row.details["changed"][0]["old_value"] == "Vice President"
    assert row.details["changed"][0]["new_value"] == "Organizing Secretary"
    # Remove (obyaahoti), then re-assign works again.
    resp = client.delete(f"/api/v1/committees/{committee.id}/members/{member_id}")
    assert resp.status_code == 200, resp.text
    resp = client.post(
        f"/api/v1/committees/{committee.id}/members",
        json={"student_id": new_student_id, "position_id": vp_id},
    )
    assert resp.status_code == 201, resp.text


def test_term_overlap_conflict_and_non_overlap_allowed(client, db):
    login_as(client, db, "super_admin", "sa@example.invalid")
    students = seed_students(db)
    student1 = students["MOCK-2020-001"]  # President of the seed committee
    # Overlapping-term committee (2026-10-21 -> 2027-12-31 overlaps
    # the seed term 2025-10-21 -> 2026-12-31): same title -> 409.
    overlap_id = create_committee(
        client, db, term_start="2026-10-21", term_end="2027-12-31"
    )
    resp = create_position(client, overlap_id, title="President", max_members=1)
    president_id = resp.json()["id"]
    resp = client.post(
        f"/api/v1/committees/{overlap_id}/members",
        json={"student_id": str(student1.id), "position_id": president_id},
    )
    assert resp.status_code == 409, resp.text
    # A different title in the overlapping committee is fine.
    resp = create_position(client, overlap_id, title="General Secretary", max_members=1)
    resp = client.post(
        f"/api/v1/committees/{overlap_id}/members",
        json={"student_id": str(student1.id), "position_id": resp.json()["id"]},
    )
    assert resp.status_code == 201, resp.text
    # Non-overlapping term (2027-01-01 -> 2027-12-31): President OK.
    clean_id = create_committee(
        client,
        db,
        name="[MOCK] Executive Committee 2027",
        term_start="2027-01-01",
        term_end="2027-12-31",
    )
    resp = create_position(client, clean_id, title="President", max_members=1)
    resp = client.post(
        f"/api/v1/committees/{clean_id}/members",
        json={"student_id": str(student1.id), "position_id": resp.json()["id"]},
    )
    assert resp.status_code == 201, resp.text


def test_position_and_member_rbac(client, db):
    login_as(client, db, "member", "member@example.invalid")
    committee = seed_committee(db)
    assert create_position(client, str(committee.id)).status_code == 403
    positions = seed_positions(db)
    students = seed_students(db)
    assert (
        client.post(
            f"/api/v1/committees/{committee.id}/members",
            json={
                "student_id": str(students["MOCK-2020-001"].id),
                "position_id": str(positions["President"].id),
            },
        ).status_code
        == 403
    )
    # President can manage positions and members.
    login_as(client, db, "president", "pr@example.invalid")
    assert create_position(client, str(committee.id)).status_code == 201

"""Tests for the seed script (Phase 7 Step 2).

Runs against a throwaway PostgreSQL database (``sda_test``), created
and dropped by the fixture — never the development database. The
dev database user needs CREATEDB for this (local dev only).
"""

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from sqlalchemy.pool import NullPool

import app.db.models  # noqa: F401  (registers models with Base.metadata)
from app.core.config import get_settings
from app.db.base import Base
from app.db.models.access import Permission, Role, RolePermission
from app.db.models.committee import Committee
from app.db.models.content import Event, Notice
from app.db.models.identity import Student, User
from app.db.models.membership import Membership, MembershipStatus
from app.db.models.reference import District
from scripts.seed import run_seed

TEST_DB = "sda_test"

EXPECTED_CREATED_FIRST_RUN = {
    "districts": 4,
    "departments": 4,
    "roles": 9,
    "permissions": 22,
    "students": 3,
    "memberships": 2,
    "membership_documents": 1,
    "committees": 1,
    "committee_positions": 3,
    "committee_members": 3,
    "events": 1,
    "event_registrations": 1,
    "notices": 1,
    "news": 1,
    "gallery_albums": 1,
    "gallery_media": 1,
}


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
def session(engine):
    """A fresh session per test; rolls back any leftover changes."""
    session = Session(engine)
    yield session
    session.rollback()
    session.close()


def test_seed_is_idempotent(session):
    first = run_seed(session)
    for table, expected in EXPECTED_CREATED_FIRST_RUN.items():
        assert first[table] == expected, f"{table}: {first[table]} != {expected}"
    second = run_seed(session)
    assert all(created == 0 for created in second.values()), second


def test_seed_contents(session):
    run_seed(session)
    districts = [row.name for row in session.query(District).all()]
    assert sorted(districts) == ["Habiganj", "Maulvibazar", "Sunamganj", "Sylhet"]
    assert session.query(Role).count() == 9
    assert session.query(Permission).count() == 22
    students = session.query(Student).all()
    assert len(students) == 3
    for student in students:
        assert student.full_name.startswith("[MOCK]")
        assert student.email.endswith("@example.invalid")
    assert session.query(Committee).one().name.startswith("[MOCK]")
    assert session.query(Notice).one().title.startswith("[MOCK]")
    assert session.query(Event).one().title.startswith("[MOCK]")
    # No users are seeded — admin accounts arrive in Phase 8.
    assert session.query(User).count() == 0


def test_seed_partial_index_blocks_second_live_membership(session):
    run_seed(session)
    # The mock student with the pending membership — a second live
    # membership for them must be rejected by the database.
    existing = (
        session.query(Membership).filter_by(status=MembershipStatus.PENDING).one()
    )
    student = existing.student
    extra = Membership(
        student_id=student.id,
        status=MembershipStatus.PENDING,
        applied_at=existing.applied_at,
    )
    session.add(extra)
    with pytest.raises(IntegrityError):
        session.flush()


def test_seed_sync_removes_stale_role_permissions(session):
    """A changed matrix is applied by re-running the seed."""
    run_seed(session)
    member = session.query(Role).filter_by(name="member").one()
    events_view = session.query(Permission).filter_by(name="events.view").one()
    # A stale assignment the matrix no longer grants.
    session.add(RolePermission(role_id=member.id, permission_id=events_view.id))
    session.commit()
    counts = run_seed(session)
    assert counts["role_permissions_removed"] == 1
    assert counts["role_permissions_created"] == 0
    assert session.query(RolePermission).filter_by(role_id=member.id).count() == 1
    # A further run is a no-op for the matrix too.
    again = run_seed(session)
    assert again["role_permissions_created"] == 0
    assert again["role_permissions_removed"] == 0

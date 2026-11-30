"""Tests for Phase 11 Step 2 — membership application & approval.

Runs against a throwaway PostgreSQL database (``sda_test_memberships``),
created and dropped by the fixture — never the development database.
Uploaded documents go to a tmp dir (``memberships.UPLOADS_ROOT`` is
patched per test), never the real uploads folder.
"""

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
from app.db.models.identity import Student, User
from app.db.models.membership import (
    Membership,
    MembershipDocument,
    MembershipHistory,
)
from app.main import app
from scripts.seed import run_seed

TEST_DB = "sda_test_memberships"
PASSWORD = "TestPass123"
PDF_BYTES = b"%PDF-1.4 fake student id"
JPG_BYTES = b"\xff\xd8\xff fake address proof"


@pytest.fixture(scope="module")
def engine():
    """Create sda_test_memberships, create all tables, drop afterwards."""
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


def apply_form(**overrides):
    data = {
        "full_name": "[MOCK] Applicant One",
        "department_code": "STAT",
        "session": "2022-23",
        "district_name": "Sylhet",
        "university_student_id": "MOCK-2022-400",
        "email": "applicant-one@example.invalid",
        "phone": "+8801000000400",
    }
    data.update(overrides)
    return data


def apply_files(student_doc=PDF_BYTES, address_doc=JPG_BYTES):
    return {
        "student_id_document": ("student-id.pdf", student_doc, "application/pdf"),
        "address_proof_document": ("address.jpg", address_doc, "image/jpeg"),
    }


def apply(client, **overrides):
    return client.post(
        "/api/v1/memberships/apply",
        data=apply_form(**overrides),
        files=apply_files(),
    )


def test_apply_creates_student_membership_and_documents(client, db):
    resp = apply(client)
    assert resp.status_code == 201, resp.text
    body = resp.json()
    assert body["application_id"] == "SDA-2026-0001"
    assert body["status"] == "pending"
    assert body["membership_number"] is None
    assert db.query(Student).count() == 4
    membership = db.query(Membership).filter_by(application_id="SDA-2026-0001").one()
    assert (
        db.query(MembershipDocument).filter_by(membership_id=membership.id).count() == 2
    )
    assert (
        db.query(MembershipHistory).filter_by(membership_id=membership.id).count() == 1
    )
    assert db.query(AuditLog).filter_by(action="memberships.applied").count() == 1
    docs = db.query(MembershipDocument).filter_by(membership_id=membership.id).all()
    assert all(doc.file_url.startswith("uploads/memberships/") for doc in docs)


def test_apply_links_existing_student_and_blocks_second_live(client, db):
    # Student 2's seed membership is REJECTED, so a fresh application
    # is allowed; student 1's is PENDING, so it is not.
    resp = apply(
        client,
        university_student_id="MOCK-2021-002",
        email="mock-student-2@example.invalid",
    )
    assert resp.status_code == 201, resp.text
    assert db.query(Student).count() == 3  # no new student created
    assert resp.json()["student"]["university_student_id"] == "MOCK-2021-002"
    # A second live application for the same student is a 409.
    resp = apply(
        client,
        university_student_id="MOCK-2021-002",
        email="mock-student-2@example.invalid",
    )
    assert resp.status_code == 409, resp.text


def test_apply_validation_errors(client, db):
    # Missing the address proof document.
    resp = client.post(
        "/api/v1/memberships/apply",
        data=apply_form(),
        files={
            "student_id_document": ("id.pdf", PDF_BYTES, "application/pdf"),
        },
    )
    assert resp.status_code == 422
    # Wrong file type.
    resp = client.post(
        "/api/v1/memberships/apply",
        data=apply_form(),
        files={
            "student_id_document": ("id.exe", b"MZ", "application/octet-stream"),
            "address_proof_document": ("proof.jpg", JPG_BYTES, "image/jpeg"),
        },
    )
    assert resp.status_code == 400, resp.text
    # Oversized file.
    resp = client.post(
        "/api/v1/memberships/apply",
        data=apply_form(),
        files={
            "student_id_document": (
                "id.pdf",
                b"x" * (5 * 1024 * 1024 + 1),
                "application/pdf",
            ),
            "address_proof_document": ("proof.jpg", JPG_BYTES, "image/jpeg"),
        },
    )
    assert resp.status_code == 413, resp.text
    # Unknown department.
    resp = client.post(
        "/api/v1/memberships/apply",
        data=apply_form(department_code="XXXX"),
        files=apply_files(),
    )
    assert resp.status_code == 400, resp.text


def test_apply_rate_limit(client, db):
    for n in range(5):
        resp = apply(
            client,
            university_student_id=f"MOCK-2022-50{n}",
            email=f"applicant-{n}@example.invalid",
        )
        assert resp.status_code == 201, resp.text
    resp = apply(
        client,
        university_student_id="MOCK-2022-505",
        email="applicant-5@example.invalid",
    )
    assert resp.status_code == 429, resp.text


def test_approve_creates_account_role_number_and_temp_password(client, db):
    resp = apply(client)
    membership_id = resp.json()["id"]
    login_as(client, db, "student_data_manager", "sdm@example.invalid")
    resp = client.post(f"/api/v1/memberships/{membership_id}/approve")
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["status"] == "active"
    assert body["membership_number"] == "SDA-M-2026-0001"
    assert body["valid_from"] is not None
    assert body["valid_until"] is not None
    from datetime import datetime as _dt

    term = _dt.fromisoformat(body["valid_until"]) - _dt.fromisoformat(
        body["valid_from"]
    )
    assert term.days == 365
    temp_password = body["temporary_password"]
    assert temp_password and len(temp_password) >= 16
    assert body["user_email"] == "applicant-one@example.invalid"
    # The account exists, is linked, has the Member role, and the
    # temporary password actually logs in.
    user = db.query(User).filter_by(email="applicant-one@example.invalid").one()
    assert user.student_id is not None
    assert user.password_hash != temp_password
    assert (
        db.query(UserRole)
        .join(Role, Role.id == UserRole.role_id)
        .filter(UserRole.user_id == user.id, Role.name == "member")
        .count()
        == 1
    )
    client.cookies.clear()
    resp = client.post(
        "/api/v1/auth/login",
        json={"email": "applicant-one@example.invalid", "password": temp_password},
    )
    assert resp.status_code == 200, resp.text
    # The password appears nowhere in the audit trail or history.
    audit_text = " ".join(str(row.details) for row in db.query(AuditLog).all())
    assert temp_password not in audit_text
    history = db.query(MembershipHistory).filter_by(membership_id=membership_id).all()
    assert {h.new_status.value for h in history} == {"pending", "active"}
    # Approving again is a 409.
    login_as(client, db, "student_data_manager", "sdm@example.invalid")
    resp = client.post(f"/api/v1/memberships/{membership_id}/approve")
    assert resp.status_code == 409, resp.text


def test_approve_forbidden_for_president_and_under_review_flow(client, db):
    resp = apply(client)
    membership_id = resp.json()["id"]
    login_as(client, db, "president", "pr@example.invalid")
    resp = client.post(f"/api/v1/memberships/{membership_id}/approve")
    assert resp.status_code == 403
    login_as(client, db, "general_secretary", "gs@example.invalid")
    resp = client.post(f"/api/v1/memberships/{membership_id}/under-review")
    assert resp.status_code == 200, resp.text
    assert resp.json()["status"] == "under_review"
    resp = client.post(f"/api/v1/memberships/{membership_id}/approve")
    assert resp.status_code == 200, resp.text


def test_reject_requires_reason_and_reapply_allowed(client, db):
    resp = apply(client)
    membership_id = resp.json()["id"]
    login_as(client, db, "student_data_manager", "sdm@example.invalid")
    resp = client.post(f"/api/v1/memberships/{membership_id}/reject", json={})
    assert resp.status_code == 422
    resp = client.post(
        f"/api/v1/memberships/{membership_id}/reject",
        json={"reason": "Student ID document is unreadable."},
    )
    assert resp.status_code == 200, resp.text
    assert resp.json()["status"] == "rejected"
    assert resp.json()["rejection_reason"] == "Student ID document is unreadable."
    # A rejected student may apply again.
    resp = apply(client)
    assert resp.status_code == 201, resp.text


def test_list_detail_and_document_download(client, db):
    resp = apply(client)
    membership_id = resp.json()["id"]
    login_as(client, db, "super_admin", "sa@example.invalid")
    resp = client.get("/api/v1/memberships?status=pending")
    assert resp.status_code == 200, resp.text
    assert resp.json()["total"] >= 1
    resp = client.get(f"/api/v1/memberships/{membership_id}")
    assert resp.status_code == 200, resp.text
    assert len(resp.json()["documents"]) == 2
    assert len(resp.json()["history"]) == 1
    doc_id = resp.json()["documents"][0]["id"]
    resp = client.get(f"/api/v1/memberships/{membership_id}/documents/{doc_id}")
    assert resp.status_code == 200, resp.text
    assert resp.content == PDF_BYTES
    # A President may view but not download documents.
    login_as(client, db, "president", "pr@example.invalid")
    resp = client.get(f"/api/v1/memberships/{membership_id}")
    assert resp.status_code == 200
    resp = client.get(f"/api/v1/memberships/{membership_id}/documents/{doc_id}")
    assert resp.status_code == 403
    # Unauthenticated list is 401.
    client.cookies.clear()
    assert client.get("/api/v1/memberships").status_code == 401


def test_public_status_lookup_returns_status_only(client, db):
    resp = apply(client)
    assert resp.status_code == 201, resp.text
    app_id = resp.json()["application_id"]
    # No login needed; the number works case-insensitively.
    client.cookies.clear()
    resp = client.get(
        "/api/v1/memberships/status", params={"application_id": app_id.lower()}
    )
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["application_id"] == app_id
    assert body["status"] == "pending"
    assert body["membership_number"] is None
    assert body["rejection_reason"] is None
    # No student details leak through the public lookup.
    assert "student" not in body
    assert "full_name" not in body
    assert "email" not in body
    # Unknown number -> 404.
    resp = client.get(
        "/api/v1/memberships/status", params={"application_id": "SDA-2099-9999"}
    )
    assert resp.status_code == 404, resp.text


def test_apply_stores_od08_consents(client, db):
    resp = client.post(
        "/api/v1/memberships/apply",
        data=apply_form(
            public_directory_consent="true",
            profile_photo_consent="false",
        ),
        files=apply_files(),
    )
    assert resp.status_code == 201, resp.text
    student = db.query(Student).filter_by(university_student_id="MOCK-2022-400").one()
    assert student.public_directory_consent is True
    assert student.profile_photo_consent is False
    # A rejected applicant restates their choices on re-apply.
    membership_id = resp.json()["id"]
    login_as(client, db, "student_data_manager", "sdm@example.invalid")
    resp = client.post(
        f"/api/v1/memberships/{membership_id}/reject",
        json={"reason": "Try again."},
    )
    assert resp.status_code == 200, resp.text
    client.cookies.clear()
    resp = client.post(
        "/api/v1/memberships/apply",
        data=apply_form(
            public_directory_consent="false",
            profile_photo_consent="true",
        ),
        files=apply_files(),
    )
    assert resp.status_code == 201, resp.text
    db.refresh(student)
    assert student.public_directory_consent is False
    assert student.profile_photo_consent is True


def test_approve_sends_approval_email(client, db, monkeypatch):
    """Phase 17 Step 1 — approve emails the temp password + login link."""
    calls = []
    monkeypatch.setattr(
        memberships_module,
        "send_email",
        lambda to, subject, html: calls.append((to, subject, html)) or True,
    )
    resp = apply(client)
    membership_id = resp.json()["id"]
    login_as(client, db, "student_data_manager", "sdm@example.invalid")
    resp = client.post(f"/api/v1/memberships/{membership_id}/approve")
    assert resp.status_code == 200, resp.text
    assert len(calls) == 1
    assert calls[0][0] == "applicant-one@example.invalid"
    assert resp.json()["temporary_password"] in calls[0][2]
    assert "SDA-M-2026-0001" in calls[0][2]
    assert "/login" in calls[0][2]


# ---------------------------------------------------------------------------
# Batch 1 — linked-account approval (BUG-1 fix)
# ---------------------------------------------------------------------------


def test_approve_with_linked_account_keeps_password(client, db, monkeypatch):
    """Approving a student who already has a linked account must
    not generate or send a temporary password: the existing
    password and must_change_password state are preserved, and the
    approval email explains to use the existing password (or
    Forgot password) — it never contains "None"."""
    calls = []
    monkeypatch.setattr(
        memberships_module,
        "send_email",
        lambda to, subject, html: calls.append((to, subject, html)) or True,
    )
    existing = make_user(db, email="applicant-one@example.invalid")
    old_hash = existing.password_hash
    resp = apply(client)
    membership_id = resp.json()["id"]
    # Link the existing account to the new student row (as a
    # previous application would have).
    student = db.query(Student).filter_by(email="applicant-one@example.invalid").one()
    existing.student_id = student.id
    db.commit()
    login_as(client, db, "student_data_manager", "sdm@example.invalid")
    resp = client.post(f"/api/v1/memberships/{membership_id}/approve")
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["status"] == "active"
    assert body["temporary_password"] is None
    assert body["user_email"] == "applicant-one@example.invalid"
    db.refresh(existing)
    assert existing.password_hash == old_hash
    assert existing.must_change_password is False
    # The old password still logs in.
    client.cookies.clear()
    assert (
        client.post(
            "/api/v1/auth/login",
            json={"email": "applicant-one@example.invalid", "password": PASSWORD},
        ).status_code
        == 200
    )
    # Exactly one email, with no password in it at all.
    assert len(calls) == 1
    assert calls[0][0] == "applicant-one@example.invalid"
    assert "None" not in calls[0][2]
    assert "temporary password" not in calls[0][2].lower()
    assert "SDA-M-2026-0001" in calls[0][2]
    assert "/forgot-password" in calls[0][2]


def test_approve_reused_unlinked_account_gets_fresh_password(client, db):
    """Phase 15 Step 1 fix (previously untested): an existing
    account with the same email but no student link gets a fresh
    one-time password at approval."""
    existing = make_user(db, email="applicant-one@example.invalid")
    old_hash = existing.password_hash
    resp = apply(client)
    membership_id = resp.json()["id"]
    login_as(client, db, "student_data_manager", "sdm@example.invalid")
    resp = client.post(f"/api/v1/memberships/{membership_id}/approve")
    assert resp.status_code == 200, resp.text
    temp_password = resp.json()["temporary_password"]
    assert temp_password and len(temp_password) >= 16
    db.refresh(existing)
    assert existing.password_hash != old_hash
    assert existing.student_id is not None
    assert existing.must_change_password is True
    client.cookies.clear()
    assert (
        client.post(
            "/api/v1/auth/login",
            json={"email": "applicant-one@example.invalid", "password": temp_password},
        ).status_code
        == 200
    )

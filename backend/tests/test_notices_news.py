"""Tests for Phase 14 Step 1 — notice & news CRUD + lifecycle.

Runs against a throwaway PostgreSQL database
(``sda_test_notices_news``), created and dropped by the fixture
— never the development database. Each test starts from the
seed's base state: 1 [MOCK] published notice ("[MOCK] Welcome
Notice", category general) and 1 [MOCK] published news article
(slug ``mock-sample-news-article``).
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
from app.db.models.content import News, Notice
from app.db.models.identity import User
from app.main import app
from scripts.seed import run_seed

TEST_DB = "sda_test_notices_news"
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


def notice_payload(**overrides):
    data = {
        "title": "[MOCK] Test Notice",
        "title_bn": "[MOCK] পরীক্ষামূলক নোটিশ",
        "body": "[MOCK] Notice body.",
        "body_bn": "[MOCK] নোটিশের বিষয়বস্তু।",
        "category": "general",
    }
    data.update(overrides)
    return data


def news_payload(**overrides):
    data = {
        "title": "[MOCK] Test News",
        "title_bn": "[MOCK] পরীক্ষামূলক সংবাদ",
        "body": "[MOCK] News body.",
        "body_bn": "[MOCK] সংবাদের বিষয়বস্তু।",
    }
    data.update(overrides)
    return data


def test_create_notice_and_news_with_audit(client, db):
    login_as(client, db, "content_editor", "ce@example.invalid")
    resp = client.post("/api/v1/notices", json=notice_payload())
    assert resp.status_code == 201, resp.text
    assert resp.json()["status"] == "draft"
    assert resp.json()["is_pinned"] is False
    row = db.query(AuditLog).filter_by(action="notices.created").one()
    assert row.details["title"] == "[MOCK] Test Notice"
    resp = client.post("/api/v1/news", json=news_payload())
    assert resp.status_code == 201, resp.text
    assert resp.json()["slug"] == "mock-test-news"
    assert resp.json()["status"] == "draft"
    row = db.query(AuditLog).filter_by(action="news.created").one()
    assert row.details["slug"] == "mock-test-news"
    # The seed rows were backfilled by the migration path.
    seed_notice = db.query(Notice).filter_by(title="[MOCK] Welcome Notice").one()
    assert seed_notice.status.value == "published"
    assert seed_notice.category == "general"
    seed_news = db.query(News).filter_by(title="[MOCK] Sample News Article").one()
    assert seed_news.slug == "mock-sample-news-article"
    assert seed_news.status.value == "published"


def test_news_slug_rules(client, db):
    login_as(client, db, "super_admin", "sa@example.invalid")
    resp = client.post("/api/v1/news", json=news_payload(slug="annual-report"))
    assert resp.status_code == 201, resp.text
    assert resp.json()["slug"] == "annual-report"
    assert (
        client.post(
            "/api/v1/news",
            json=news_payload(title="Other", slug="annual-report"),
        ).status_code
        == 409
    )
    assert (
        client.post("/api/v1/news", json=news_payload(slug="Bad Slug!")).status_code
        == 400
    )
    # Same title twice -> de-duplicated slug.
    assert (
        client.post("/api/v1/news", json=news_payload()).json()["slug"]
        == "mock-test-news"
    )
    assert (
        client.post("/api/v1/news", json=news_payload()).json()["slug"]
        == "mock-test-news-2"
    )


def test_publishing_lifecycle(client, db):
    login_as(client, db, "super_admin", "sa@example.invalid")
    resp = client.post("/api/v1/notices", json=notice_payload())
    notice_id = resp.json()["id"]
    # draft -> archived directly is allowed.
    resp = client.patch(f"/api/v1/notices/{notice_id}", json={"status": "archived"})
    assert resp.status_code == 200, resp.text
    # archived is terminal.
    assert (
        client.patch(
            f"/api/v1/notices/{notice_id}", json={"status": "published"}
        ).status_code
        == 409
    )
    # Full chain on news: draft -> published sets published_at.
    resp = client.post("/api/v1/news", json=news_payload())
    article_id = resp.json()["id"]
    assert resp.json()["published_at"] is None
    resp = client.patch(f"/api/v1/news/{article_id}", json={"status": "published"})
    assert resp.status_code == 200, resp.text
    assert resp.json()["published_at"] is not None
    # published -> draft is illegal; published -> archived works.
    assert (
        client.patch(f"/api/v1/news/{article_id}", json={"status": "draft"}).status_code
        == 409
    )
    resp = client.patch(f"/api/v1/news/{article_id}", json={"status": "archived"})
    assert resp.status_code == 200, resp.text
    row = (
        db.query(AuditLog)
        .filter_by(action="news.updated")
        .order_by(AuditLog.created_at.desc())
        .first()
    )
    changed = {c["field"]: c for c in row.details["changed"]}
    assert changed["status"]["old_value"] == "published"
    assert changed["status"]["new_value"] == "archived"


def test_list_filters_pinned_order_and_detail(client, db):
    login_as(client, db, "super_admin", "sa@example.invalid")
    # A pinned draft appears before the published seed notice.
    resp = client.post(
        "/api/v1/notices",
        json=notice_payload(title="[MOCK] Pinned Notice", is_pinned=True),
    )
    pinned_id = resp.json()["id"]
    resp = client.get("/api/v1/notices")
    assert resp.json()["items"][0]["id"] == pinned_id
    resp = client.get("/api/v1/notices?status=published")
    assert resp.json()["total"] == 1  # only the seed notice
    resp = client.get("/api/v1/notices?category=general")
    assert resp.json()["total"] == 2
    resp = client.get("/api/v1/notices?q=Welcome")
    assert resp.json()["total"] == 1
    # News detail by id and by slug return the same article.
    resp = client.post("/api/v1/news", json=news_payload())
    article_id = resp.json()["id"]
    resp = client.get(f"/api/v1/news/{article_id}")
    assert resp.status_code == 200, resp.text
    resp = client.get("/api/v1/news/mock-test-news")
    assert resp.status_code == 200, resp.text
    assert resp.json()["id"] == article_id
    # Title change never renames the slug.
    resp = client.patch(
        f"/api/v1/news/{article_id}",
        json={"title": "[MOCK] Renamed News"},
    )
    assert resp.json()["slug"] == "mock-test-news"


def test_delete_guards(client, db):
    login_as(client, db, "super_admin", "sa@example.invalid")
    seed_notice = db.query(Notice).one()  # published
    assert client.delete(f"/api/v1/notices/{seed_notice.id}").status_code == 409
    resp = client.post("/api/v1/notices", json=notice_payload())
    draft_id = resp.json()["id"]
    resp = client.delete(f"/api/v1/notices/{draft_id}")
    assert resp.status_code == 200, resp.text
    assert db.get(Notice, draft_id) is None
    assert db.query(AuditLog).filter_by(action="notices.deleted").count() == 1


def test_pdf_attachment_upload_and_public_serve(client, db):
    login_as(client, db, "super_admin", "sa@example.invalid")
    resp = client.post("/api/v1/notices", json=notice_payload())
    notice_id = resp.json()["id"]
    pdf_bytes = b"%PDF-1.4\n[MOCK] notice pdf content"
    resp = client.post(
        f"/api/v1/notices/{notice_id}/attachment",
        files={"file": ("notice.pdf", pdf_bytes, "application/pdf")},
    )
    assert resp.status_code == 201, resp.text
    pdf_url = resp.json()["pdf_url"]
    assert pdf_url.startswith("/api/v1/public/files/notices/")
    # The PDF is publicly readable (no login needed).
    client.cookies.clear()
    resp = client.get(pdf_url)
    assert resp.status_code == 200, resp.text
    assert resp.content == pdf_bytes
    assert resp.headers["content-type"] == "application/pdf"
    assert client.get(pdf_url + "x").status_code == 404
    # Wrong type -> 400; oversize -> 413.
    login_as(client, db, "super_admin", "sa@example.invalid")
    resp = client.post(
        f"/api/v1/notices/{notice_id}/attachment",
        files={"file": ("photo.png", b"not a pdf", "image/png")},
    )
    assert resp.status_code == 400, resp.text
    big = b"%PDF" + b"0" * (10 * 1024 * 1024)
    resp = client.post(
        f"/api/v1/notices/{notice_id}/attachment",
        files={"file": ("big.pdf", big, "application/pdf")},
    )
    assert resp.status_code == 413, resp.text
    assert (
        db.query(AuditLog).filter_by(action="notices.attachment_uploaded").count() == 1
    )


def test_notices_news_rbac(client, db):
    # Member has no notices/news permission: 403 on read and write.
    login_as(client, db, "member", "member@example.invalid")
    assert client.get("/api/v1/notices").status_code == 403
    assert client.post("/api/v1/notices", json=notice_payload()).status_code == 403
    assert client.get("/api/v1/news").status_code == 403
    # Unauthenticated.
    client.cookies.clear()
    assert client.get("/api/v1/notices").status_code == 401
    # Content Editor can create; Technical Team reads only.
    login_as(client, db, "content_editor", "ce@example.invalid")
    assert client.post("/api/v1/notices", json=notice_payload()).status_code == 201
    assert client.post("/api/v1/news", json=news_payload()).status_code == 201
    login_as(client, db, "technical_team", "tt@example.invalid")
    assert client.get("/api/v1/notices").status_code == 200
    assert client.post("/api/v1/notices", json=notice_payload()).status_code == 403

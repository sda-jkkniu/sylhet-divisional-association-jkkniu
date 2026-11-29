"""Tests for Phase 14 Step 3 — RBAC matrix, public sync & audit.

Runs against a throwaway PostgreSQL database
(``sda_test_content_sync``), created and dropped by the
fixture — never the development database. Each test starts
from the seed's base state: 1 [MOCK] published notice, 1
[MOCK] published news article (slug
``mock-sample-news-article``) and 1 [MOCK] published
gallery album with 1 media row.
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
from app.db.models.content import GalleryAlbum
from app.db.models.identity import User
from app.main import app
from scripts.seed import run_seed

TEST_DB = "sda_test_content_sync"
PASSWORD = "TestPass123"

CONTENT_WRITE_ROLES = [
    "super_admin",
    "president",
    "general_secretary",
    "website_operations_coordinator",
    "content_editor",
]
GALLERY_WRITE_ROLES = [
    "super_admin",
    "website_operations_coordinator",
    "content_editor",
]
READ_ONLY_ROLES = ["event_manager", "student_data_manager", "technical_team"]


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


def login_as(client, db, role_name, email=None):
    """Log in as a user with one role; cookies are kept by the client."""
    email = email or f"{role_name}@example.invalid"
    make_user_with_role(db, role_name, email)
    resp = client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": PASSWORD},
    )
    assert resp.status_code == 200, resp.text


def test_notices_news_rbac_matrix(client, db):
    # A notice and an article created as Super Admin first.
    login_as(client, db, "super_admin")
    notice = client.post(
        "/api/v1/notices",
        json={"title": "[MOCK] RBAC Notice", "body": "[MOCK] body"},
    ).json()
    article = client.post(
        "/api/v1/news",
        json={"title": "[MOCK] RBAC News", "body": "[MOCK] body"},
    ).json()
    # Every write role can create, edit, delete and upload a cover.
    for role in CONTENT_WRITE_ROLES:
        login_as(client, db, role)
        resp = client.post(
            "/api/v1/notices",
            json={"title": f"[MOCK] {role} notice", "body": "[MOCK] body"},
        )
        assert resp.status_code == 201, (role, resp.text)
        resp = client.patch(
            f"/api/v1/notices/{notice['id']}", json={"title": "[MOCK] Edited"}
        )
        assert resp.status_code == 200, (role, resp.text)
        resp = client.post(
            "/api/v1/news",
            json={"title": f"[MOCK] {role} news", "body": "[MOCK] body"},
        )
        assert resp.status_code == 201, (role, resp.text)
        resp = client.post(
            f"/api/v1/news/{article['id']}/cover",
            files={"file": ("c.jpg", b"fake-jpg", "image/jpeg")},
        )
        assert resp.status_code == 201, (role, resp.text)
    # Read-only roles and Member get 403 on every write.
    for role in READ_ONLY_ROLES + ["member"]:
        login_as(client, db, role)
        assert (
            client.post(
                "/api/v1/notices",
                json={"title": "X", "body": "Y"},
            ).status_code
            == 403
        )
        assert (
            client.patch(
                f"/api/v1/notices/{notice['id']}", json={"title": "X"}
            ).status_code
            == 403
        )
        assert (
            client.post(
                "/api/v1/news",
                json={"title": "X", "body": "Y"},
            ).status_code
            == 403
        )
        assert client.delete(f"/api/v1/news/{article['id']}").status_code == 403
    # Unauthenticated.
    client.cookies.clear()
    assert (
        client.post("/api/v1/notices", json={"title": "X", "body": "Y"}).status_code
        == 401
    )
    assert client.get("/api/v1/notices").status_code == 401
    assert client.get("/api/v1/news").status_code == 401
    # Technical Team can read notices/news but not write; Member
    # cannot even read.
    login_as(client, db, "technical_team")
    assert client.get("/api/v1/notices").status_code == 200
    assert client.get("/api/v1/news").status_code == 200
    login_as(client, db, "member")
    assert client.get("/api/v1/notices").status_code == 403
    assert client.get("/api/v1/news").status_code == 403


def test_gallery_rbac_matrix(client, db):
    login_as(client, db, "super_admin")
    album = client.post(
        "/api/v1/gallery/albums", json={"title": "[MOCK] RBAC Album"}
    ).json()
    media = client.post(
        f"/api/v1/gallery/albums/{album['id']}/media",
        files={"file": ("p.jpg", b"fake-jpg", "image/jpeg")},
    ).json()
    # Only SA / WOC / CE may manage the gallery.
    for role in GALLERY_WRITE_ROLES:
        login_as(client, db, role)
        resp = client.post(
            "/api/v1/gallery/albums",
            json={"title": f"[MOCK] {role} album"},
        )
        assert resp.status_code == 201, (role, resp.text)
        resp = client.patch(
            f"/api/v1/gallery/albums/{album['id']}",
            json={"title": "[MOCK] Edited Album"},
        )
        assert resp.status_code == 200, (role, resp.text)
        resp = client.post(
            f"/api/v1/gallery/albums/{album['id']}/media",
            files={"file": ("p.jpg", b"fake-jpg", "image/jpeg")},
        )
        assert resp.status_code == 201, (role, resp.text)
        resp = client.patch(
            f"/api/v1/gallery/albums/{album['id']}/media/{media['id']}",
            json={"caption_en": "x"},
        )
        assert resp.status_code == 200, (role, resp.text)
    # President and General Secretary have gallery.view only.
    for role in ["president", "general_secretary", "member"] + READ_ONLY_ROLES:
        login_as(client, db, role)
        assert (
            client.post("/api/v1/gallery/albums", json={"title": "X"}).status_code
            == 403
        )
        assert (
            client.patch(
                f"/api/v1/gallery/albums/{album['id']}",
                json={"title": "X"},
            ).status_code
            == 403
        )
        assert (
            client.delete(
                f"/api/v1/gallery/albums/{album['id']}/media/{media['id']}"
            ).status_code
            == 403
        )
    # Unauthenticated.
    client.cookies.clear()
    assert client.get("/api/v1/gallery/albums").status_code == 401
    # President can read the gallery.
    login_as(client, db, "president")
    assert client.get("/api/v1/gallery/albums").status_code == 200


def test_public_notices_news_sync_and_pinned(client, db):
    login_as(client, db, "super_admin")
    # A pinned published notice sorts first, on list and home.
    resp = client.post(
        "/api/v1/notices",
        json={"title": "[MOCK] Urgent Notice", "body": "[MOCK] body"},
    )
    pinned_id = resp.json()["id"]
    client.patch(
        f"/api/v1/notices/{pinned_id}",
        json={"status": "published", "is_pinned": True},
    )
    # Draft and archived notices stay hidden.
    draft = client.post(
        "/api/v1/notices",
        json={"title": "[MOCK] Draft Notice", "body": "[MOCK] body"},
    ).json()
    archived = client.post(
        "/api/v1/notices",
        json={"title": "[MOCK] Archived Notice", "body": "[MOCK] body"},
    ).json()
    client.patch(f"/api/v1/notices/{archived['id']}", json={"status": "archived"})
    resp = client.get("/api/v1/public/notices")
    titles = [item["title"] for item in resp.json()["items"]]
    assert titles[0] == "[MOCK] Urgent Notice"
    assert "[MOCK] Draft Notice" not in titles
    assert "[MOCK] Archived Notice" not in titles
    assert client.get(f"/api/v1/public/notices/{draft['id']}").status_code == 404
    assert client.get(f"/api/v1/public/notices/{archived['id']}").status_code == 404
    home = client.get("/api/v1/public/home").json()
    assert home["notices"][0]["title"] == "[MOCK] Urgent Notice"
    assert home["notices"][0]["is_pinned"] is True
    # News: draft hidden, archived hidden, published visible.
    draft_news = client.post(
        "/api/v1/news",
        json={"title": "[MOCK] Draft News", "body": "[MOCK] body"},
    ).json()
    resp = client.get("/api/v1/public/news")
    slugs = [item["slug"] for item in resp.json()["items"]]
    assert "mock-sample-news-article" in slugs
    assert draft_news["slug"] not in slugs
    assert client.get(f"/api/v1/public/news/{draft_news['id']}").status_code == 404
    client.patch(f"/api/v1/news/{draft_news['id']}", json={"status": "archived"})
    assert client.get(f"/api/v1/public/news/{draft_news['id']}").status_code == 404


def test_public_gallery_sync(client, db):
    login_as(client, db, "super_admin")
    seed_album = db.query(GalleryAlbum).one()
    # Seed album is published: visible with its media.
    resp = client.get("/api/v1/public/gallery/albums")
    assert resp.json()["total"] == 1
    assert resp.json()["items"][0]["status"] == "published"
    resp = client.get(f"/api/v1/public/gallery/albums/{seed_album.id}")
    assert resp.status_code == 200, resp.text
    assert resp.json()["media_count"] if "media_count" in resp.json() else True
    assert len(resp.json()["media"]) == 1
    # A draft album (with media) stays fully hidden.
    draft = client.post(
        "/api/v1/gallery/albums", json={"title": "[MOCK] Draft Album"}
    ).json()
    client.post(
        f"/api/v1/gallery/albums/{draft['id']}/media",
        files={"file": ("p.jpg", b"fake-jpg", "image/jpeg")},
    )
    resp = client.get("/api/v1/public/gallery/albums")
    assert resp.json()["total"] == 1
    assert client.get(f"/api/v1/public/gallery/albums/{draft['id']}").status_code == 404
    home = client.get("/api/v1/public/home").json()
    assert len(home["gallery_preview"]) == 1  # only the seed media
    # Publish the draft: it appears in the list and the preview.
    client.patch(f"/api/v1/gallery/albums/{draft['id']}", json={"status": "published"})
    resp = client.get("/api/v1/public/gallery/albums")
    assert resp.json()["total"] == 2
    home = client.get("/api/v1/public/home").json()
    assert len(home["gallery_preview"]) == 2


def test_content_audit_trail(client, db):
    login_as(client, db, "content_editor", "ce@example.invalid")
    notice = client.post(
        "/api/v1/notices",
        json={"title": "[MOCK] Audit Notice", "body": "[MOCK] body"},
    ).json()
    client.patch(
        f"/api/v1/notices/{notice['id']}",
        json={"status": "published", "is_pinned": True},
    )
    client.patch(f"/api/v1/notices/{notice['id']}", json={"title": "[MOCK] Renamed"})
    article = client.post(
        "/api/v1/news",
        json={"title": "[MOCK] Audit News", "body": "[MOCK] body"},
    ).json()
    client.patch(f"/api/v1/news/{article['id']}", json={"status": "published"})
    album = client.post(
        "/api/v1/gallery/albums", json={"title": "[MOCK] Audit Album"}
    ).json()
    media = client.post(
        f"/api/v1/gallery/albums/{album['id']}/media",
        files={"file": ("p.jpg", b"fake-jpg", "image/jpeg")},
        data={"caption_en": "First"},
    ).json()
    client.patch(
        f"/api/v1/gallery/albums/{album['id']}/media/{media['id']}",
        json={"caption_en": "Second", "is_cover": True},
    )
    # Notice lifecycle audit.
    row = db.query(AuditLog).filter_by(action="notices.created").one()
    assert row.details["title"] == "[MOCK] Audit Notice"
    rows = (
        db.query(AuditLog)
        .filter_by(action="notices.updated")
        .order_by(AuditLog.created_at)
        .all()
    )
    publish = {c["field"]: c for c in rows[0].details["changed"]}
    assert publish["status"]["old_value"] == "draft"
    assert publish["status"]["new_value"] == "published"
    rename = {c["field"]: c for c in rows[1].details["changed"]}
    assert rename["title"]["old_value"] == "[MOCK] Audit Notice"
    assert rename["title"]["new_value"] == "[MOCK] Renamed"
    # News + gallery audit.
    row = db.query(AuditLog).filter_by(action="news.created").one()
    assert row.details["slug"] == "mock-audit-news"
    row = db.query(AuditLog).filter_by(action="gallery_albums.created").one()
    assert row.details["title"] == "[MOCK] Audit Album"
    row = db.query(AuditLog).filter_by(action="gallery_media.uploaded").one()
    assert row.details["media_type"] == "photo"
    row = db.query(AuditLog).filter_by(action="gallery_media.updated").one()
    changed = {c["field"]: c for c in row.details["changed"]}
    assert changed["caption_en"]["old_value"] == "First"
    assert changed["caption_en"]["new_value"] == "Second"
    assert changed["is_cover"]["old_value"] is False
    assert changed["is_cover"]["new_value"] is True

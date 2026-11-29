"""Tests for Phase 14 Step 2 — gallery albums & media upload.

Runs against a throwaway PostgreSQL database
(``sda_test_gallery``), created and dropped by the fixture —
never the development database. Each test starts from the
seed's base state: 1 [MOCK] published gallery album ("[MOCK]
Sample Gallery Album") with 1 media row (an example.invalid
URL, no stored file).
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

TEST_DB = "sda_test_gallery"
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


def create_album(client, **overrides):
    data = {"title": "[MOCK] Test Album", "title_bn": "[MOCK] পরীক্ষামূলক অ্যালবাম"}
    data.update(overrides)
    resp = client.post("/api/v1/gallery/albums", json=data)
    assert resp.status_code == 201, resp.text
    return resp.json()


def upload_media(client, album_id, filename="photo.jpg", content=b"fake-jpg", **form):
    return client.post(
        f"/api/v1/gallery/albums/{album_id}/media",
        files={"file": (filename, content, "application/octet-stream")},
        data=form,
    )


def test_album_crud_and_seed_status(client, db):
    login_as(client, db, "content_editor", "ce@example.invalid")
    seed_album = db.query(GalleryAlbum).one()
    assert seed_album.status.value == "published"
    body = create_album(client)
    assert body["status"] == "draft"
    assert body["media_count"] == 0
    album_id = body["id"]
    # Publish, then back to draft.
    resp = client.patch(
        f"/api/v1/gallery/albums/{album_id}", json={"status": "published"}
    )
    assert resp.json()["status"] == "published"
    resp = client.patch(f"/api/v1/gallery/albums/{album_id}", json={"status": "draft"})
    assert resp.json()["status"] == "draft"
    # Unknown event -> 404.
    assert (
        client.post(
            "/api/v1/gallery/albums",
            json={
                "title": "X",
                "event_id": "00000000-0000-0000-0000-000000000000",
            },
        ).status_code
        == 404
    )
    row = db.query(AuditLog).filter_by(action="gallery_albums.created").one()
    assert row.details["title"] == "[MOCK] Test Album"


def test_media_upload_validation_and_public_serve(client, db):
    login_as(client, db, "content_editor", "ce@example.invalid")
    album = create_album(client)
    album_id = album["id"]
    # Valid JPG with bilingual captions.
    resp = upload_media(
        client,
        album_id,
        caption_en="Opening ceremony",
        caption_bn="উদ্বোধনী অনুষ্ঠান",
        is_cover="true",
    )
    assert resp.status_code == 201, resp.text
    assert resp.json()["media_type"] == "photo"
    assert resp.json()["caption_en"] == "Opening ceremony"
    assert resp.json()["caption_bn"] == "উদ্বোধনী অনুষ্ঠান"
    assert resp.json()["is_cover"] is True
    assert resp.json()["sort_order"] == 0
    file_url = resp.json()["file_url"]
    assert file_url.startswith("/api/v1/public/files/gallery/")
    # Publicly readable without login.
    client.cookies.clear()
    resp = client.get(file_url)
    assert resp.status_code == 200, resp.text
    assert resp.content == b"fake-jpg"
    # Wrong format -> 400; oversize photo -> 413.
    login_as(client, db, "content_editor", "ce@example.invalid")
    assert upload_media(client, album_id, filename="anim.gif").status_code == 400
    big = b"0" * (5 * 1024 * 1024 + 1)
    assert upload_media(client, album_id, content=big).status_code == 413
    # MP4 video is accepted.
    resp = upload_media(client, album_id, filename="clip.mp4")
    assert resp.status_code == 201, resp.text
    assert resp.json()["media_type"] == "video"
    assert resp.json()["sort_order"] == 1
    assert db.query(AuditLog).filter_by(action="gallery_media.uploaded").count() == 2


def test_cover_single_and_sort_order(client, db):
    login_as(client, db, "content_editor", "ce@example.invalid")
    album = create_album(client)
    album_id = album["id"]
    first = upload_media(client, album_id, is_cover="true").json()
    second = upload_media(client, album_id, is_cover="true").json()
    detail = client.get(f"/api/v1/gallery/albums/{album_id}").json()
    covers = [m for m in detail["media"] if m["is_cover"]]
    assert len(covers) == 1
    assert covers[0]["id"] == second["id"]
    # Flip the cover back via PATCH; update captions + order.
    resp = client.patch(
        f"/api/v1/gallery/albums/{album_id}/media/{first['id']}",
        json={
            "is_cover": True,
            "caption_en": "First photo",
            "sort_order": 5,
        },
    )
    assert resp.status_code == 200, resp.text
    assert resp.json()["is_cover"] is True
    assert resp.json()["caption_en"] == "First photo"
    assert resp.json()["sort_order"] == 5
    detail = client.get(f"/api/v1/gallery/albums/{album_id}").json()
    assert len([m for m in detail["media"] if m["is_cover"]]) == 1
    row = (
        db.query(AuditLog)
        .filter_by(action="gallery_media.updated")
        .order_by(AuditLog.created_at.desc())
        .first()
    )
    changed = {c["field"]: c for c in row.details["changed"]}
    assert changed["is_cover"]["old_value"] is False
    assert changed["is_cover"]["new_value"] is True
    # Delete the media row.
    resp = client.delete(f"/api/v1/gallery/albums/{album_id}/media/{second['id']}")
    assert resp.status_code == 200, resp.text
    assert client.get(f"/api/v1/gallery/albums/{album_id}").json()["media_count"] == 1


def test_album_delete_guards(client, db):
    login_as(client, db, "content_editor", "ce@example.invalid")
    album = create_album(client)
    album_id = album["id"]
    upload_media(client, album_id)
    # Draft with media deletes (files go with it).
    resp = client.delete(f"/api/v1/gallery/albums/{album_id}")
    assert resp.status_code == 200, resp.text
    assert db.get(GalleryAlbum, album_id) is None
    # Published with media -> 409; published empty -> 200.
    album = create_album(client)
    album_id = album["id"]
    upload_media(client, album_id)
    client.patch(f"/api/v1/gallery/albums/{album_id}", json={"status": "published"})
    assert client.delete(f"/api/v1/gallery/albums/{album_id}").status_code == 409
    client.patch(f"/api/v1/gallery/albums/{album_id}", json={"status": "draft"})
    assert client.delete(f"/api/v1/gallery/albums/{album_id}").status_code == 200


def test_news_cover_upload(client, db):
    login_as(client, db, "content_editor", "ce@example.invalid")
    resp = client.post(
        "/api/v1/news",
        json={"title": "[MOCK] Cover News", "body": "[MOCK] body"},
    )
    article_id = resp.json()["id"]
    resp = client.post(
        f"/api/v1/news/{article_id}/cover",
        files={"file": ("cover.png", b"fake-png", "image/png")},
    )
    assert resp.status_code == 201, resp.text
    cover_url = resp.json()["cover_image_url"]
    assert cover_url.startswith("/api/v1/public/files/news/")
    client.cookies.clear()
    assert client.get(cover_url).status_code == 200
    # A video is not a cover photo.
    login_as(client, db, "content_editor", "ce@example.invalid")
    resp = client.post(
        f"/api/v1/news/{article_id}/cover",
        files={"file": ("clip.mp4", b"fake-mp4", "video/mp4")},
    )
    assert resp.status_code == 400, resp.text
    row = db.query(AuditLog).filter_by(action="news.cover_uploaded").one()
    assert row.details["slug"] == "mock-cover-news"


def test_gallery_rbac(client, db):
    # Member: 403 on read and write (no gallery permission).
    login_as(client, db, "member", "member@example.invalid")
    assert client.get("/api/v1/gallery/albums").status_code == 403
    assert client.post("/api/v1/gallery/albums", json={"title": "X"}).status_code == 403
    # Unauthenticated.
    client.cookies.clear()
    assert client.get("/api/v1/gallery/albums").status_code == 401
    # President has gallery.view only: read OK, write 403.
    login_as(client, db, "president", "pr@example.invalid")
    assert client.get("/api/v1/gallery/albums").status_code == 200
    assert client.post("/api/v1/gallery/albums", json={"title": "X"}).status_code == 403
    # WOC can manage.
    login_as(client, db, "website_operations_coordinator", "woc@example.invalid")
    assert (
        client.post(
            "/api/v1/gallery/albums", json={"title": "[MOCK] WOC Album"}
        ).status_code
        == 201
    )

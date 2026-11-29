"""Tests for the public read-only API (Phase 9 Step 1).

Runs against a throwaway PostgreSQL database (``sda_test_public``),
created and dropped by the fixture — never the development
database. The dev database user needs CREATEDB for this (local dev
only).

The module fixture seeds the database once. Tests add extra rows
through the same session the app reads from (``flush``, no commit)
and the fixture rolls them back, so tests cannot leak into each
other.
"""

from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session
from sqlalchemy.pool import NullPool

import app.db.models  # noqa: F401  (registers models with Base.metadata)
from app.core.config import get_settings
from app.db.base import Base
from app.db.models.content import (
    ContentStatus,
    Event,
    EventStatus,
    News,
    Notice,
)
from app.db.models.identity import Student
from app.db.models.reference import Department, District
from app.db.session import get_db
from app.main import app
from scripts.seed import run_seed

TEST_DB = "sda_test_public"

# Keys that must never appear in a public response.
FORBIDDEN_KEYS = {
    "phone",
    "email",
    "university_student_id",
    "district",
    "district_id",
    "upazila",
    "current_address",
    "permanent_address",
    "password_hash",
}


def _assert_no_forbidden_keys(payload: object) -> None:
    """Recursively check a decoded JSON body for restricted keys."""
    text_payload = json.dumps(payload)
    data = json.loads(text_payload)
    seen: set[str] = set()

    def walk(node: object) -> None:
        if isinstance(node, dict):
            seen.update(node.keys())
            for value in node.values():
                walk(value)
        elif isinstance(node, list):
            for value in node:
                walk(value)

    walk(data)
    leaked = seen & FORBIDDEN_KEYS
    assert not leaked, f"restricted keys leaked into a public response: {leaked}"


@pytest.fixture(scope="module")
def engine():
    """Create the throwaway database, build the schema, seed it."""
    settings = get_settings()
    base_url = settings.database_url.rsplit("/", 1)[0]
    admin = create_engine(f"{base_url}/postgres", isolation_level="AUTOCOMMIT")
    with admin.connect() as conn:
        conn.execute(text(f'DROP DATABASE IF EXISTS "{TEST_DB}"'))
        conn.execute(text(f'CREATE DATABASE "{TEST_DB}"'))
    admin.dispose()
    test_engine = create_engine(f"{base_url}/{TEST_DB}", poolclass=NullPool)
    Base.metadata.create_all(test_engine)
    with Session(test_engine) as session:
        run_seed(session)
    yield test_engine
    test_engine.dispose()
    admin = create_engine(f"{base_url}/postgres", isolation_level="AUTOCOMMIT")
    with admin.connect() as conn:
        conn.execute(text(f'DROP DATABASE IF EXISTS "{TEST_DB}"'))
    admin.dispose()


@pytest.fixture
def db(engine):
    """One session per test; extra rows are rolled back afterwards."""
    session = Session(engine)
    yield session
    session.rollback()
    session.close()


@pytest.fixture
def client(db):
    """Test client reading through the same session as the test."""
    app.dependency_overrides[get_db] = lambda: db
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()


def _add_notice(db, title, published):
    notice = Notice(
        title=title,
        body="[TEST] body",
        status=(ContentStatus.PUBLISHED if published else ContentStatus.DRAFT),
        published_at=datetime.now(timezone.utc) if published else None,
    )
    db.add(notice)
    db.flush()
    return notice


def _add_news(db, title, published):
    import re

    slug = re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")
    article = News(
        title=title,
        slug=slug,
        body="[TEST] body",
        status=(ContentStatus.PUBLISHED if published else ContentStatus.DRAFT),
        published_at=datetime.now(timezone.utc) if published else None,
    )
    db.add(article)
    db.flush()
    return article


def _add_event(db, title, status):
    import re

    slug = re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")
    event = Event(
        title=title,
        slug=slug,
        event_date=datetime.now(timezone.utc) + timedelta(days=10),
        location="[TEST] Campus",
        status=status,
    )
    db.add(event)
    db.flush()
    return event


def _add_student(db, name, student_id, consent=True, photo_consent=False):
    stats = db.query(Department).filter_by(name="Statistics").one()
    sylhet = db.query(District).filter_by(name="Sylhet").one()
    student = Student(
        full_name=name,
        department_id=stats.id,
        session="2022-23",
        district_id=sylhet.id,
        university_student_id=student_id,
        email=f"{student_id.lower()}@example.invalid",
        phone="+8801999999999",
        public_directory_consent=consent,
        profile_photo_consent=photo_consent,
        profile_photo_url=(
            "https://example.invalid/photo.jpg" if photo_consent else None
        ),
    )
    db.add(student)
    db.flush()
    return student


def test_home_returns_only_published_and_consented(client):
    response = client.get("/api/v1/public/home")
    assert response.status_code == 200
    body = response.json()
    _assert_no_forbidden_keys(body)
    # One published seed notice; one published seed event (future).
    assert len(body["notices"]) == 1
    assert body["notices"][0]["title"] == "[MOCK] Welcome Notice"
    assert len(body["events"]) == 1
    assert body["events"][0]["title"] == "[MOCK] Sample Orientation Event"
    # Current committee: 3 positions, but only the 2 consenting
    # members appear (the non-consenting student is hidden).
    committee = body["current_committee"]
    assert committee["name"] == "[MOCK] Executive Committee 2025-26"
    assert len(committee["positions"]) == 3
    shown = sum(len(p["members"]) for p in committee["positions"])
    assert shown == 2
    assert len(body["gallery_preview"]) == 1
    assert body["stats"] == {
        "students": 2,
        "members": 0,
        "events": 1,
        "committees": 1,
    }


def test_notices_hide_unpublished(client, db):
    hidden = _add_notice(db, "[TEST] Draft notice", published=False)
    response = client.get("/api/v1/public/notices")
    assert response.status_code == 200
    body = response.json()
    assert body["total"] == 1
    assert all(item["title"] != "[TEST] Draft notice" for item in body["items"])
    _assert_no_forbidden_keys(body)
    assert client.get(f"/api/v1/public/notices/{hidden.id}").status_code == 404
    published_id = body["items"][0]["id"]
    detail = client.get(f"/api/v1/public/notices/{published_id}")
    assert detail.status_code == 200
    assert "body" in detail.json()
    assert detail.json()["pdf_url"] is None or isinstance(detail.json()["pdf_url"], str)


def test_news_hide_unpublished(client, db):
    hidden = _add_news(db, "[TEST] Draft news", published=False)
    response = client.get("/api/v1/public/news")
    assert response.status_code == 200
    body = response.json()
    assert body["total"] == 1
    assert all(item["title"] != "[TEST] Draft news" for item in body["items"])
    _assert_no_forbidden_keys(body)
    assert client.get(f"/api/v1/public/news/{hidden.id}").status_code == 404


def test_events_hide_draft_and_cancelled(client, db):
    draft = _add_event(db, "[TEST] Draft event", EventStatus.DRAFT)
    cancelled = _add_event(db, "[TEST] Cancelled event", EventStatus.CANCELLED)
    response = client.get("/api/v1/public/events")
    assert response.status_code == 200
    body = response.json()
    assert body["total"] == 1
    titles = [item["title"] for item in body["items"]]
    assert "[TEST] Draft event" not in titles
    assert "[TEST] Cancelled event" not in titles
    _assert_no_forbidden_keys(body)
    assert client.get(f"/api/v1/public/events/{draft.id}").status_code == 404
    assert client.get(f"/api/v1/public/events/{cancelled.id}").status_code == 404


def test_students_only_consenting_and_no_sensitive_fields(client, db):
    _add_student(db, "[TEST] No Consent", "TEST-000", consent=False)
    _add_student(
        db, "[TEST] Photo Consent", "TEST-001", consent=True, photo_consent=True
    )
    response = client.get("/api/v1/public/students")
    assert response.status_code == 200
    body = response.json()
    assert body["total"] == 3
    names = [item["full_name"] for item in body["items"]]
    assert "[TEST] No Consent" not in names
    assert "[TEST] Photo Consent" in names
    assert "[MOCK] Test Student 2" not in names
    _assert_no_forbidden_keys(body)
    by_name = {item["full_name"]: item for item in body["items"]}
    # No photo consent -> no photo URL, even though the row has none.
    assert by_name["[MOCK] Test Student 1"]["photo_url"] is None
    # Photo consent -> the photo URL is shown.
    assert (
        by_name["[TEST] Photo Consent"]["photo_url"]
        == "https://example.invalid/photo.jpg"
    )
    # Current committee position is shown for consenting members.
    assert by_name["[MOCK] Test Student 1"]["committee_position"] == "President"
    assert by_name["[MOCK] Test Alumnus 1"]["committee_position"] == "Treasurer"
    # Only the approved public keys are present.
    assert set(by_name["[MOCK] Test Student 1"].keys()) == {
        "id",
        "full_name",
        "full_name_bn",
        "department",
        "session",
        "status",
        "committee_position",
        "photo_url",
    }


def test_students_filters(client):
    response = client.get("/api/v1/public/students?department=STAT")
    assert response.status_code == 200
    assert response.json()["total"] == 2
    response = client.get("/api/v1/public/students?status=alumni")
    assert response.status_code == 200
    assert response.json()["total"] == 1
    assert response.json()["items"][0]["full_name"] == "[MOCK] Test Alumnus 1"
    response = client.get("/api/v1/public/students?session=2020-21")
    assert response.status_code == 200
    assert response.json()["total"] == 1
    response = client.get("/api/v1/public/students?department=NOPE")
    assert response.status_code == 200
    assert response.json()["total"] == 0


def test_committees_hide_nonconsenting_members(client):
    response = client.get("/api/v1/public/committees")
    assert response.status_code == 200
    body = response.json()
    assert body["total"] == 1
    _assert_no_forbidden_keys(body)
    committee = body["items"][0]
    shown = sum(len(p["members"]) for p in committee["positions"])
    assert shown == 2
    detail = client.get(f"/api/v1/public/committees/{committee['id']}")
    assert detail.status_code == 200
    titles = {
        p["title"]: [m["full_name"] for m in p["members"]]
        for p in detail.json()["positions"]
    }
    assert titles["President"] == ["[MOCK] Test Student 1"]
    assert titles["General Secretary"] == []
    assert titles["Treasurer"] == ["[MOCK] Test Alumnus 1"]


def test_pagination(client, db):
    for i in range(3):
        _add_notice(db, f"[TEST] Notice {i}", published=True)
    page1 = client.get("/api/v1/public/notices?limit=2")
    assert page1.status_code == 200
    assert page1.json()["total"] == 4
    assert page1.json()["limit"] == 2
    assert len(page1.json()["items"]) == 2
    page2 = client.get("/api/v1/public/notices?limit=2&offset=2")
    assert page2.status_code == 200
    assert len(page2.json()["items"]) == 2
    assert page2.json()["offset"] == 2
    # limit is capped at 50.
    capped = client.get("/api/v1/public/notices?limit=100")
    assert capped.status_code == 200
    assert capped.json()["limit"] == 50
    # Invalid values are rejected by validation.
    assert client.get("/api/v1/public/notices?limit=0").status_code == 422
    assert client.get("/api/v1/public/notices?offset=-1").status_code == 422


def test_gallery_and_reference(client):
    albums = client.get("/api/v1/public/gallery/albums")
    assert albums.status_code == 200
    body = albums.json()
    assert body["total"] == 1
    album = body["items"][0]
    assert album["media_count"] == 1
    assert album["cover_file_url"] is not None
    detail = client.get(f"/api/v1/public/gallery/albums/{album['id']}")
    assert detail.status_code == 200
    assert len(detail.json()["media"]) == 1
    assert detail.json()["media"][0]["media_type"] == "photo"
    districts = client.get("/api/v1/public/reference/districts")
    assert districts.status_code == 200
    assert [d["name"] for d in districts.json()["items"]] == [
        "Habiganj",
        "Maulvibazar",
        "Sunamganj",
        "Sylhet",
    ]
    departments = client.get("/api/v1/public/reference/departments")
    assert departments.status_code == 200
    codes = {d["code"] for d in departments.json()["items"]}
    # Phase 17 Step 2 — the full 25-department JKKNIU list.
    assert codes == {
        "BAN",
        "ENG",
        "TPS",
        "MUS",
        "FMS",
        "PHI",
        "HIS",
        "CSE",
        "EEE",
        "ESE",
        "STAT",
        "AIS",
        "FIN",
        "HRM",
        "MGT",
        "MKT",
        "ECO",
        "PAG",
        "LGUD",
        "FOL",
        "ANT",
        "POP",
        "SOC",
        "FAR",
        "LAW",
    }
    assert len(codes) == 25

"""Seed script (Phase 7 Step 2).

Fills a freshly migrated database with reference data and clearly
marked mock content for development and testing.

Idempotent: every row is looked up by its unique key first and only
created when missing, so running the script twice (or ten times)
creates no duplicates and never crashes.

What it seeds:
- 4 Sylhet Division districts (Phase 1 eligibility).
- A starter set of 4 JKKNIU departments — confirm the full list
  before any real data import (Phase 10).
- The 9 RBAC roles (Phase 2) and the final permission matrix
  (Phase 8 Step 2), with role assignments synced on every run —
  assignments removed from the matrix are removed from the DB too.
- Mock students, memberships, committee, notice, news, event and
  gallery rows — every one marked ``[MOCK]``, with fake ``.invalid``
  emails and ``MOCK-`` IDs. No real person's name is used anywhere.

What it does NOT seed:
- Users / passwords. Admin accounts are created in Phase 8, where
  the password is set securely. Never put a password in seed data.

Run from ``backend/`` after ``alembic upgrade head``:

    .venv/bin/python -m scripts.seed
"""

from __future__ import annotations

import logging
from datetime import date, datetime, timezone

from sqlalchemy.orm import Session

from app.db.models.access import Permission, Role, RolePermission
from app.db.models.committee import (
    Committee,
    CommitteeMember,
    CommitteePosition,
)
from app.db.models.content import (
    ContentStatus,
    Event,
    EventRegistration,
    EventStatus,
    GalleryAlbum,
    GalleryAlbumStatus,
    GalleryMedia,
    News,
    Notice,
)
from app.db.models.identity import Student, StudentStatus
from app.db.models.membership import (
    Membership,
    MembershipDocument,
    MembershipDocumentType,
    MembershipStatus,
)
from app.db.models.reference import Department, District
from app.db.session import SessionLocal

logger = logging.getLogger("sda.seed")

# ---------------------------------------------------------------------------
# Reference data
# ---------------------------------------------------------------------------

DISTRICTS = [
    ("Sylhet", "সিলেট"),
    ("Maulvibazar", "মৌলভীবাজার"),
    ("Sunamganj", "সুনামগঞ্জ"),
    ("Habiganj", "হবিগঞ্জ"),
]

# Full JKKNIU list (Phase 17 Step 2): 25 departments under
# 6 faculties, confirmed by the Founder — EEE (not ECE) in
# Science & Engineering, and NO Mathematics department.
DEPARTMENTS = [
    # Faculty of Arts
    ("Bangla Language and Literature", "বাংলা ভাষা ও সাহিত্য", "BAN"),
    ("English Language and Literature", "ইংরেজি ভাষা ও সাহিত্য", "ENG"),
    ("Theatre and Performance Studies", "থিয়েটার অ্যান্ড পারফরম্যান্স স্টাডিজ", "TPS"),
    ("Music", "সংগীত", "MUS"),
    ("Film & Media Studies", "ফিল্ম অ্যান্ড মিডিয়া স্টাডিজ", "FMS"),
    ("Philosophy", "দর্শন", "PHI"),
    ("History", "ইতিহাস", "HIS"),
    # Faculty of Science and Engineering
    ("Computer Science and Engineering", "কম্পিউটার সায়েন্স অ্যান্ড ইঞ্জিনিয়ারিং", "CSE"),
    (
        "Electrical and Electronic Engineering",
        "ইলেকট্রিক্যাল অ্যান্ড ইলেকট্রনিক ইঞ্জিনিয়ারিং",
        "EEE",
    ),
    ("Environmental Science & Engineering", "এনভায়রনমেন্টাল সায়েন্স অ্যান্ড ইঞ্জিনিয়ারিং", "ESE"),
    ("Statistics", "পরিসংখ্যান", "STAT"),
    # Faculty of Business Administration
    ("Accounting and Information Systems", "অ্যাকাউন্টিং অ্যান্ড ইনফরমেশন সিস্টেমস", "AIS"),
    ("Finance and Banking", "ফাইন্যান্স অ্যান্ড ব্যাংকিং", "FIN"),
    ("Human Resource Management", "মানবসম্পদ ব্যবস্থাপনা", "HRM"),
    ("Management", "ব্যবস্থাপনা", "MGT"),
    ("Marketing", "বিপণন", "MKT"),
    # Faculty of Social Science
    ("Economics", "অর্থনীতি", "ECO"),
    ("Public Administration & Governance Studies", "লোকপ্রশাসন ও সুশাসন অধ্যয়ন", "PAG"),
    ("Local Government and Urban Development", "স্থানীয় সরকার ও নগর উন্নয়ন", "LGUD"),
    ("Folklore", "ফোকলোর", "FOL"),
    ("Anthropology", "নৃবিজ্ঞান", "ANT"),
    ("Population Sciences", "জনসংখ্যা বিজ্ঞান", "POP"),
    ("Sociology", "সমাজবিজ্ঞান", "SOC"),
    # Faculty of Fine Arts
    ("Fine Arts", "চারুকলা", "FAR"),
    # Faculty of Law
    ("Law & Justice", "আইন ও বিচার", "LAW"),
]

# The nine RBAC roles (Phase 2, OD-09 adds Member as the 9th).
ROLES = [
    ("super_admin", "Super Admin", "Full control over the system."),
    ("president", "President", "Association president."),
    ("general_secretary", "General Secretary", "Association general secretary."),
    (
        "website_operations_coordinator",
        "Website Operations Coordinator",
        "Runs day-to-day website operations.",
    ),
    ("student_data_manager", "Student/Data Manager", "Manages student records."),
    ("content_editor", "Content Editor", "Publishes notices, news and gallery."),
    ("event_manager", "Event Manager", "Manages events and registrations."),
    ("technical_team", "Technical Team", "Technical maintenance and support."),
    ("member", "Member", "Logged-in member (OD-09 minimal login)."),
]

# Starter permission set, named resource.action (Phase 2).
PERMISSIONS = [
    "students.view",
    "students.create",
    "students.edit",
    "memberships.view",
    "memberships.review",
    "committees.view",
    "committees.manage",
    "events.view",
    "events.create",
    "events.edit",
    "notices.view",
    "notices.create",
    "notices.edit",
    "news.view",
    "news.create",
    "news.edit",
    "gallery.view",
    "gallery.manage",
    "users.manage",
    "roles.assign",
    "admin.reports",
    "contact_messages.view",
]

# Final role -> permission matrix (Phase 8 Step 2).
# Cross-checked against Phase 2/3: committee positions are managed
# by SA, PR, GS (committees.manage); contact messages are visible
# to SA, GS, WOC only (contact_messages.view) — the President does
# not get it. The Member role (OD-09) has students.view only.
ROLE_PERMISSIONS = {
    "super_admin": PERMISSIONS,  # every permission
    "president": [
        "students.view",
        "memberships.view",
        "committees.view",
        "committees.manage",
        "events.view",
        "events.create",
        "events.edit",
        "notices.view",
        "notices.create",
        "notices.edit",
        "news.view",
        "news.create",
        "news.edit",
        "gallery.view",
        "admin.reports",
    ],
    "general_secretary": [
        "students.view",
        "memberships.view",
        "memberships.review",
        "committees.view",
        "committees.manage",
        "events.view",
        "events.create",
        "events.edit",
        "notices.view",
        "notices.create",
        "notices.edit",
        "news.view",
        "news.create",
        "news.edit",
        "gallery.view",
        "admin.reports",
        "contact_messages.view",
    ],
    "website_operations_coordinator": [
        "events.view",
        "events.create",
        "events.edit",
        "notices.view",
        "notices.create",
        "notices.edit",
        "news.view",
        "news.create",
        "news.edit",
        "gallery.view",
        "gallery.manage",
        "contact_messages.view",
    ],
    "student_data_manager": [
        "students.view",
        "students.create",
        "students.edit",
        "memberships.view",
        "memberships.review",
    ],
    "content_editor": [
        "notices.view",
        "notices.create",
        "notices.edit",
        "news.view",
        "news.create",
        "news.edit",
        "gallery.view",
        "gallery.manage",
    ],
    "event_manager": [
        "events.view",
        "events.create",
        "events.edit",
        "gallery.view",
    ],
    "technical_team": [
        "events.view",
        "notices.view",
        "news.view",
        "gallery.view",
        "admin.reports",
    ],
    "member": ["students.view"],
}


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def get_or_create(session: Session, model, filters: dict, defaults: dict):
    """Return the row matching ``filters``, creating it if missing.

    This is what makes the script idempotent: a second run finds the
    row created by the first run and skips the insert.
    """
    row = session.query(model).filter_by(**filters).one_or_none()
    if row is not None:
        return row, False
    row = model(**{**filters, **defaults})
    session.add(row)
    session.flush()
    return row, True


def sync_role_permissions(
    session: Session, roles: dict, permissions: dict
) -> dict[str, int]:
    """Sync role -> permission assignments with ROLE_PERMISSIONS.

    Creates missing assignments and removes assignments that are no
    longer in the matrix, so a changed matrix is applied by re-running
    the seed instead of leaving stale permissions behind. Returns
    how many rows were created and removed.
    """
    created = removed = 0
    for role_name, permission_names in ROLE_PERMISSIONS.items():
        role = roles[role_name]
        desired = {permissions[name].id for name in permission_names}
        existing = session.query(RolePermission).filter_by(role_id=role.id).all()
        for row in existing:
            if row.permission_id not in desired:
                session.delete(row)
                removed += 1
        have = {row.permission_id for row in existing}
        for permission_id in desired - have:
            session.add(RolePermission(role_id=role.id, permission_id=permission_id))
            created += 1
    session.flush()
    return {
        "role_permissions_created": created,
        "role_permissions_removed": removed,
    }


def seed_departments(session: Session) -> dict[str, int]:
    """Seed the full 25-department list, matched by ``code``.

    Unlike ``get_or_create`` (match by name, never updates), this
    renames a department when its official name changed — the old
    seed stored ``English`` for code ENG; the full list renames it
    to ``English Language and Literature`` instead of creating a
    duplicate row. Returns ``{created, updated}``.
    """
    created = updated = 0
    for name, name_bn, code in DEPARTMENTS:
        row = session.query(Department).filter_by(code=code).one_or_none()
        if row is None:
            session.add(Department(name=name, name_bn=name_bn, code=code))
            created += 1
        elif row.name != name or row.name_bn != name_bn:
            row.name = name
            row.name_bn = name_bn
            updated += 1
    session.flush()
    return {"departments_created": created, "departments_updated": updated}


def seed_reference(session: Session) -> dict[str, int]:
    """Seed districts, departments, roles, permissions, assignments."""
    counts = {"districts": 0, "departments": 0, "roles": 0, "permissions": 0}
    for name, name_bn in DISTRICTS:
        _, created = get_or_create(
            session, District, {"name": name}, {"name_bn": name_bn}
        )
        counts["districts"] += created
    dept_counts = seed_departments(session)
    counts["departments"] += dept_counts["departments_created"]
    roles = {}
    for name, display_name, description in ROLES:
        role, created = get_or_create(
            session,
            Role,
            {"name": name},
            {"display_name": display_name, "description": description},
        )
        roles[name] = role
        counts["roles"] += created
    permissions = {}
    for name in PERMISSIONS:
        permission, created = get_or_create(session, Permission, {"name": name}, {})
        permissions[name] = permission
        counts["permissions"] += created
    counts.update(sync_role_permissions(session, roles, permissions))
    return counts


def seed_mock_content(session: Session) -> dict[str, int]:
    """Seed clearly marked mock students, committee, content rows."""
    counts: dict[str, int] = {}
    stats = session.query(Department).filter_by(name="Statistics").one()
    sylhet = session.query(District).filter_by(name="Sylhet").one()
    moulvibazar = session.query(District).filter_by(name="Maulvibazar").one()

    mock_students = [
        {
            "full_name": "[MOCK] Test Student 1",
            "department_id": stats.id,
            "session": "2020-21",
            "district_id": sylhet.id,
            "university_student_id": "MOCK-2020-001",
            "email": "mock-student-1@example.invalid",
            "phone": "+8801000000001",
            "status": StudentStatus.CURRENT,
            "public_directory_consent": True,
            "profile_photo_consent": False,
        },
        {
            "full_name": "[MOCK] Test Student 2",
            "department_id": stats.id,
            "session": "2021-22",
            "district_id": moulvibazar.id,
            "university_student_id": "MOCK-2021-002",
            "email": "mock-student-2@example.invalid",
            "phone": "+8801000000002",
            "status": StudentStatus.CURRENT,
            "public_directory_consent": False,
            "profile_photo_consent": False,
        },
        {
            "full_name": "[MOCK] Test Alumnus 1",
            "department_id": stats.id,
            "session": "2019-20",
            "district_id": sylhet.id,
            "university_student_id": "MOCK-2019-003",
            "email": "mock-alumnus-1@example.invalid",
            "phone": "+8801000000003",
            "status": StudentStatus.ALUMNI,
            "public_directory_consent": True,
            "profile_photo_consent": True,
        },
    ]
    students = []
    for data in mock_students:
        student, created = get_or_create(
            session,
            Student,
            {"university_student_id": data["university_student_id"]},
            data,
        )
        students.append(student)
        counts["students"] = counts.get("students", 0) + created

    # Memberships: one pending, one rejected (rejected may repeat).
    membership, created = get_or_create(
        session,
        Membership,
        {"application_id": "MOCK-2026-0001"},
        {
            "student_id": students[0].id,
            "status": MembershipStatus.PENDING,
            "applied_at": datetime(2026, 11, 29, tzinfo=timezone.utc),
        },
    )
    counts["memberships"] = counts.get("memberships", 0) + created
    _, created = get_or_create(
        session,
        Membership,
        {"application_id": "MOCK-2026-0002"},
        {
            "student_id": students[1].id,
            "status": MembershipStatus.REJECTED,
            "applied_at": datetime(2026, 11, 29, tzinfo=timezone.utc),
            "rejection_reason": "[MOCK] Sample rejection for testing.",
        },
    )
    counts["memberships"] = counts.get("memberships", 0) + created
    _, created = get_or_create(
        session,
        MembershipDocument,
        {
            "membership_id": membership.id,
            "document_type": MembershipDocumentType.STUDENT_ID,
        },
        {
            "file_url": "https://example.invalid/mock-student-id.pdf",
            "file_name": "mock-student-id.pdf",
            "file_size": 12345,
        },
    )
    counts["membership_documents"] = counts.get("membership_documents", 0) + created

    # Committee with three positions, filled by the mock students.
    committee, created = get_or_create(
        session,
        Committee,
        {"name": "[MOCK] Executive Committee 2025-26"},
        {
            "name_bn": "[MOCK] কার্যনির্বাহী কমিটি ২০২৫-২৬",
            "term_start": date(2025, 10, 21),
            "term_end": date(2026, 12, 31),
            "is_current": True,
            "description": "[MOCK] Sample committee for development testing only.",
        },
    )
    counts["committees"] = counts.get("committees", 0) + created
    positions = []
    for title, title_bn, member in [
        ("President", "সভাপতি", students[0]),
        ("General Secretary", "সাধারণ সম্পাদক", students[1]),
        ("Treasurer", "কোষাধ্যক্ষ", students[2]),
    ]:
        position, created = get_or_create(
            session,
            CommitteePosition,
            {"committee_id": committee.id, "title": title},
            {"title_bn": title_bn, "max_members": 1, "sort_order": len(positions)},
        )
        positions.append((position, member))
        counts["committee_positions"] = counts.get("committee_positions", 0) + created
    for position, member in positions:
        _, created = get_or_create(
            session,
            CommitteeMember,
            {"committee_id": committee.id, "student_id": member.id},
            {"position_id": position.id},
        )
        counts["committee_members"] = counts.get("committee_members", 0) + created

    event, created = get_or_create(
        session,
        Event,
        {"title": "[MOCK] Sample Orientation Event"},
        {
            "title_bn": "[MOCK] নমুনা নবীনবরণ অনুষ্ঠান",
            "slug": "mock-sample-orientation-event",
            "description": "[MOCK] Sample event for development testing only.",
            "description_bn": "[MOCK] শুধু ডেভেলপমেন্ট পরীক্ষার জন্য নমুনা ইভেন্ট।",
            "event_date": datetime(2026, 12, 15, 10, 0, tzinfo=timezone.utc),
            "end_time": datetime(2026, 12, 15, 13, 0, tzinfo=timezone.utc),
            "location": "[MOCK] JKKNIU Campus",
            "status": EventStatus.PUBLISHED,
            "registration_open": True,
            "max_participants": 100,
        },
    )
    counts["events"] = counts.get("events", 0) + created
    _, created = get_or_create(
        session,
        EventRegistration,
        {"event_id": event.id, "student_id": students[0].id},
        {},
    )
    counts["event_registrations"] = counts.get("event_registrations", 0) + created

    _, created = get_or_create(
        session,
        Notice,
        {"title": "[MOCK] Welcome Notice"},
        {
            "title_bn": "[MOCK] স্বাগতম নোটিশ",
            "body": "[MOCK] This is sample data for development testing only.",
            "status": ContentStatus.PUBLISHED,
            "category": "general",
            "published_at": datetime(2026, 11, 29, tzinfo=timezone.utc),
        },
    )
    counts["notices"] = counts.get("notices", 0) + created
    _, created = get_or_create(
        session,
        News,
        {"title": "[MOCK] Sample News Article"},
        {
            "title_bn": "[MOCK] নমুনা সংবাদ",
            "slug": "mock-sample-news-article",
            "body": "[MOCK] This is sample data for development testing only.",
            "status": ContentStatus.PUBLISHED,
            "published_at": datetime(2026, 11, 29, tzinfo=timezone.utc),
        },
    )
    counts["news"] = counts.get("news", 0) + created

    album, created = get_or_create(
        session,
        GalleryAlbum,
        {"title": "[MOCK] Sample Gallery Album"},
        {
            "title_bn": "[MOCK] নমুনা গ্যালারি অ্যালবাম",
            "description": "[MOCK] Sample album for development testing only.",
            "status": GalleryAlbumStatus.PUBLISHED,
            "event_id": event.id,
        },
    )
    counts["gallery_albums"] = counts.get("gallery_albums", 0) + created
    _, created = get_or_create(
        session,
        GalleryMedia,
        {"album_id": album.id},
        {"file_url": "https://example.invalid/mock-photo.jpg"},
    )
    counts["gallery_media"] = counts.get("gallery_media", 0) + created
    return counts


def run_seed(session: Session) -> dict[str, int]:
    """Run the whole seed. Returns how many rows were created per table."""
    counts = {}
    counts.update(seed_reference(session))
    counts.update(seed_mock_content(session))
    session.commit()
    created = {k: v for k, v in counts.items() if v}
    skipped = {k: v for k, v in counts.items() if not v}
    logger.info("Seed created rows: %s", created or "none (already seeded)")
    logger.info("Seed skipped (already present): %s", skipped or "none")
    return counts


def main() -> None:
    """Entry point: ``python -m scripts.seed`` from backend/.

    ``--departments-only`` seeds just the 25 departments (used to
    sync Neon after the Phase 17 mock cleanup, without recreating
    any mock students, memberships or content).
    """
    import argparse

    parser = argparse.ArgumentParser(description="Seed the SDA database.")
    parser.add_argument(
        "--departments-only",
        action="store_true",
        help="Seed only the 25 JKKNIU departments.",
    )
    args = parser.parse_args()
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
    )
    session = SessionLocal()
    try:
        if args.departments_only:
            counts = seed_departments(session)
            session.commit()
            logger.info("Departments seeded: %s", counts)
        else:
            run_seed(session)
    finally:
        session.close()


if __name__ == "__main__":
    main()

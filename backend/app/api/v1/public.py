"""Public read-only API (Phase 9 Step 1).

No login required. Only published / consented data is ever returned:

- Notices and news: only ``status == published`` rows.
- Events: only ``published`` / ``ongoing`` / ``completed`` — drafts
  and cancelled events are hidden (a 404, so their existence is
  not revealed either).
- Students: only ``public_directory_consent=True`` rows, and only
  the approved public fields — full name, department, session,
  current/alumni status, current committee position, and a photo
  only when ``profile_photo_consent=True``.
- Restricted student data — phone, email, university student ID,
  district, upazila, addresses — never appears in any response
  here, and there is no district filter (district is restricted
  data, Phase 0 decision).

List endpoints are paginated (``limit`` 1–50, default 20;
``offset`` >= 0, default 0) and answer
``{"total", "limit", "offset", "items"}``.
"""

from __future__ import annotations

from datetime import datetime, timezone
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import FileResponse
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.api.v1.students import EMAIL_PATTERN
from app.core.rate_limit import check_rate_limit
from app.db.models.committee import (
    Committee,
    CommitteeMember,
    CommitteePosition,
    CommitteeType,
)
from app.db.models.contact import ContactMessage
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
    RegistrationStatus,
)
from app.db.models.identity import Student
from app.db.models.membership import Membership, MembershipStatus
from app.db.models.reference import Department, District
from app.db.session import get_db

router = APIRouter(prefix="/public", tags=["public"])

# Contact form spam guard: 5 messages per hour per IP.
CONTACT_RATE_LIMIT = 5
CONTACT_RATE_WINDOW_SECONDS = 3600

# Event statuses the public may see. Drafts were never published;
# cancelled events are withdrawn.
PUBLIC_EVENT_STATUSES = (
    EventStatus.PUBLISHED,
    EventStatus.ONGOING,
    EventStatus.COMPLETED,
)


MAX_PAGE_SIZE = 50


def _clamp_limit(limit: int) -> int:
    """Public lists never return more than 50 rows at once."""
    return min(limit, MAX_PAGE_SIZE)


def _page(items: list, total: int, limit: int, offset: int) -> dict:
    """Standard paginated list body."""
    return {"total": total, "limit": limit, "offset": offset, "items": items}


def _notice_out(notice: Notice, detail: bool = False) -> dict:
    """Public shape of a notice — no internal fields."""
    body: dict = {
        "id": notice.id,
        "title": notice.title,
        "title_bn": notice.title_bn,
        "status": notice.status.value,
        "is_pinned": notice.is_pinned,
        "category": notice.category,
        "published_at": notice.published_at,
    }
    if detail:
        body["body"] = notice.body
        body["body_bn"] = notice.body_bn
        body["pdf_url"] = notice.pdf_url
    return body


def _news_out(article: News, detail: bool = False) -> dict:
    """Public shape of a news article — no internal fields."""
    body: dict = {
        "id": article.id,
        "title": article.title,
        "title_bn": article.title_bn,
        "slug": article.slug,
        "status": article.status.value,
        "published_at": article.published_at,
        "cover_image_url": article.cover_image_url,
    }
    if detail:
        body["body"] = article.body
        body["body_bn"] = article.body_bn
    return body


def _event_out(event: Event, db: Session, detail: bool = False) -> dict:
    """Public shape of an event — no internal fields.

    ``registrations_count`` is the number of active participants
    (registered + attended) — a bare count, never any
    participant's personal information.
    """
    registrations_count = (
        db.query(func.count(EventRegistration.id))
        .filter(
            EventRegistration.event_id == event.id,
            EventRegistration.status.in_(
                (
                    RegistrationStatus.REGISTERED,
                    RegistrationStatus.ATTENDED,
                )
            ),
        )
        .scalar()
    )
    body: dict = {
        "id": event.id,
        "title": event.title,
        "title_bn": event.title_bn,
        "event_date": event.event_date,
        "location": event.location,
        "status": event.status.value,
        "cover_image_url": event.cover_image_url,
        "registrations_count": registrations_count,
    }
    if detail:
        body["description"] = event.description
        body["registration_open"] = event.registration_open
        body["max_participants"] = event.max_participants
    return body


def _current_position_titles(db: Session) -> dict[UUID, str]:
    """Student id -> current committee position title (public only)."""
    rows = (
        db.query(CommitteeMember.student_id, CommitteePosition.title)
        .join(
            CommitteePosition,
            CommitteePosition.id == CommitteeMember.position_id,
        )
        .join(Committee, Committee.id == CommitteeMember.committee_id)
        .join(Student, Student.id == CommitteeMember.student_id)
        .filter(
            Committee.is_current.is_(True),
            Student.public_directory_consent.is_(True),
            Student.is_active.is_(True),
        )
        .all()
    )
    return {student_id: title for student_id, title in rows}


def _student_out(
    student: Student, department_name: str, position_title: str | None
) -> dict:
    """Public shape of a student.

    Only the Phase 0 approved public fields. The photo URL is
    included only when the student consented to a public photo.
    """
    return {
        "id": student.id,
        "full_name": student.full_name,
        "full_name_bn": student.full_name_bn,
        "department": department_name,
        "session": student.session,
        "status": student.status.value,
        "committee_position": position_title,
        "photo_url": (
            student.profile_photo_url if student.profile_photo_consent else None
        ),
    }


def _committee_out(db: Session, committee: Committee) -> dict:
    """Public shape of a committee, with positions and members.

    Only consenting students appear as members, with public fields
    only; a photo only when the member consented to a public photo.
    """
    positions = (
        db.query(CommitteePosition)
        .filter_by(committee_id=committee.id)
        .order_by(CommitteePosition.sort_order)
        .all()
    )
    members = (
        db.query(CommitteeMember)
        .join(Student, Student.id == CommitteeMember.student_id)
        .filter(
            CommitteeMember.committee_id == committee.id,
            Student.public_directory_consent.is_(True),
            Student.is_active.is_(True),
        )
        .all()
    )
    members_by_position: dict[UUID, list[dict]] = {}
    for member in members:
        student = member.student
        members_by_position.setdefault(member.position_id, []).append(
            {
                "full_name": student.full_name,
                "full_name_bn": student.full_name_bn,
                "department": student.department.name,
                "session": student.session,
                "photo_url": (
                    student.profile_photo_url if student.profile_photo_consent else None
                ),
            }
        )
    return {
        "id": committee.id,
        "name": committee.name,
        "name_bn": committee.name_bn,
        "committee_type": committee.committee_type.value,
        "term_start": committee.term_start,
        "term_end": committee.term_end,
        "is_current": committee.is_current,
        "description": committee.description,
        "positions": [
            {
                "id": position.id,
                "title": position.title,
                "title_bn": position.title_bn,
                "members": members_by_position.get(position.id, []),
            }
            for position in positions
        ],
    }


@router.get("/home")
def get_home(db: Session = Depends(get_db)) -> dict:
    """Everything the homepage needs, in one call."""
    notices = (
        db.query(Notice)
        .filter(Notice.status == ContentStatus.PUBLISHED)
        .order_by(
            Notice.is_pinned.desc(),
            Notice.published_at.desc().nulls_last(),
            Notice.created_at.desc(),
        )
        .limit(5)
        .all()
    )
    now = datetime.now(timezone.utc)
    events = (
        db.query(Event)
        .filter(
            Event.status.in_((EventStatus.PUBLISHED, EventStatus.ONGOING)),
            Event.event_date >= now,
        )
        .order_by(Event.event_date.asc())
        .limit(3)
        .all()
    )
    # The homepage shows the current Executive committee. Since
    # is_current is per committee_type, an Advisory council may be
    # current at the same time — prefer the executive one.
    current = (
        db.query(Committee)
        .filter(
            Committee.is_current.is_(True),
            Committee.committee_type == CommitteeType.EXECUTIVE,
        )
        .first()
    )
    if current is None:
        current = db.query(Committee).filter(Committee.is_current.is_(True)).first()
    gallery_preview = (
        db.query(GalleryMedia)
        .join(GalleryAlbum, GalleryAlbum.id == GalleryMedia.album_id)
        .filter(GalleryAlbum.status == GalleryAlbumStatus.PUBLISHED)
        .order_by(GalleryMedia.is_cover.desc(), GalleryMedia.sort_order.asc())
        .limit(4)
        .all()
    )
    stats = {
        "students": db.query(func.count(Student.id))
        .filter(
            Student.public_directory_consent.is_(True),
            Student.is_active.is_(True),
        )
        .scalar(),
        "members": db.query(func.count(Membership.id))
        .filter(Membership.status == MembershipStatus.ACTIVE)
        .scalar(),
        "events": db.query(func.count(Event.id))
        .filter(Event.status.in_(PUBLIC_EVENT_STATUSES))
        .scalar(),
        "committees": db.query(func.count(Committee.id)).scalar(),
    }
    return {
        "notices": [_notice_out(notice) for notice in notices],
        "events": [_event_out(event, db) for event in events],
        "current_committee": (
            _committee_out(db, current) if current is not None else None
        ),
        "gallery_preview": [
            {
                "id": media.id,
                "media_type": media.media_type.value,
                "file_url": media.file_url,
                "caption": media.caption,
                "album_title": media.album.title,
            }
            for media in gallery_preview
        ],
        "stats": stats,
    }


@router.get("/notices")
def list_notices(
    limit: int = Query(20, ge=1),
    offset: int = Query(0, ge=0),
    db: Session = Depends(get_db),
) -> dict:
    """Published notices, newest first."""
    limit = _clamp_limit(limit)
    query = db.query(Notice).filter(Notice.status == ContentStatus.PUBLISHED)
    total = query.count()
    rows = (
        query.order_by(
            Notice.is_pinned.desc(),
            Notice.published_at.desc().nulls_last(),
            Notice.created_at.desc(),
        )
        .limit(limit)
        .offset(offset)
        .all()
    )
    return _page([_notice_out(row) for row in rows], total, limit, offset)


@router.get("/notices/{notice_id}")
def get_notice(notice_id: UUID, db: Session = Depends(get_db)) -> dict:
    """One published notice. Unpublished ids answer 404."""
    notice = (
        db.query(Notice)
        .filter(Notice.id == notice_id, Notice.status == ContentStatus.PUBLISHED)
        .first()
    )
    if notice is None:
        raise HTTPException(status_code=404, detail="Notice not found.")
    return _notice_out(notice, detail=True)


@router.get("/news")
def list_news(
    limit: int = Query(20, ge=1),
    offset: int = Query(0, ge=0),
    db: Session = Depends(get_db),
) -> dict:
    """Published news articles, newest first."""
    limit = _clamp_limit(limit)
    query = db.query(News).filter(News.status == ContentStatus.PUBLISHED)
    total = query.count()
    rows = (
        query.order_by(News.published_at.desc().nulls_last(), News.created_at.desc())
        .limit(limit)
        .offset(offset)
        .all()
    )
    return _page([_news_out(row) for row in rows], total, limit, offset)


@router.get("/news/{article_id}")
def get_news(article_id: UUID, db: Session = Depends(get_db)) -> dict:
    """One published news article. Unpublished ids answer 404."""
    article = (
        db.query(News)
        .filter(News.id == article_id, News.status == ContentStatus.PUBLISHED)
        .first()
    )
    if article is None:
        raise HTTPException(status_code=404, detail="News article not found.")
    return _news_out(article, detail=True)


@router.get("/files/{kind}/{owner_id}/{filename}")
def get_public_file(kind: str, owner_id: UUID, filename: str):
    """Serve a public uploaded file (notices PDF, gallery media,
    news cover). Files live under ``uploads/<kind>/<owner-hex>/``
    and are resolved with a traversal check."""
    import mimetypes

    from app.core.uploads import resolve_upload

    if kind not in ("notices", "gallery", "news"):
        raise HTTPException(status_code=404, detail="File not found.")
    path = resolve_upload(kind, owner_id, filename)
    if path is None:
        raise HTTPException(status_code=404, detail="File not found.")
    media_type, _ = mimetypes.guess_type(path.name)
    return FileResponse(path, media_type=media_type or "application/octet-stream")


@router.get("/events")
def list_events(
    limit: int = Query(20, ge=1),
    offset: int = Query(0, ge=0),
    db: Session = Depends(get_db),
) -> dict:
    """Published, ongoing and completed events, newest first."""
    limit = _clamp_limit(limit)
    query = db.query(Event).filter(Event.status.in_(PUBLIC_EVENT_STATUSES))
    total = query.count()
    rows = query.order_by(Event.event_date.desc()).limit(limit).offset(offset).all()
    return _page([_event_out(row, db) for row in rows], total, limit, offset)


@router.get("/events/{event_id}")
def get_event(event_id: UUID, db: Session = Depends(get_db)) -> dict:
    """One event. Draft and cancelled ids answer 404."""
    event = (
        db.query(Event)
        .filter(Event.id == event_id, Event.status.in_(PUBLIC_EVENT_STATUSES))
        .first()
    )
    if event is None:
        raise HTTPException(status_code=404, detail="Event not found.")
    return _event_out(event, db, detail=True)


@router.get("/committees")
def list_committees(
    limit: int = Query(20, ge=1),
    offset: int = Query(0, ge=0),
    db: Session = Depends(get_db),
) -> dict:
    """Committees, current first, then newest term first."""
    limit = _clamp_limit(limit)
    query = db.query(Committee)
    total = query.count()
    rows = (
        query.order_by(Committee.is_current.desc(), Committee.term_start.desc())
        .limit(limit)
        .offset(offset)
        .all()
    )
    return _page([_committee_out(db, row) for row in rows], total, limit, offset)


@router.get("/committees/{committee_id}")
def get_committee(committee_id: UUID, db: Session = Depends(get_db)) -> dict:
    """One committee with its positions and consenting members."""
    committee = db.query(Committee).filter(Committee.id == committee_id).first()
    if committee is None:
        raise HTTPException(status_code=404, detail="Committee not found.")
    return _committee_out(db, committee)


@router.get("/students")
def list_students(
    department: str | None = Query(
        default=None, description="Department code, e.g. STAT."
    ),
    session: str | None = Query(default=None, description="Academic session."),
    status: str | None = Query(default=None, description="current or alumni."),
    limit: int = Query(20, ge=1),
    offset: int = Query(0, ge=0),
    db: Session = Depends(get_db),
) -> dict:
    """Public student directory — consenting students only.

    No district filter: district is restricted data (Phase 0), so
    the public API must not let anyone enumerate students by
    district.
    """
    limit = _clamp_limit(limit)
    query = db.query(Student).filter(
        Student.public_directory_consent.is_(True),
        Student.is_active.is_(True),
    )
    if department is not None:
        query = query.join(Department, Department.id == Student.department_id).filter(
            Department.code == department
        )
    if session is not None:
        query = query.filter(Student.session == session)
    if status is not None:
        query = query.filter(Student.status == status)
    total = query.count()
    rows = query.order_by(Student.full_name.asc()).limit(limit).offset(offset).all()
    positions = _current_position_titles(db)
    return _page(
        [_student_out(row, row.department.name, positions.get(row.id)) for row in rows],
        total,
        limit,
        offset,
    )


@router.get("/gallery/albums")
def list_albums(
    limit: int = Query(20, ge=1),
    offset: int = Query(0, ge=0),
    db: Session = Depends(get_db),
) -> dict:
    """Published gallery albums with a cover photo and media count."""
    limit = _clamp_limit(limit)
    query = db.query(GalleryAlbum).filter(
        GalleryAlbum.status == GalleryAlbumStatus.PUBLISHED
    )
    total = query.count()
    rows = (
        query.order_by(GalleryAlbum.created_at.desc()).limit(limit).offset(offset).all()
    )
    items = []
    for album in rows:
        media = (
            db.query(GalleryMedia)
            .filter_by(album_id=album.id)
            .order_by(GalleryMedia.is_cover.desc(), GalleryMedia.sort_order.asc())
            .all()
        )
        cover = media[0] if media else None
        items.append(
            {
                "id": album.id,
                "title": album.title,
                "title_bn": album.title_bn,
                "description": album.description,
                "status": album.status.value,
                "cover_file_url": cover.file_url if cover else None,
                "media_count": len(media),
            }
        )
    return _page(items, total, limit, offset)


@router.get("/gallery/albums/{album_id}")
def get_album(album_id: UUID, db: Session = Depends(get_db)) -> dict:
    """One published album with all its media, covers first."""
    album = (
        db.query(GalleryAlbum)
        .filter(
            GalleryAlbum.id == album_id,
            GalleryAlbum.status == GalleryAlbumStatus.PUBLISHED,
        )
        .first()
    )
    if album is None:
        raise HTTPException(status_code=404, detail="Album not found.")
    media = (
        db.query(GalleryMedia)
        .filter_by(album_id=album.id)
        .order_by(GalleryMedia.is_cover.desc(), GalleryMedia.sort_order.asc())
        .all()
    )
    return {
        "id": album.id,
        "title": album.title,
        "title_bn": album.title_bn,
        "description": album.description,
        "status": album.status.value,
        "media": [
            {
                "id": item.id,
                "media_type": item.media_type.value,
                "file_url": item.file_url,
                "caption": item.caption,
                "caption_en": item.caption,
                "caption_bn": item.caption_bn,
                "is_cover": item.is_cover,
                "sort_order": item.sort_order,
            }
            for item in media
        ],
    }


@router.get("/reference/districts")
def list_districts(db: Session = Depends(get_db)) -> dict:
    """The four Sylhet Division districts (names only)."""
    rows = db.query(District).order_by(District.name.asc()).all()
    return {
        "items": [
            {"id": row.id, "name": row.name, "name_bn": row.name_bn} for row in rows
        ]
    }


@router.get("/reference/departments")
def list_departments(db: Session = Depends(get_db)) -> dict:
    """Active departments (names and codes only)."""
    rows = (
        db.query(Department)
        .filter(Department.is_active.is_(True))
        .order_by(Department.name.asc())
        .all()
    )
    return {
        "items": [
            {
                "id": row.id,
                "name": row.name,
                "name_bn": row.name_bn,
                "code": row.code,
            }
            for row in rows
        ]
    }


class ContactMessageCreate(BaseModel):
    """A message from the public Contact Us form."""

    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1, max_length=150)
    email: str = Field(max_length=255, pattern=EMAIL_PATTERN)
    subject: str | None = Field(default=None, max_length=200)
    message: str = Field(min_length=1, max_length=5000)


@router.post("/contact", status_code=201)
def submit_contact_message(
    payload: ContactMessageCreate,
    request: Request,
    db: Session = Depends(get_db),
):
    """Store a public contact message (Phase 15 Step 4).

    No email is sent in the MVP — admins read the inbox from
    the dashboard. Rate-limited per IP like membership apply.
    """
    client_ip = request.client.host if request.client else "unknown"
    check_rate_limit(
        f"contact:{client_ip}",
        limit=CONTACT_RATE_LIMIT,
        window_seconds=CONTACT_RATE_WINDOW_SECONDS,
    )
    row = ContactMessage(
        name=payload.name.strip(),
        email=payload.email.strip().lower(),
        subject=(payload.subject.strip() if payload.subject else None),
        message=payload.message.strip(),
    )
    db.add(row)
    db.commit()
    return {"received": True, "id": str(row.id)}

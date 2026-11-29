"""Content tables (Phase 7 Step 1): events, notices, news, gallery."""

from __future__ import annotations

import enum
from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import (
    Boolean,
    DateTime,
    Enum,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TimestampMixin, UUIDMixin, str_enum_values

if TYPE_CHECKING:
    from app.db.models.identity import Student


class EventStatus(str, enum.Enum):
    """Lifecycle of an event."""

    DRAFT = "draft"
    PUBLISHED = "published"
    ONGOING = "ongoing"
    COMPLETED = "completed"
    CANCELLED = "cancelled"


class RegistrationStatus(str, enum.Enum):
    """Status of a student's event registration."""

    REGISTERED = "registered"
    CANCELLED = "cancelled"
    ATTENDED = "attended"


class GalleryMediaType(str, enum.Enum):
    """Kind of gallery media (Phase 2 file limits differ)."""

    PHOTO = "photo"
    VIDEO = "video"


class GalleryAlbumStatus(str, enum.Enum):
    """Publishing state of a gallery album (Phase 14 Step 2)."""

    DRAFT = "draft"
    PUBLISHED = "published"


class ContentStatus(str, enum.Enum):
    """Publishing lifecycle of notices and news (Phase 14 Step 1)."""

    DRAFT = "draft"
    PUBLISHED = "published"
    ARCHIVED = "archived"


class Event(Base, UUIDMixin, TimestampMixin):
    """An association event."""

    __tablename__ = "events"

    title: Mapped[str] = mapped_column(String(200), nullable=False)
    title_bn: Mapped[str | None] = mapped_column(String(200))
    slug: Mapped[str] = mapped_column(String(200), nullable=False, unique=True)
    description: Mapped[str | None] = mapped_column(Text)
    description_bn: Mapped[str | None] = mapped_column(Text)
    event_date: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )
    end_time: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    location: Mapped[str | None] = mapped_column(String(255))
    status: Mapped[EventStatus] = mapped_column(
        Enum(
            EventStatus,
            native_enum=False,
            values_callable=str_enum_values,
            name="event_status",
        ),
        default=EventStatus.DRAFT,
        server_default="draft",
        nullable=False,
    )
    cover_image_url: Mapped[str | None] = mapped_column(String(500))
    registration_open: Mapped[bool] = mapped_column(
        Boolean, default=True, server_default="true", nullable=False
    )
    max_participants: Mapped[int | None] = mapped_column(Integer)
    created_by_id: Mapped[object | None] = mapped_column(ForeignKey("users.id"))

    registrations: Mapped[list[EventRegistration]] = relationship(
        back_populates="event"
    )
    gallery_albums: Mapped[list[GalleryAlbum]] = relationship(back_populates="event")


class EventRegistration(Base, UUIDMixin, TimestampMixin):
    """A student registered for an event."""

    __tablename__ = "event_registrations"
    __table_args__ = (
        UniqueConstraint("event_id", "student_id", name="uq_event_registration"),
    )

    event_id: Mapped[object] = mapped_column(ForeignKey("events.id"), nullable=False)
    student_id: Mapped[object] = mapped_column(
        ForeignKey("students.id"), nullable=False
    )
    status: Mapped[RegistrationStatus] = mapped_column(
        Enum(
            RegistrationStatus,
            native_enum=False,
            values_callable=str_enum_values,
            name="registration_status",
        ),
        default=RegistrationStatus.REGISTERED,
        server_default="registered",
        nullable=False,
    )

    event: Mapped[Event] = relationship(back_populates="registrations")
    student: Mapped[Student] = relationship(back_populates="event_registrations")


class Notice(Base, UUIDMixin, TimestampMixin):
    """An official notice (may carry a PDF attachment)."""

    __tablename__ = "notices"

    title: Mapped[str] = mapped_column(String(200), nullable=False)
    title_bn: Mapped[str | None] = mapped_column(String(200))
    body: Mapped[str] = mapped_column(Text, nullable=False)
    body_bn: Mapped[str | None] = mapped_column(Text)
    pdf_url: Mapped[str | None] = mapped_column(String(500))
    status: Mapped[ContentStatus] = mapped_column(
        Enum(
            ContentStatus,
            native_enum=False,
            values_callable=str_enum_values,
            name="content_status",
        ),
        default=ContentStatus.DRAFT,
        server_default="draft",
        nullable=False,
    )
    is_pinned: Mapped[bool] = mapped_column(
        Boolean, default=False, server_default="false", nullable=False
    )
    category: Mapped[str | None] = mapped_column(String(100))
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_by_id: Mapped[object | None] = mapped_column(ForeignKey("users.id"))


class News(Base, UUIDMixin, TimestampMixin):
    """A news article."""

    __tablename__ = "news"

    title: Mapped[str] = mapped_column(String(200), nullable=False)
    title_bn: Mapped[str | None] = mapped_column(String(200))
    slug: Mapped[str] = mapped_column(String(200), nullable=False, unique=True)
    body: Mapped[str] = mapped_column(Text, nullable=False)
    body_bn: Mapped[str | None] = mapped_column(Text)
    cover_image_url: Mapped[str | None] = mapped_column(String(500))
    status: Mapped[ContentStatus] = mapped_column(
        Enum(
            ContentStatus,
            native_enum=False,
            values_callable=str_enum_values,
            name="content_status",
        ),
        default=ContentStatus.DRAFT,
        server_default="draft",
        nullable=False,
    )
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_by_id: Mapped[object | None] = mapped_column(ForeignKey("users.id"))


class GalleryAlbum(Base, UUIDMixin, TimestampMixin):
    """A photo/video album, optionally linked to an event."""

    __tablename__ = "gallery_albums"

    title: Mapped[str] = mapped_column(String(200), nullable=False)
    title_bn: Mapped[str | None] = mapped_column(String(200))
    description: Mapped[str | None] = mapped_column(Text)
    status: Mapped[GalleryAlbumStatus] = mapped_column(
        Enum(
            GalleryAlbumStatus,
            native_enum=False,
            values_callable=str_enum_values,
            name="gallery_album_status",
        ),
        default=GalleryAlbumStatus.DRAFT,
        server_default="draft",
        nullable=False,
    )
    event_id: Mapped[object | None] = mapped_column(ForeignKey("events.id"))

    event: Mapped[Event | None] = relationship(back_populates="gallery_albums")
    media: Mapped[list[GalleryMedia]] = relationship(back_populates="album")


class GalleryMedia(Base, UUIDMixin, TimestampMixin):
    """One photo or video inside an album."""

    __tablename__ = "gallery_media"

    album_id: Mapped[object] = mapped_column(
        ForeignKey("gallery_albums.id"), nullable=False
    )
    media_type: Mapped[GalleryMediaType] = mapped_column(
        Enum(
            GalleryMediaType,
            native_enum=False,
            values_callable=str_enum_values,
            name="gallery_media_type",
        ),
        default=GalleryMediaType.PHOTO,
        server_default="photo",
        nullable=False,
    )
    file_url: Mapped[str] = mapped_column(String(500), nullable=False)
    caption: Mapped[str | None] = mapped_column(String(500))
    caption_bn: Mapped[str | None] = mapped_column(String(500))
    is_cover: Mapped[bool] = mapped_column(
        Boolean, default=False, server_default="false", nullable=False
    )
    sort_order: Mapped[int] = mapped_column(
        Integer, default=0, server_default="0", nullable=False
    )

    album: Mapped[GalleryAlbum] = relationship(back_populates="media")

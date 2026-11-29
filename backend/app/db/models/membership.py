"""Membership tables (Phase 7 Step 1).

The key rule lives on ``Membership``: a student may have many
Rejected records, but never more than one Pending / Under Review /
Active membership at the same time. It is enforced by a Partial
Unique Index, not by application code alone.
"""

from __future__ import annotations

import enum
from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import (
    DateTime,
    Enum,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TimestampMixin, UUIDMixin, str_enum_values

if TYPE_CHECKING:
    from app.db.models.identity import Student


class MembershipStatus(str, enum.Enum):
    """Lifecycle of a membership application."""

    PENDING = "pending"
    UNDER_REVIEW = "under_review"
    ACTIVE = "active"
    REJECTED = "rejected"
    # Phase 11 Step 3: a term that ran out, and a membership paused
    # for disciplinary or administrative reasons.
    EXPIRED = "expired"
    SUSPENDED = "suspended"


class MembershipDocumentType(str, enum.Enum):
    """What a membership document proves (Phase 1 verification)."""

    STUDENT_ID = "student_id"
    ADDRESS_PROOF = "address_proof"
    OTHER = "other"


class Membership(Base, UUIDMixin, TimestampMixin):
    """One membership application / membership of a student."""

    __tablename__ = "memberships"
    __table_args__ = (
        # Partial Unique Index: at most one live (pending / under
        # review / active) membership per student; rejected ones
        # are unlimited.
        Index(
            "uq_memberships_one_active_per_student",
            "student_id",
            unique=True,
            postgresql_where=text("status IN ('pending', 'under_review', 'active')"),
        ),
    )

    student_id: Mapped[object] = mapped_column(
        ForeignKey("students.id"), nullable=False
    )
    status: Mapped[MembershipStatus] = mapped_column(
        Enum(
            MembershipStatus,
            native_enum=False,
            values_callable=str_enum_values,
            name="membership_status",
        ),
        default=MembershipStatus.PENDING,
        server_default="pending",
        nullable=False,
    )
    application_id: Mapped[str | None] = mapped_column(String(30), unique=True)
    # Phase 11 Step 2: the public Membership ID, e.g. SDA-M-2026-0001.
    # Assigned on approval only; NULL while pending/under review/
    # rejected. The term runs valid_from -> valid_until (1 year
    # from approval; Step 3 renewals extend valid_until).
    membership_number: Mapped[str | None] = mapped_column(String(30), unique=True)
    valid_from: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    valid_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    applied_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    reviewed_by_id: Mapped[object | None] = mapped_column(ForeignKey("users.id"))
    rejection_reason: Mapped[str | None] = mapped_column(Text)

    student: Mapped[Student] = relationship(back_populates="memberships")
    documents: Mapped[list[MembershipDocument]] = relationship(
        back_populates="membership"
    )
    history: Mapped[list[MembershipHistory]] = relationship(back_populates="membership")


class MembershipDocument(Base, UUIDMixin, TimestampMixin):
    """A file uploaded with a membership application (private)."""

    __tablename__ = "membership_documents"

    membership_id: Mapped[object] = mapped_column(
        ForeignKey("memberships.id"), nullable=False
    )
    document_type: Mapped[MembershipDocumentType] = mapped_column(
        Enum(
            MembershipDocumentType,
            native_enum=False,
            values_callable=str_enum_values,
            name="membership_document_type",
        ),
        nullable=False,
    )
    file_url: Mapped[str] = mapped_column(String(500), nullable=False)
    file_name: Mapped[str] = mapped_column(String(255), nullable=False)
    file_size: Mapped[int | None] = mapped_column(Integer)

    membership: Mapped[Membership] = relationship(back_populates="documents")


class MembershipHistory(Base, UUIDMixin, TimestampMixin):
    """Audit trail of status changes on a membership."""

    __tablename__ = "membership_history"

    membership_id: Mapped[object] = mapped_column(
        ForeignKey("memberships.id"), nullable=False
    )
    old_status: Mapped[MembershipStatus | None] = mapped_column(
        Enum(
            MembershipStatus,
            native_enum=False,
            values_callable=str_enum_values,
            name="membership_status",
        )
    )
    new_status: Mapped[MembershipStatus] = mapped_column(
        Enum(
            MembershipStatus,
            native_enum=False,
            values_callable=str_enum_values,
            name="membership_status",
        ),
        nullable=False,
    )
    changed_by_id: Mapped[object | None] = mapped_column(ForeignKey("users.id"))
    note: Mapped[str | None] = mapped_column(Text)

    membership: Mapped[Membership] = relationship(back_populates="history")

"""Committee tables (Phase 7 Step 1).

Committees are formed for an Annual Term (Phase 1). Some positions
(Advisory Council, Vice President, Joint General Secretary, Executive
Members) may have several members, or a per-position maximum set at
committee creation (FR-COM-04) — hence ``max_members``.
"""

from __future__ import annotations

import enum
from datetime import date
from typing import TYPE_CHECKING

from sqlalchemy import (
    Boolean,
    Date,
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


class CommitteeType(str, enum.Enum):
    """Kind of committee (Phase 12 Step 1).

    The ``is_current`` rule is per type: one active Executive
    committee AND one active Advisory council may coexist.
    """

    EXECUTIVE = "executive"
    ADVISORY = "advisory"
    OTHER = "other"


class Committee(Base, UUIDMixin, TimestampMixin):
    """One annual executive committee."""

    __tablename__ = "committees"

    name: Mapped[str] = mapped_column(String(150), nullable=False)
    name_bn: Mapped[str | None] = mapped_column(String(150))
    committee_type: Mapped[CommitteeType] = mapped_column(
        Enum(
            CommitteeType,
            native_enum=False,
            values_callable=str_enum_values,
            name="committee_type",
        ),
        nullable=False,
        server_default="executive",
    )
    term_start: Mapped[date] = mapped_column(Date, nullable=False)
    term_end: Mapped[date] = mapped_column(Date, nullable=False)
    is_current: Mapped[bool] = mapped_column(
        Boolean, default=False, server_default="false", nullable=False
    )
    description: Mapped[str | None] = mapped_column(Text)

    positions: Mapped[list[CommitteePosition]] = relationship(
        back_populates="committee"
    )
    members: Mapped[list[CommitteeMember]] = relationship(back_populates="committee")


class CommitteePosition(Base, UUIDMixin, TimestampMixin):
    """A position within a committee (e.g. President, Treasurer)."""

    __tablename__ = "committee_positions"
    __table_args__ = (
        UniqueConstraint("committee_id", "title", name="uq_committee_position"),
    )

    committee_id: Mapped[object] = mapped_column(
        ForeignKey("committees.id"), nullable=False
    )
    title: Mapped[str] = mapped_column(String(100), nullable=False)
    title_bn: Mapped[str | None] = mapped_column(String(100))
    max_members: Mapped[int | None] = mapped_column(Integer)
    sort_order: Mapped[int] = mapped_column(
        Integer, default=0, server_default="0", nullable=False
    )

    committee: Mapped[Committee] = relationship(back_populates="positions")
    members: Mapped[list[CommitteeMember]] = relationship(back_populates="position")


class CommitteeMember(Base, UUIDMixin, TimestampMixin):
    """A student holding a position in a committee."""

    __tablename__ = "committee_members"
    __table_args__ = (
        UniqueConstraint("committee_id", "student_id", name="uq_committee_member"),
    )

    committee_id: Mapped[object] = mapped_column(
        ForeignKey("committees.id"), nullable=False
    )
    position_id: Mapped[object] = mapped_column(
        ForeignKey("committee_positions.id"), nullable=False
    )
    student_id: Mapped[object] = mapped_column(
        ForeignKey("students.id"), nullable=False
    )

    committee: Mapped[Committee] = relationship(back_populates="members")
    position: Mapped[CommitteePosition] = relationship(back_populates="members")
    student: Mapped[Student] = relationship(back_populates="committee_memberships")

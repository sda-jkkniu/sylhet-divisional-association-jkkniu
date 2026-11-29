"""Reference tables (Phase 7 Step 1): departments and districts."""

from __future__ import annotations

from typing import TYPE_CHECKING

from sqlalchemy import Boolean, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TimestampMixin, UUIDMixin

if TYPE_CHECKING:
    from app.db.models.identity import Student


class Department(Base, UUIDMixin, TimestampMixin):
    """A JKKNIU department (e.g. Statistics)."""

    __tablename__ = "departments"

    name: Mapped[str] = mapped_column(String(100), unique=True, nullable=False)
    name_bn: Mapped[str | None] = mapped_column(String(100))
    code: Mapped[str | None] = mapped_column(String(20), unique=True)
    is_active: Mapped[bool] = mapped_column(
        Boolean, default=True, server_default="true", nullable=False
    )

    students: Mapped[list[Student]] = relationship(back_populates="department")


class District(Base, UUIDMixin, TimestampMixin):
    """One of the four Sylhet Division districts (Phase 1 eligibility)."""

    __tablename__ = "districts"

    name: Mapped[str] = mapped_column(String(100), unique=True, nullable=False)
    name_bn: Mapped[str | None] = mapped_column(String(100))

    students: Mapped[list[Student]] = relationship(back_populates="district")

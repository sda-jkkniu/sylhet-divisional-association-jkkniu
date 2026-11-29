"""Identity tables (Phase 7 Step 1): students and users.

A student is a person's academic identity; a user is a login account.
They are separate records by design (Phase 2) — a student only gets a
user account when they are given a role (e.g. Member login, OD-09).
"""

from __future__ import annotations

import enum
from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import (
    Boolean,
    DateTime,
    Enum,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TimestampMixin, UUIDMixin, str_enum_values

if TYPE_CHECKING:
    from app.db.models.access import UserRole
    from app.db.models.audit import AuditLog
    from app.db.models.auth import PasswordResetToken, RefreshToken
    from app.db.models.committee import CommitteeMember
    from app.db.models.content import EventRegistration
    from app.db.models.membership import Membership
    from app.db.models.reference import Department, District


class StudentStatus(str, enum.Enum):
    """Whether the student is currently studying or an alumnus."""

    CURRENT = "current"
    ALUMNI = "alumni"


class Student(Base, UUIDMixin, TimestampMixin):
    """A JKKNIU student from the Sylhet Division.

    Phone, email, university student ID, district and addresses are
    restricted data (Phase 0 decision) — never public by default.
    """

    __tablename__ = "students"

    full_name: Mapped[str] = mapped_column(String(150), nullable=False)
    full_name_bn: Mapped[str | None] = mapped_column(String(150))
    department_id: Mapped[object] = mapped_column(
        ForeignKey("departments.id"), nullable=False
    )
    session: Mapped[str] = mapped_column(String(20), nullable=False)
    district_id: Mapped[object] = mapped_column(
        ForeignKey("districts.id"), nullable=False
    )
    upazila: Mapped[str | None] = mapped_column(String(100))
    university_student_id: Mapped[str] = mapped_column(
        String(50), unique=True, nullable=False
    )
    """Unique student ID. Phase 10 Step 2 adds a functional unique
    index on upper(btrim(...)) so the ID is unique case- and
    whitespace-insensitively at the database level too."""
    phone: Mapped[str | None] = mapped_column(String(20))
    email: Mapped[str | None] = mapped_column(String(255), unique=True)
    """Unique when present. Phase 10 Step 2 adds a functional unique
    index on lower(btrim(...)) so email is unique case- and
    whitespace-insensitively at the database level too."""
    current_address: Mapped[str | None] = mapped_column(Text)
    permanent_address: Mapped[str | None] = mapped_column(Text)
    status: Mapped[StudentStatus] = mapped_column(
        Enum(
            StudentStatus,
            native_enum=False,
            values_callable=str_enum_values,
            name="student_status",
        ),
        default=StudentStatus.CURRENT,
        server_default="current",
        nullable=False,
    )
    profile_photo_url: Mapped[str | None] = mapped_column(String(500))
    public_directory_consent: Mapped[bool] = mapped_column(
        Boolean, default=False, server_default="false", nullable=False
    )
    profile_photo_consent: Mapped[bool] = mapped_column(
        Boolean, default=False, server_default="false", nullable=False
    )
    is_active: Mapped[bool] = mapped_column(
        Boolean, default=True, server_default="true", nullable=False
    )
    """Soft-delete flag (Phase 10 Step 1). False = deactivated, never
    hard-deleted; lists hide inactive students by default."""

    # Phase 10 Step 2: case-/whitespace-insensitive uniqueness,
    # matching migration a9eb7c9facc4. Must sit after the columns it
    # references (class body executes top to bottom). The plain
    # unique=True constraints above stay as well (belt and
    # suspenders).
    __table_args__ = (
        Index(
            "uq_students_student_id_ci",
            func.upper(func.btrim(university_student_id)),
            unique=True,
        ),
        Index(
            "uq_students_email_ci",
            func.lower(func.btrim(email)),
            unique=True,
            postgresql_where=email.isnot(None),
        ),
    )

    department: Mapped[Department] = relationship(back_populates="students")
    district: Mapped[District] = relationship(back_populates="students")
    memberships: Mapped[list[Membership]] = relationship(back_populates="student")
    committee_memberships: Mapped[list[CommitteeMember]] = relationship(
        back_populates="student"
    )
    event_registrations: Mapped[list[EventRegistration]] = relationship(
        back_populates="student"
    )
    # Phase 11 Step 1: at most one login account per student.
    user_account: Mapped[User | None] = relationship(back_populates="student")


class User(Base, UUIDMixin, TimestampMixin):
    """A login account. Roles are attached via user_roles (Phase 8)."""

    __tablename__ = "users"

    email: Mapped[str] = mapped_column(String(255), unique=True, nullable=False)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    full_name: Mapped[str] = mapped_column(String(150), nullable=False)
    # Phase 11 Step 1: the student record this account belongs to
    # (NULL for accounts with no student, e.g. the Super Admin).
    # Unique — one student has at most one login account.
    student_id: Mapped[object | None] = mapped_column(
        ForeignKey("students.id"), unique=True
    )
    student: Mapped[Student | None] = relationship(back_populates="user_account")
    is_active: Mapped[bool] = mapped_column(
        Boolean, default=True, server_default="true", nullable=False
    )
    # Phase 15 Step 1: accounts created with a one-time temporary
    # password (membership approval) must change it on first login.
    # Defaults to false — existing accounts are unaffected.
    must_change_password: Mapped[bool] = mapped_column(
        Boolean, default=False, server_default="false", nullable=False
    )
    last_login_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    # Brute-force protection (Phase 8 Step 1): count failed logins
    # inside a 15-minute window; at 5 failures the account locks
    # until locked_until. A successful login resets all three.
    failed_login_attempts: Mapped[int] = mapped_column(
        Integer, default=0, server_default="0", nullable=False
    )
    last_failed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    locked_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    # foreign_keys is needed: user_roles has two FKs to users
    # (user_id and assigned_by_id); this relationship uses user_id.
    user_roles: Mapped[list[UserRole]] = relationship(
        back_populates="user", foreign_keys="UserRole.user_id"
    )
    audit_logs: Mapped[list[AuditLog]] = relationship(back_populates="user")
    refresh_tokens: Mapped[list[RefreshToken]] = relationship(back_populates="user")
    password_reset_tokens: Mapped[list[PasswordResetToken]] = relationship(
        back_populates="user"
    )

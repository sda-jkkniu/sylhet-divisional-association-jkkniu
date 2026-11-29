"""Access tables (Phase 7 Step 1): roles, permissions, assignments.

RBAC (Phase 2): nine roles, permissions named ``resource.action``.
A user can hold several roles; a role holds several permissions.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from sqlalchemy import (
    ForeignKey,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TimestampMixin, UUIDMixin

if TYPE_CHECKING:
    from app.db.models.identity import User


class Role(Base, UUIDMixin, TimestampMixin):
    """One of the nine RBAC roles (e.g. super_admin, member)."""

    __tablename__ = "roles"

    name: Mapped[str] = mapped_column(String(50), unique=True, nullable=False)
    display_name: Mapped[str] = mapped_column(String(100), nullable=False)
    description: Mapped[str | None] = mapped_column(Text)

    user_roles: Mapped[list[UserRole]] = relationship(back_populates="role")
    role_permissions: Mapped[list[RolePermission]] = relationship(back_populates="role")


class Permission(Base, UUIDMixin, TimestampMixin):
    """One permission, named ``resource.action`` (e.g. students.view)."""

    __tablename__ = "permissions"

    name: Mapped[str] = mapped_column(String(100), unique=True, nullable=False)
    description: Mapped[str | None] = mapped_column(Text)

    role_permissions: Mapped[list[RolePermission]] = relationship(
        back_populates="permission"
    )


class UserRole(Base, UUIDMixin, TimestampMixin):
    """Assigns a role to a user."""

    __tablename__ = "user_roles"
    __table_args__ = (UniqueConstraint("user_id", "role_id", name="uq_user_role"),)

    user_id: Mapped[object] = mapped_column(ForeignKey("users.id"), nullable=False)
    role_id: Mapped[object] = mapped_column(ForeignKey("roles.id"), nullable=False)
    assigned_by_id: Mapped[object | None] = mapped_column(ForeignKey("users.id"))

    # foreign_keys is needed: this table has two FKs to users
    # (user_id and assigned_by_id); the relationship uses user_id.
    user: Mapped[User] = relationship(
        back_populates="user_roles", foreign_keys="UserRole.user_id"
    )
    role: Mapped[Role] = relationship(back_populates="user_roles")


class RolePermission(Base, UUIDMixin, TimestampMixin):
    """Grants a permission to a role."""

    __tablename__ = "role_permissions"
    __table_args__ = (
        UniqueConstraint("role_id", "permission_id", name="uq_role_permission"),
    )

    role_id: Mapped[object] = mapped_column(ForeignKey("roles.id"), nullable=False)
    permission_id: Mapped[object] = mapped_column(
        ForeignKey("permissions.id"), nullable=False
    )

    role: Mapped[Role] = relationship(back_populates="role_permissions")
    permission: Mapped[Permission] = relationship(back_populates="role_permissions")

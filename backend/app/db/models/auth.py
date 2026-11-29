"""Refresh token table (Phase 8 Step 1).

One row per issued refresh token. Only the SHA-256 hash of the token
is stored — the raw token lives only in the user's httpOnly cookie.
Rotation revokes the old row and inserts a new one; logout revokes
the row; presenting an already-revoked token is reuse and revokes
every token of that user.
"""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import DateTime, ForeignKey, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TimestampMixin, UUIDMixin

if TYPE_CHECKING:
    from app.db.models.identity import User


class RefreshToken(Base, UUIDMixin, TimestampMixin):
    """A stored refresh token (hashed) belonging to a user."""

    __tablename__ = "refresh_tokens"

    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"), nullable=False)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    expires_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    user: Mapped[User] = relationship(back_populates="refresh_tokens")

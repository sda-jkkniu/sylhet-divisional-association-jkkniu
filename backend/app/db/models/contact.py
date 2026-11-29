"""Contact messages table (Phase 15 Step 4).

Messages sent through the public Contact Us form. They are
stored, never emailed in the MVP (Phase 17 adds email
delivery); admins read and mark them read / resolved from
the dashboard.
"""

from __future__ import annotations

import enum

from sqlalchemy import Enum, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, TimestampMixin, UUIDMixin, str_enum_values


class ContactMessageStatus(str, enum.Enum):
    """Inbox workflow: unread -> read -> resolved."""

    UNREAD = "unread"
    READ = "read"
    RESOLVED = "resolved"


class ContactMessage(Base, UUIDMixin, TimestampMixin):
    """One message from the public Contact Us form."""

    __tablename__ = "contact_messages"

    name: Mapped[str] = mapped_column(String(150), nullable=False)
    email: Mapped[str] = mapped_column(String(255), nullable=False)
    subject: Mapped[str | None] = mapped_column(String(200))
    message: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[ContactMessageStatus] = mapped_column(
        Enum(
            ContactMessageStatus,
            native_enum=False,
            values_callable=str_enum_values,
            name="contact_message_status",
        ),
        default=ContactMessageStatus.UNREAD,
        server_default="unread",
        nullable=False,
    )

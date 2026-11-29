"""All database models (Phase 7 Step 1).

Importing this package registers every model with ``Base.metadata``,
which is what Alembic uses to generate migrations.
"""

from app.db.models.access import (
    Permission,
    Role,
    RolePermission,
    UserRole,
)
from app.db.models.audit import AuditLog
from app.db.models.auth import PasswordResetToken, RefreshToken
from app.db.models.committee import (
    Committee,
    CommitteeMember,
    CommitteePosition,
)
from app.db.models.contact import ContactMessage, ContactMessageStatus
from app.db.models.content import (
    Event,
    EventRegistration,
    GalleryAlbum,
    GalleryMedia,
    News,
    Notice,
)
from app.db.models.identity import Student, User
from app.db.models.membership import (
    Membership,
    MembershipDocument,
    MembershipHistory,
)
from app.db.models.reference import Department, District

__all__ = [
    "AuditLog",
    "Committee",
    "CommitteeMember",
    "CommitteePosition",
    "ContactMessage",
    "ContactMessageStatus",
    "Department",
    "District",
    "Event",
    "EventRegistration",
    "GalleryAlbum",
    "GalleryMedia",
    "Membership",
    "MembershipDocument",
    "MembershipHistory",
    "News",
    "Notice",
    "PasswordResetToken",
    "Permission",
    "RefreshToken",
    "Role",
    "RolePermission",
    "Student",
    "User",
    "UserRole",
]

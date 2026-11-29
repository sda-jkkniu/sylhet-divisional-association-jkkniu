"""Phase 11 Step 3: expired and suspended membership statuses.

Revision ID: fbd8f79b47e0
Revises: 52e48685d13c
Create Date: 2026-11-29

Adds ``EXPIRED`` and ``SUSPENDED`` to ``MembershipStatus``.

No DDL is needed: ``memberships.status`` is stored as VARCHAR
(``Enum(native_enum=False)``), so the new values are valid the
moment the Python enum knows them. This migration exists so the
change is recorded in the migration chain and ``alembic check``
stays clean.
"""

from typing import Sequence, Union

# revision identifiers, used by Alembic.
revision: str = "fbd8f79b47e0"
down_revision: Union[str, None] = "52e48685d13c"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    pass


def downgrade() -> None:
    pass

"""Phase 11 Step 2: membership number + validity window.

Revision ID: 52e48685d13c
Revises: 1b2085fd15d6
Create Date: 2026-11-29

Adds three columns to ``memberships``:

- ``membership_number`` — the public Membership ID, e.g.
  ``SDA-M-2026-0001``. Assigned on approval only (NULL while the
  application is pending/under review/rejected).
- ``valid_from`` / ``valid_until`` — the membership term. Set on
  approval to now and now + 1 year (Founder decision: 1-year term);
  Step 3 renewals extend ``valid_until``.
"""

from typing import Sequence, Union

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "52e48685d13c"
down_revision: Union[str, None] = "1b2085fd15d6"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "memberships",
        sa.Column("membership_number", sa.String(length=30), nullable=True),
    )
    op.create_unique_constraint(
        "uq_memberships_membership_number",
        "memberships",
        ["membership_number"],
    )
    op.add_column(
        "memberships",
        sa.Column("valid_from", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        "memberships",
        sa.Column("valid_until", sa.DateTime(timezone=True), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("memberships", "valid_until")
    op.drop_column("memberships", "valid_from")
    op.drop_constraint(
        "uq_memberships_membership_number", "memberships", type_="unique"
    )
    op.drop_column("memberships", "membership_number")

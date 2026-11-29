"""Phase 15 Step 1: users must_change_password.

Accounts created with a one-time temporary password (membership
approval) must change it on first login. The flag defaults to
``false`` — existing accounts (including the Super Admin) are
unaffected.

Revision ID: 60b93d72c6cb
Revises: 63a159d09c7e
Create Date: 2026-11-30
"""

import sqlalchemy as sa

from alembic import op

revision = "60b93d72c6cb"
down_revision = "63a159d09c7e"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "users",
        sa.Column(
            "must_change_password",
            sa.Boolean(),
            server_default="false",
            nullable=False,
        ),
    )


def downgrade() -> None:
    op.drop_column("users", "must_change_password")

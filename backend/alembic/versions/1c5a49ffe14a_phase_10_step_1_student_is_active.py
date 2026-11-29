"""Phase 10 Step 1: students.is_active (soft-delete flag)

Revision ID: 1c5a49ffe14a
Revises: b8d4a33963ae
Create Date: 2026-11-29

Students are never hard-deleted (Phase 7 rule: preserve historical
records). Deactivation sets ``is_active`` to false instead; lists
hide inactive students by default.
"""

from typing import Sequence, Union

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "1c5a49ffe14a"
down_revision: Union[str, None] = "b8d4a33963ae"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "students",
        sa.Column(
            "is_active",
            sa.Boolean(),
            server_default="true",
            nullable=False,
        ),
    )


def downgrade() -> None:
    op.drop_column("students", "is_active")

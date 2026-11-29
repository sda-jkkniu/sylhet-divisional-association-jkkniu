"""Phase 12 Step 1: committee_type column.

Revision ID: de49ee1d308b
Revises: fbd8f79b47e0
Create Date: 2026-11-29

Adds ``committees.committee_type`` (VARCHAR, values
``executive`` / ``advisory`` / ``other``) so Executive
committees, the Advisory council and other committees can be
told apart — and so the ``is_current`` rule can apply per type
(one active Executive AND one active Advisory may coexist).

Existing rows (the [MOCK] seed committee) get the default
``executive`` via the server default.
"""

from typing import Sequence, Union

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "de49ee1d308b"
down_revision: Union[str, None] = "fbd8f79b47e0"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "committees",
        sa.Column(
            "committee_type",
            # Same pattern as the other enums: native_enum=False
            # renders as VARCHAR; the labels are the member names
            # and values_callable stores the lowercase values.
            sa.Enum(
                "EXECUTIVE",
                "ADVISORY",
                "OTHER",
                name="committee_type",
                native_enum=False,
            ),
            nullable=False,
            server_default="executive",
        ),
    )


def downgrade() -> None:
    op.drop_column("committees", "committee_type")

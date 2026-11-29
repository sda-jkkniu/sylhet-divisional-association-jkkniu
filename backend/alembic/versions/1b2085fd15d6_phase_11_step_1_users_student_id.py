"""Phase 11 Step 1: link login accounts to student records.

Revision ID: 1b2085fd15d6
Revises: a9eb7c9facc4
Create Date: 2026-11-29

Adds ``users.student_id`` — a nullable, unique foreign key to
``students.id``. One student has at most one login account and one
account belongs to at most one student (the unique constraint
enforces both directions; NULLs are unlimited, so unlinked accounts
— including the Founder's Super Admin — are unaffected).

This is the link the Member self-service profile needs (OD-09):
a logged-in Member updates their own student record through
``/members/me`` instead of an admin doing it for them.
"""

from typing import Sequence, Union

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "1b2085fd15d6"
down_revision: Union[str, None] = "a9eb7c9facc4"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "users",
        sa.Column("student_id", sa.Uuid(), nullable=True),
    )
    op.create_foreign_key(
        "fk_users_student_id",
        "users",
        "students",
        ["student_id"],
        ["id"],
    )
    op.create_unique_constraint("uq_users_student_id", "users", ["student_id"])


def downgrade() -> None:
    op.drop_constraint("uq_users_student_id", "users", type_="unique")
    op.drop_constraint("fk_users_student_id", "users", type_="foreignkey")
    op.drop_column("users", "student_id")

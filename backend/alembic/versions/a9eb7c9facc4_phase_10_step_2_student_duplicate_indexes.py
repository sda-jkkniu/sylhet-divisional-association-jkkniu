"""Phase 10 Step 2: case-insensitive duplicate protection for students

Revision ID: a9eb7c9facc4
Revises: 1c5a49ffe14a
Create Date: 2026-11-29

The plain UNIQUE constraints on ``university_student_id`` and
``email`` are case-sensitive, so "MOCK-2020-001" and "mock-2020-001"
(or "  MOCK-2020-001 " with spaces) could both exist. These
functional unique indexes close that gap at the database level:

- ``university_student_id``: unique on ``upper(btrim(...))`` —
  case-insensitive, whitespace-insensitive.
- ``email``: unique on ``lower(btrim(...))`` where not NULL —
  case-insensitive, whitespace-insensitive.

The API also normalizes on write (ID trimmed, email trimmed and
lowercased) and pre-checks with the same expressions, so the
database index is a backstop for races, not the first line of
defence.
"""

from typing import Sequence, Union

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "a9eb7c9facc4"
down_revision: Union[str, None] = "1c5a49ffe14a"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_index(
        "uq_students_student_id_ci",
        "students",
        [sa.text("upper(btrim(university_student_id))")],
        unique=True,
    )
    op.create_index(
        "uq_students_email_ci",
        "students",
        [sa.text("lower(btrim(email))")],
        unique=True,
        postgresql_where=sa.text("email IS NOT NULL"),
    )


def downgrade() -> None:
    op.drop_index("uq_students_email_ci", table_name="students")
    op.drop_index("uq_students_student_id_ci", table_name="students")

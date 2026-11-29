"""Phase 13 Step 1: event slug, end_time and description_bn.

Adds three columns to ``events``. The ``slug`` is backfilled for
existing rows from the event title (slugified, de-duplicated),
so the seed event gets ``mock-sample-orientation-event`` and
the NOT NULL + unique constraint never fails on old data.
"""

import re

import sqlalchemy as sa

from alembic import op

revision = "d98159a95dc5"
down_revision = "de49ee1d308b"
branch_labels = None
depends_on = None


def _slugify(title: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")
    return slug or "event"


def upgrade() -> None:
    op.add_column("events", sa.Column("description_bn", sa.Text(), nullable=True))
    op.add_column(
        "events",
        sa.Column("end_time", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column("events", sa.Column("slug", sa.String(length=200), nullable=True))
    # Backfill a valid, unique slug for every existing row before
    # the column becomes NOT NULL + unique.
    conn = op.get_bind()
    rows = conn.execute(sa.text("SELECT id, title FROM events")).fetchall()
    used: set[str] = set()
    for row in rows:
        base = _slugify(row.title)[:180]
        slug = base
        suffix = 2
        while slug in used:
            slug = f"{base}-{suffix}"
            suffix += 1
        used.add(slug)
        conn.execute(
            sa.text("UPDATE events SET slug = :slug WHERE id = :id"),
            {"slug": slug, "id": row.id},
        )
    op.alter_column("events", "slug", nullable=False)
    op.create_unique_constraint("uq_events_slug", "events", ["slug"])


def downgrade() -> None:
    op.drop_constraint("uq_events_slug", "events", type_="unique")
    op.drop_column("events", "slug")
    op.drop_column("events", "end_time")
    op.drop_column("events", "description_bn")

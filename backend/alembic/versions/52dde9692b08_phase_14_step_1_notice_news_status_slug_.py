"""Phase 14 Step 1: notice/news status, slug, is_pinned, category.

- Notices gain ``status`` (draft/published/archived), ``is_pinned``
  and ``category``; news gains ``status`` and a unique ``slug``.
- Existing rows are backfilled from ``is_published`` (True ->
  published, False -> draft); news slugs are generated from
  titles. Only then are the new columns made NOT NULL, the
  unique constraint added, and ``is_published`` dropped from
  both tables (the status column fully replaces it).

Revision ID: 52dde9692b08
Revises: d98159a95dc5
Create Date: 2026-11-29
"""

import re

import sqlalchemy as sa

from alembic import op

revision = "52dde9692b08"
down_revision = "d98159a95dc5"
branch_labels = None
depends_on = None


def _slugify(title: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")
    return slug or "item"


def _backfill_news_slugs(bind) -> None:
    """Give every existing news row a unique slug from its title."""
    rows = bind.execute(
        sa.text("SELECT id, title FROM news ORDER BY created_at")
    ).fetchall()
    used: set[str] = set()
    for row_id, title in rows:
        base = _slugify(title)[:180] or "news"
        slug = base
        n = 2
        while slug in used:
            slug = f"{base}-{n}"
            n += 1
        used.add(slug)
        bind.execute(
            sa.text("UPDATE news SET slug = :slug WHERE id = :id"),
            {"slug": slug, "id": row_id},
        )


def upgrade() -> None:
    bind = op.get_bind()
    # Notices: status + is_pinned + category.
    op.add_column(
        "notices",
        sa.Column(
            "status",
            sa.Enum(
                "DRAFT",
                "PUBLISHED",
                "ARCHIVED",
                name="content_status",
                native_enum=False,
            ),
            server_default="draft",
            nullable=True,
        ),
    )
    op.add_column(
        "notices",
        sa.Column(
            "is_pinned",
            sa.Boolean(),
            server_default="false",
            nullable=False,
        ),
    )
    op.add_column("notices", sa.Column("category", sa.String(100)))
    bind.execute(
        sa.text(
            "UPDATE notices SET status = "
            "CASE WHEN is_published THEN 'published' ELSE 'draft' END"
        )
    )
    op.alter_column("notices", "status", nullable=False)
    op.drop_column("notices", "is_published")
    # News: status + slug.
    op.add_column(
        "news",
        sa.Column(
            "status",
            sa.Enum(
                "DRAFT",
                "PUBLISHED",
                "ARCHIVED",
                name="content_status",
                native_enum=False,
            ),
            server_default="draft",
            nullable=True,
        ),
    )
    op.add_column("news", sa.Column("slug", sa.String(200), nullable=True))
    _backfill_news_slugs(bind)
    bind.execute(
        sa.text(
            "UPDATE news SET status = "
            "CASE WHEN is_published THEN 'published' ELSE 'draft' END"
        )
    )
    op.alter_column("news", "status", nullable=False)
    op.alter_column("news", "slug", nullable=False)
    op.create_unique_constraint("uq_news_slug", "news", ["slug"])
    op.drop_column("news", "is_published")


def downgrade() -> None:
    op.add_column(
        "news",
        sa.Column(
            "is_published",
            sa.Boolean(),
            server_default="false",
            nullable=False,
        ),
    )
    op.get_bind().execute(
        sa.text("UPDATE news SET is_published = (status = 'published')")
    )
    op.drop_constraint("uq_news_slug", "news", type_="unique")
    op.drop_column("news", "slug")
    op.drop_column("news", "status")
    op.add_column(
        "notices",
        sa.Column(
            "is_published",
            sa.Boolean(),
            server_default="false",
            nullable=False,
        ),
    )
    op.get_bind().execute(
        sa.text("UPDATE notices SET is_published = (status = 'published')")
    )
    op.drop_column("notices", "category")
    op.drop_column("notices", "is_pinned")
    op.drop_column("notices", "status")

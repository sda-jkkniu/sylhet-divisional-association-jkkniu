"""Phase 14 Step 2: gallery album status, media caption_bn.

- Gallery albums gain ``status`` (draft/published). Existing
  albums are backfilled as ``published`` (the seed album was
  already shown publicly), then the column is made NOT NULL.
- Gallery media gains ``caption_bn`` for bilingual captions.

Revision ID: 63a159d09c7e
Revises: 52dde9692b08
Create Date: 2026-11-29
"""

import sqlalchemy as sa

from alembic import op

revision = "63a159d09c7e"
down_revision = "52dde9692b08"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "gallery_albums",
        sa.Column(
            "status",
            sa.Enum(
                "DRAFT",
                "PUBLISHED",
                name="gallery_album_status",
                native_enum=False,
            ),
            server_default="draft",
            nullable=True,
        ),
    )
    op.get_bind().execute(sa.text("UPDATE gallery_albums SET status = 'published'"))
    op.alter_column("gallery_albums", "status", nullable=False)
    op.add_column("gallery_media", sa.Column("caption_bn", sa.String(500)))


def downgrade() -> None:
    op.drop_column("gallery_media", "caption_bn")
    op.drop_column("gallery_albums", "status")

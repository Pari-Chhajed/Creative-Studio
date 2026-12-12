"""post metrics and platform media id

Revision ID: 0006
Revises: 0005
Create Date: 2026-12-13
"""
from alembic import op
import sqlalchemy as sa

revision = "0006"
down_revision = "0005"
branch_labels = None
depends_on = None
INTS = ("views", "reach", "likes", "comments", "saves", "shares", "profile_visits", "follows")


def upgrade() -> None:
    op.add_column("calendar_items", sa.Column("external_id", sa.String(100)))
    op.create_table("post_metrics",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("brand_id", sa.String(36), sa.ForeignKey("brands.id", ondelete="CASCADE"), nullable=False),
        sa.Column("item_id", sa.String(36), sa.ForeignKey("calendar_items.id", ondelete="CASCADE"), nullable=False),
        sa.Column("source", sa.String(12), nullable=False),
        sa.Column("captured_at", sa.DateTime(timezone=True), nullable=False),
        *[sa.Column(c, sa.BigInteger()) for c in INTS],
        sa.Column("note", sa.Text()))
    op.create_index("ix_post_metrics_brand_id", "post_metrics", ["brand_id"])
    op.create_index("ix_post_metrics_item_id", "post_metrics", ["item_id"])


def downgrade() -> None:
    op.drop_table("post_metrics")
    op.drop_column("calendar_items", "external_id")

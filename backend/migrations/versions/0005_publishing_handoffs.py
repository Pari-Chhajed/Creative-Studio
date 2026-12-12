"""publishing fields on calendar items, publish attempts, external-tool hand-offs

Revision ID: 0005
Revises: 0004
Create Date: 2026-12-13
"""
from alembic import op
import sqlalchemy as sa

revision = "0005"
down_revision = "0004"
branch_labels = None
depends_on = None
TS = lambda: sa.DateTime(timezone=True)


def upgrade() -> None:
    with op.batch_alter_table("calendar_items") as b:
        b.add_column(sa.Column("media_asset_id", sa.String(36)))
        b.add_column(sa.Column("platform", sa.String(20), nullable=False, server_default="instagram"))
        b.add_column(sa.Column("approved_at", TS()))
        b.add_column(sa.Column("published_at", TS()))
        b.add_column(sa.Column("post_url", sa.String(1000)))
        b.create_foreign_key("fk_calendar_media_asset", "assets", ["media_asset_id"], ["id"], ondelete="SET NULL")

    op.create_table("publish_attempts",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("brand_id", sa.String(36), sa.ForeignKey("brands.id", ondelete="CASCADE"), nullable=False),
        sa.Column("item_id", sa.String(36), sa.ForeignKey("calendar_items.id", ondelete="CASCADE"), nullable=False),
        sa.Column("method", sa.String(10), nullable=False),
        sa.Column("status", sa.String(10), nullable=False),
        sa.Column("detail", sa.Text()),
        sa.Column("created_at", TS(), nullable=False),
        sa.Column("finished_at", TS()))
    op.create_index("ix_publish_attempts_brand_id", "publish_attempts", ["brand_id"])
    op.create_index("ix_publish_attempts_item_id", "publish_attempts", ["item_id"])

    op.create_table("handoffs",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("brand_id", sa.String(36), sa.ForeignKey("brands.id", ondelete="CASCADE"), nullable=False),
        sa.Column("tool_key", sa.String(30), nullable=False),
        sa.Column("tool_name", sa.String(100), nullable=False),
        sa.Column("tool_url", sa.String(500)),
        sa.Column("purpose", sa.String(30), nullable=False),
        sa.Column("title", sa.String(200), nullable=False),
        sa.Column("brief", sa.Text(), nullable=False),
        sa.Column("artifact_id", sa.String(36), sa.ForeignKey("artifacts.id", ondelete="SET NULL")),
        sa.Column("status", sa.String(15), nullable=False, server_default="waiting"),
        sa.Column("returned_asset_id", sa.String(36), sa.ForeignKey("assets.id", ondelete="SET NULL")),
        sa.Column("notes", sa.Text()),
        sa.Column("created_at", TS(), nullable=False),
        sa.Column("updated_at", TS(), nullable=False))
    op.create_index("ix_handoffs_brand_id", "handoffs", ["brand_id"])
    op.create_index("ix_handoffs_status", "handoffs", ["status"])


def downgrade() -> None:
    op.drop_table("handoffs")
    op.drop_table("publish_attempts")
    with op.batch_alter_table("calendar_items") as b:
        b.drop_constraint("fk_calendar_media_asset", type_="foreignkey")
        for c in ("post_url", "published_at", "approved_at", "platform", "media_asset_id"):
            b.drop_column(c)

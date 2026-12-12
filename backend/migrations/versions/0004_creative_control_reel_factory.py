"""creative rules, trend observations, audio licence fields, render jobs, app settings

Revision ID: 0004
Revises: 0003
Create Date: 2026-12-13
"""
from alembic import op
import sqlalchemy as sa

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None
TS = lambda: sa.DateTime(timezone=True)


def upgrade() -> None:
    op.add_column("brand_profiles", sa.Column("creative_rules", sa.Text()))
    op.add_column("assets", sa.Column("license_source", sa.String(300)))
    op.add_column("assets", sa.Column("permitted_use", sa.String(300)))
    op.create_table("app_settings",
        sa.Column("key", sa.String(80), primary_key=True),
        sa.Column("value", sa.JSON(), nullable=False),
        sa.Column("updated_at", TS(), nullable=False))
    op.create_table("trend_observations",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("brand_id", sa.String(36), sa.ForeignKey("brands.id", ondelete="CASCADE"), nullable=False),
        sa.Column("kind", sa.String(20), nullable=False),
        sa.Column("topic", sa.String(200), nullable=False),
        sa.Column("summary", sa.Text()),
        sa.Column("source_url", sa.String(1000)),
        sa.Column("source_title", sa.String(300)),
        sa.Column("observed_at", TS(), nullable=False),
        sa.Column("confidence", sa.String(10), nullable=False),
        sa.Column("origin", sa.String(20), nullable=False),
        sa.Column("created_at", TS(), nullable=False))
    op.create_index("ix_trend_observations_brand_id", "trend_observations", ["brand_id"])
    op.create_index("ix_trend_observations_observed_at", "trend_observations", ["observed_at"])
    op.create_table("render_jobs",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("brand_id", sa.String(36), sa.ForeignKey("brands.id", ondelete="CASCADE"), nullable=False),
        sa.Column("kind", sa.String(30), nullable=False),
        sa.Column("title", sa.String(200), nullable=False),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("params", sa.JSON(), nullable=False),
        sa.Column("output_asset_id", sa.String(36), sa.ForeignKey("assets.id", ondelete="SET NULL")),
        sa.Column("warnings", sa.JSON(), nullable=False),
        sa.Column("error", sa.Text()),
        sa.Column("log_tail", sa.Text()),
        sa.Column("created_at", TS(), nullable=False),
        sa.Column("finished_at", TS()))
    op.create_index("ix_render_jobs_brand_id", "render_jobs", ["brand_id"])
    op.create_index("ix_render_jobs_status", "render_jobs", ["status"])


def downgrade() -> None:
    op.drop_table("render_jobs")
    op.drop_table("trend_observations")
    op.drop_table("app_settings")
    op.drop_column("assets", "permitted_use")
    op.drop_column("assets", "license_source")
    op.drop_column("brand_profiles", "creative_rules")

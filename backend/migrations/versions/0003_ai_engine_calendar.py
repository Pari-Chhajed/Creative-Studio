"""AI workflow engine, artifacts, content calendar

Revision ID: 0003
Revises: 0002
Create Date: 2026-12-12
"""
from alembic import op
import sqlalchemy as sa

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None
TS = lambda: sa.DateTime(timezone=True)
FK = lambda t, **kw: sa.ForeignKey(t, **kw)


def upgrade() -> None:
    op.create_table(
        "workflow_runs",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("brand_id", sa.String(36), FK("brands.id", ondelete="CASCADE"), nullable=False),
        sa.Column("workflow_key", sa.String(60), nullable=False),
        sa.Column("title", sa.String(200), nullable=False),
        sa.Column("status", sa.String(30), nullable=False),
        sa.Column("input", sa.JSON(), nullable=False),
        sa.Column("provider", sa.String(40), nullable=False),
        sa.Column("outcome", sa.String(300)),
        sa.Column("error", sa.Text()),
        sa.Column("created_at", TS(), nullable=False),
        sa.Column("updated_at", TS(), nullable=False),
    )
    op.create_index("ix_workflow_runs_brand_id", "workflow_runs", ["brand_id"])
    op.create_index("ix_workflow_runs_status", "workflow_runs", ["status"])
    op.create_table(
        "run_steps",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("run_id", sa.String(36), FK("workflow_runs.id", ondelete="CASCADE"), nullable=False),
        sa.Column("idx", sa.Integer(), nullable=False),
        sa.Column("key", sa.String(60), nullable=False),
        sa.Column("kind", sa.String(20), nullable=False),
        sa.Column("agent", sa.String(60), nullable=False),
        sa.Column("status", sa.String(30), nullable=False),
        sa.Column("prompt", sa.Text()),
        sa.Column("output", sa.JSON()),
        sa.Column("decision", sa.JSON()),
        sa.Column("tokens_in", sa.Integer(), nullable=False),
        sa.Column("tokens_out", sa.Integer(), nullable=False),
        sa.Column("error", sa.Text()),
        sa.Column("started_at", TS(), nullable=False),
        sa.Column("finished_at", TS()),
    )
    op.create_index("ix_run_steps_run_id", "run_steps", ["run_id"])
    op.create_table(
        "artifacts",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("brand_id", sa.String(36), FK("brands.id", ondelete="CASCADE"), nullable=False),
        sa.Column("run_id", sa.String(36), FK("workflow_runs.id", ondelete="SET NULL")),
        sa.Column("kind", sa.String(30), nullable=False),
        sa.Column("title", sa.String(200), nullable=False),
        sa.Column("content", sa.JSON(), nullable=False),
        sa.Column("created_at", TS(), nullable=False),
    )
    op.create_index("ix_artifacts_brand_id", "artifacts", ["brand_id"])
    op.create_table(
        "calendar_items",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("brand_id", sa.String(36), FK("brands.id", ondelete="CASCADE"), nullable=False),
        sa.Column("artifact_id", sa.String(36), FK("artifacts.id", ondelete="SET NULL")),
        sa.Column("title", sa.String(200), nullable=False),
        sa.Column("content_type", sa.String(20), nullable=False),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("scheduled_for", TS()),
        sa.Column("caption", sa.Text()),
        sa.Column("hashtags", sa.JSON(), nullable=False),
        sa.Column("notes", sa.Text()),
        sa.Column("created_at", TS(), nullable=False),
        sa.Column("updated_at", TS(), nullable=False),
    )
    op.create_index("ix_calendar_items_brand_id", "calendar_items", ["brand_id"])
    op.create_index("ix_calendar_items_status", "calendar_items", ["status"])
    op.create_index("ix_calendar_items_scheduled_for", "calendar_items", ["scheduled_for"])


def downgrade() -> None:
    for t in ("calendar_items", "artifacts", "run_steps", "workflow_runs"):
        op.drop_table(t)

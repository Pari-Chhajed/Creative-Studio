"""brand brain: profiles, products, knowledge items, assets

Revision ID: 0002
Revises: 0001
Create Date: 2026-12-12
"""
from alembic import op
import sqlalchemy as sa

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None

TS = lambda: sa.DateTime(timezone=True)


def upgrade() -> None:
    op.create_table(
        "brand_profiles",
        sa.Column("brand_id", sa.String(36), sa.ForeignKey("brands.id", ondelete="CASCADE"), primary_key=True),
        *[sa.Column(n, sa.Text()) for n in ("story", "mission", "positioning", "audience", "customer_problems",
                                             "tone_of_voice", "visual_identity", "pricing_offers",
                                             "claims_allowed", "claims_restricted")],
        sa.Column("colors", sa.JSON(), nullable=False),
        sa.Column("fonts", sa.JSON(), nullable=False),
        sa.Column("socials", sa.JSON(), nullable=False),
        sa.Column("created_at", TS(), nullable=False),
        sa.Column("updated_at", TS(), nullable=False),
    )
    op.create_table(
        "products",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("brand_id", sa.String(36), sa.ForeignKey("brands.id", ondelete="CASCADE"), nullable=False),
        sa.Column("name", sa.String(200), nullable=False),
        sa.Column("sku", sa.String(100)),
        sa.Column("category", sa.String(100)),
        sa.Column("price_text", sa.String(100)),
        sa.Column("description", sa.Text()),
        sa.Column("features", sa.JSON(), nullable=False),
        sa.Column("restrictions", sa.Text()),
        sa.Column("created_at", TS(), nullable=False),
        sa.Column("updated_at", TS(), nullable=False),
    )
    op.create_index("ix_products_brand_id", "products", ["brand_id"])
    op.create_table(
        "knowledge_items",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("brand_id", sa.String(36), sa.ForeignKey("brands.id", ondelete="CASCADE"), nullable=False),
        sa.Column("kind", sa.String(30), nullable=False),
        sa.Column("title", sa.String(200), nullable=False),
        sa.Column("url", sa.String(1000)),
        sa.Column("body", sa.Text()),
        sa.Column("meta", sa.JSON(), nullable=False),
        sa.Column("created_at", TS(), nullable=False),
        sa.Column("updated_at", TS(), nullable=False),
    )
    op.create_index("ix_knowledge_items_brand_id", "knowledge_items", ["brand_id"])
    op.create_index("ix_knowledge_items_kind", "knowledge_items", ["kind"])
    op.create_table(
        "assets",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("brand_id", sa.String(36), sa.ForeignKey("brands.id", ondelete="CASCADE"), nullable=False),
        sa.Column("product_id", sa.String(36), sa.ForeignKey("products.id", ondelete="SET NULL")),
        sa.Column("kind", sa.String(20), nullable=False),
        sa.Column("original_name", sa.String(255), nullable=False),
        sa.Column("storage_key", sa.String(500), nullable=False, unique=True),
        sa.Column("mime_type", sa.String(100), nullable=False),
        sa.Column("size_bytes", sa.BigInteger(), nullable=False),
        sa.Column("sha256", sa.String(64), nullable=False),
        sa.Column("rights", sa.String(30), nullable=False),
        sa.Column("license_note", sa.Text()),
        sa.Column("notes", sa.Text()),
        sa.Column("created_at", TS(), nullable=False),
    )
    op.create_index("ix_assets_brand_id", "assets", ["brand_id"])
    op.create_index("ix_assets_product_id", "assets", ["product_id"])


def downgrade() -> None:
    for t in ("assets", "knowledge_items", "products", "brand_profiles"):
        op.drop_table(t)

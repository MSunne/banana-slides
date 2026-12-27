"""Add global admin-only export settings columns to platform_settings.

Revision ID: d4e5f6a7b804
Revises: c9d4e6f20a03
Create Date: 2026-12-27 17:05:00.000000
"""
from alembic import op
import sqlalchemy as sa


revision = "d4e5f6a7b804"
down_revision = "c9d4e6f20a03"
branch_labels = None
depends_on = None


def _has_table(inspector, table_name: str) -> bool:
    return table_name in inspector.get_table_names()


def _has_column(inspector, table_name: str, column_name: str) -> bool:
    if not _has_table(inspector, table_name):
        return False
    return any(col["name"] == column_name for col in inspector.get_columns(table_name))


def upgrade():
    bind = op.get_bind()
    inspector = sa.inspect(bind)

    if not _has_table(inspector, "platform_settings"):
        return

    new_cols = [
        (
            "export_extractor_method",
            sa.Column("export_extractor_method", sa.String(length=50), nullable=False, server_default="hybrid"),
        ),
        (
            "export_inpaint_method",
            sa.Column("export_inpaint_method", sa.String(length=50), nullable=False, server_default="hybrid"),
        ),
        (
            "enable_icon_subject_extraction",
            sa.Column("enable_icon_subject_extraction", sa.Boolean(), nullable=False, server_default=sa.text("1")),
        ),
        (
            "export_allow_partial",
            sa.Column("export_allow_partial", sa.Boolean(), nullable=False, server_default=sa.text("0")),
        ),
    ]
    to_add = [col for name, col in new_cols if not _has_column(inspector, "platform_settings", name)]
    if to_add:
        with op.batch_alter_table("platform_settings") as batch_op:
            for col in to_add:
                batch_op.add_column(col)


def downgrade():
    bind = op.get_bind()
    inspector = sa.inspect(bind)

    if not _has_table(inspector, "platform_settings"):
        return

    cols = [
        "export_extractor_method",
        "export_inpaint_method",
        "enable_icon_subject_extraction",
        "export_allow_partial",
    ]
    existing = [c for c in cols if _has_column(inspector, "platform_settings", c)]
    if existing:
        with op.batch_alter_table("platform_settings") as batch_op:
            for name in existing:
                batch_op.drop_column(name)

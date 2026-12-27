"""Update default_daily_project_limit default from 10 to 3.

Revision ID: b8c3d5e91f02
Revises: f2a9c4e18b01
Create Date: 2026-12-27 16:48:00.000000
"""
from alembic import op
import sqlalchemy as sa


revision = "b8c3d5e91f02"
down_revision = "f2a9c4e18b01"
branch_labels = None
depends_on = None


def upgrade():
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    if "platform_settings" not in inspector.get_table_names():
        return

    with op.batch_alter_table("platform_settings") as batch_op:
        batch_op.alter_column(
            "default_daily_project_limit",
            existing_type=sa.Integer(),
            nullable=False,
            server_default="3",
        )

    # Update untouched rows that still hold the legacy default value (10)
    bind.execute(
        sa.text(
            "UPDATE platform_settings "
            "SET default_daily_project_limit = 3 "
            "WHERE id = 1 AND default_daily_project_limit = 10"
        )
    )


def downgrade():
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    if "platform_settings" not in inspector.get_table_names():
        return

    with op.batch_alter_table("platform_settings") as batch_op:
        batch_op.alter_column(
            "default_daily_project_limit",
            existing_type=sa.Integer(),
            nullable=False,
            server_default="10",
        )

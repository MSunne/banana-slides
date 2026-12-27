"""Add Qiniu Cloud object storage settings & project_export_artifacts table.

Revision ID: c9d4e6f20a03
Revises: b8c3d5e91f02
Create Date: 2026-12-27 17:02:00.000000
"""
from alembic import op
import sqlalchemy as sa


revision = "c9d4e6f20a03"
down_revision = "b8c3d5e91f02"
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

    if _has_table(inspector, "platform_settings"):
        new_cols = [
            ("storage_provider", sa.Column("storage_provider", sa.String(length=20), nullable=False, server_default="qiniu")),
            ("qiniu_endpoint", sa.Column("qiniu_endpoint", sa.String(length=255), nullable=False, server_default="https://s3.cn-south-1.qiniucs.com")),
            ("qiniu_upload_url", sa.Column("qiniu_upload_url", sa.String(length=255), nullable=True)),
            ("qiniu_public_domain", sa.Column("qiniu_public_domain", sa.String(length=255), nullable=False, server_default="https://edoss.sunne.xyz")),
            ("qiniu_use_https", sa.Column("qiniu_use_https", sa.Boolean(), nullable=False, server_default=sa.text("1"))),
            ("qiniu_access_key", sa.Column("qiniu_access_key", sa.String(length=255), nullable=True)),
            ("qiniu_secret_key", sa.Column("qiniu_secret_key", sa.String(length=255), nullable=True)),
            ("qiniu_bucket", sa.Column("qiniu_bucket", sa.String(length=128), nullable=False, server_default="udk")),
            ("qiniu_prefix", sa.Column("qiniu_prefix", sa.String(length=128), nullable=False, server_default="lxx-ppt")),
            ("qiniu_bucket_access", sa.Column("qiniu_bucket_access", sa.String(length=20), nullable=False, server_default="public")),
            ("file_retention_days", sa.Column("file_retention_days", sa.Integer(), nullable=False, server_default="14")),
        ]
        to_add = [col for name, col in new_cols if not _has_column(inspector, "platform_settings", name)]
        if to_add:
            with op.batch_alter_table("platform_settings") as batch_op:
                for col in to_add:
                    batch_op.add_column(col)

    if not _has_table(inspector, "project_export_artifacts"):
        op.create_table(
            "project_export_artifacts",
            sa.Column("id", sa.String(length=36), nullable=False),
            sa.Column("project_id", sa.String(length=36), nullable=False),
            sa.Column("teacher_id", sa.String(length=36), nullable=True),
            sa.Column("task_id", sa.String(length=36), nullable=True),
            sa.Column("filename", sa.String(length=255), nullable=False),
            sa.Column("file_type", sa.String(length=32), nullable=False, server_default="other"),
            sa.Column("file_size", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("storage_provider", sa.String(length=20), nullable=False, server_default="local"),
            sa.Column("storage_key", sa.String(length=500), nullable=False),
            sa.Column("sha256", sa.String(length=64), nullable=True),
            sa.Column("created_at", sa.DateTime(), nullable=False),
            sa.Column("expires_at", sa.DateTime(), nullable=True),
            sa.ForeignKeyConstraint(["project_id"], ["projects.id"], ondelete="CASCADE"),
            sa.ForeignKeyConstraint(["teacher_id"], ["teachers.id"]),
            sa.PrimaryKeyConstraint("id"),
        )
        op.create_index("ix_project_export_artifacts_project_id", "project_export_artifacts", ["project_id"])
        op.create_index("ix_project_export_artifacts_teacher_id", "project_export_artifacts", ["teacher_id"])
        op.create_index("ix_project_export_artifacts_task_id", "project_export_artifacts", ["task_id"])
        op.create_index("ix_project_export_artifacts_created_at", "project_export_artifacts", ["created_at"])
        op.create_index("ix_project_export_artifacts_expires_at", "project_export_artifacts", ["expires_at"])


def downgrade():
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    if _has_table(inspector, "project_export_artifacts"):
        op.drop_table("project_export_artifacts")

    if _has_table(inspector, "platform_settings"):
        cols = [
            "storage_provider",
            "qiniu_endpoint",
            "qiniu_upload_url",
            "qiniu_public_domain",
            "qiniu_use_https",
            "qiniu_access_key",
            "qiniu_secret_key",
            "qiniu_bucket",
            "qiniu_prefix",
            "qiniu_bucket_access",
            "file_retention_days",
        ]
        existing = [c for c in cols if _has_column(inspector, "platform_settings", c)]
        if existing:
            with op.batch_alter_table("platform_settings") as batch_op:
                for name in existing:
                    batch_op.drop_column(name)

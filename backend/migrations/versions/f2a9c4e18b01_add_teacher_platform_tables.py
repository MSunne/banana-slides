"""Add teacher platform tables (SQL settings, teachers, admin, SMS OTP, invite codes, audit) and teacher_id isolation columns.

Revision ID: f2a9c4e18b01
Revises: e72c8f1a903b
Create Date: 2026-12-27 13:50:00.000000
"""
from alembic import op
import sqlalchemy as sa


revision = "f2a9c4e18b01"
down_revision = "e72c8f1a903b"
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
        op.create_table(
            "platform_settings",
            sa.Column("id", sa.Integer(), nullable=False),
            sa.Column("brand_name", sa.String(length=120), nullable=False, server_default="理想学 · 教师备课"),
            sa.Column("brand_subtitle", sa.String(length=255), nullable=False, server_default="把时间还给课堂，让每一节好课更从容"),
            sa.Column("brand_tagline", sa.String(length=255), nullable=False, server_default="专为一线教师免费开放的备课课件工作台"),
            sa.Column("brand_logo_url", sa.String(length=500), nullable=True),
            sa.Column("footer_copyright", sa.String(length=255), nullable=False, server_default="理想学 · 教师免费备课平台"),
            sa.Column("icp_number", sa.String(length=120), nullable=True),
            sa.Column("contact_info", sa.String(length=255), nullable=True),
            sa.Column("allow_registration", sa.Boolean(), nullable=False, server_default=sa.text("1")),
            sa.Column("auth_mode", sa.String(length=32), nullable=False, server_default="password_only"),
            sa.Column("teacher_auto_approve", sa.Boolean(), nullable=False, server_default=sa.text("1")),
            sa.Column("require_invite_code", sa.Boolean(), nullable=False, server_default=sa.text("0")),
            sa.Column("default_daily_project_limit", sa.Integer(), nullable=False, server_default="10"),
            sa.Column("default_daily_image_limit", sa.Integer(), nullable=False, server_default="80"),
            sa.Column("default_total_project_limit", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("sms_enabled", sa.Boolean(), nullable=False, server_default=sa.text("0")),
            sa.Column("sms_provider", sa.String(length=32), nullable=False, server_default="aliyun_dypnsapi"),
            sa.Column("sms_access_key_id", sa.String(length=255), nullable=True),
            sa.Column("sms_access_key_secret", sa.String(length=255), nullable=True),
            sa.Column("sms_sign_name", sa.String(length=128), nullable=True),
            sa.Column("sms_template_code", sa.String(length=128), nullable=True),
            sa.Column("sms_template_param", sa.String(length=500), nullable=True),
            sa.Column("sms_endpoint", sa.String(length=255), nullable=True),
            sa.Column("sms_region_id", sa.String(length=64), nullable=True),
            sa.Column("sms_scheme_name", sa.String(length=128), nullable=True),
            sa.Column("sms_country_code", sa.String(length=16), nullable=True),
            sa.Column("sms_out_id", sa.String(length=128), nullable=True),
            sa.Column("sms_up_extend_code", sa.String(length=64), nullable=True),
            sa.Column("sms_extra_params_json", sa.Text(), nullable=True),
            sa.Column("sms_code_ttl_seconds", sa.Integer(), nullable=False, server_default="300"),
            sa.Column("sms_cooldown_seconds", sa.Integer(), nullable=False, server_default="60"),
            sa.Column("sms_daily_limit_per_phone", sa.Integer(), nullable=False, server_default="10"),
            sa.Column("jwt_secret", sa.String(length=128), nullable=True),
            sa.Column("terms_version", sa.String(length=32), nullable=False, server_default="2026-01"),
            sa.Column("terms_content", sa.Text(), nullable=True),
            sa.Column("privacy_content", sa.Text(), nullable=True),
            sa.Column("created_at", sa.DateTime(), nullable=False),
            sa.Column("updated_at", sa.DateTime(), nullable=False),
            sa.PrimaryKeyConstraint("id"),
        )

    if not _has_table(inspector, "teachers"):
        op.create_table(
            "teachers",
            sa.Column("id", sa.String(length=36), nullable=False),
            sa.Column("phone", sa.String(length=20), nullable=False),
            sa.Column("password_hash", sa.String(length=255), nullable=True),
            sa.Column("name", sa.String(length=64), nullable=False),
            sa.Column("school", sa.String(length=128), nullable=False),
            sa.Column("stage", sa.String(length=32), nullable=True),
            sa.Column("subject", sa.String(length=64), nullable=True),
            sa.Column("avatar_url", sa.String(length=500), nullable=True),
            sa.Column("status", sa.String(length=20), nullable=False, server_default="approved"),
            sa.Column("reject_reason", sa.String(length=255), nullable=True),
            sa.Column("admin_note", sa.Text(), nullable=True),
            sa.Column("authorized_by", sa.String(length=64), nullable=True),
            sa.Column("authorized_at", sa.DateTime(), nullable=True),
            sa.Column("daily_project_limit", sa.Integer(), nullable=True),
            sa.Column("daily_image_limit", sa.Integer(), nullable=True),
            sa.Column("preferences_json", sa.Text(), nullable=True),
            sa.Column("invite_code_used", sa.String(length=64), nullable=True),
            sa.Column("agreed_terms_at", sa.DateTime(), nullable=True),
            sa.Column("agreed_terms_version", sa.String(length=32), nullable=True),
            sa.Column("last_login_at", sa.DateTime(), nullable=True),
            sa.Column("created_at", sa.DateTime(), nullable=False),
            sa.Column("updated_at", sa.DateTime(), nullable=False),
            sa.PrimaryKeyConstraint("id"),
            sa.UniqueConstraint("phone"),
        )
        op.create_index("ix_teachers_phone", "teachers", ["phone"], unique=True)
        op.create_index("ix_teachers_status", "teachers", ["status"])
        op.create_index("ix_teachers_created_at", "teachers", ["created_at"])

    if not _has_table(inspector, "teacher_usage_logs"):
        op.create_table(
            "teacher_usage_logs",
            sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
            sa.Column("teacher_id", sa.String(length=36), nullable=False),
            sa.Column("action_type", sa.String(length=32), nullable=False),
            sa.Column("project_id", sa.String(length=36), nullable=True),
            sa.Column("count", sa.Integer(), nullable=False, server_default="1"),
            sa.Column("usage_date", sa.String(length=10), nullable=False),
            sa.Column("created_at", sa.DateTime(), nullable=False),
            sa.ForeignKeyConstraint(["teacher_id"], ["teachers.id"]),
            sa.PrimaryKeyConstraint("id"),
        )
        op.create_index("ix_teacher_usage_logs_teacher_id", "teacher_usage_logs", ["teacher_id"])
        op.create_index("ix_teacher_usage_logs_action_type", "teacher_usage_logs", ["action_type"])
        op.create_index("ix_teacher_usage_logs_usage_date", "teacher_usage_logs", ["usage_date"])
        op.create_index("ix_teacher_usage_logs_created_at", "teacher_usage_logs", ["created_at"])

    if not _has_table(inspector, "invite_codes"):
        op.create_table(
            "invite_codes",
            sa.Column("id", sa.String(length=36), nullable=False),
            sa.Column("code", sa.String(length=32), nullable=False),
            sa.Column("label", sa.String(length=128), nullable=False, server_default=""),
            sa.Column("school_hint", sa.String(length=128), nullable=True),
            sa.Column("max_uses", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("used_count", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("auto_approve", sa.Boolean(), nullable=False, server_default=sa.text("1")),
            sa.Column("expires_at", sa.DateTime(), nullable=True),
            sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("1")),
            sa.Column("created_by", sa.String(length=64), nullable=True),
            sa.Column("created_at", sa.DateTime(), nullable=False),
            sa.PrimaryKeyConstraint("id"),
            sa.UniqueConstraint("code"),
        )
        op.create_index("ix_invite_codes_code", "invite_codes", ["code"], unique=True)

    if not _has_table(inspector, "sms_verification_codes"):
        op.create_table(
            "sms_verification_codes",
            sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
            sa.Column("phone", sa.String(length=20), nullable=False),
            sa.Column("purpose", sa.String(length=32), nullable=False, server_default="auth"),
            sa.Column("code_hash", sa.String(length=128), nullable=False),
            sa.Column("expires_at", sa.DateTime(), nullable=False),
            sa.Column("used_at", sa.DateTime(), nullable=True),
            sa.Column("attempts", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("ip_address", sa.String(length=64), nullable=True),
            sa.Column("created_at", sa.DateTime(), nullable=False),
            sa.PrimaryKeyConstraint("id"),
        )
        op.create_index("ix_sms_verification_codes_phone", "sms_verification_codes", ["phone"])
        op.create_index("ix_sms_verification_codes_created_at", "sms_verification_codes", ["created_at"])

    if not _has_table(inspector, "admin_users"):
        op.create_table(
            "admin_users",
            sa.Column("id", sa.String(length=36), nullable=False),
            sa.Column("username", sa.String(length=64), nullable=False),
            sa.Column("password_hash", sa.String(length=255), nullable=False),
            sa.Column("display_name", sa.String(length=64), nullable=False, server_default="平台管理员"),
            sa.Column("role", sa.String(length=32), nullable=False, server_default="super_admin"),
            sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("1")),
            sa.Column("last_login_at", sa.DateTime(), nullable=True),
            sa.Column("created_at", sa.DateTime(), nullable=False),
            sa.Column("updated_at", sa.DateTime(), nullable=False),
            sa.PrimaryKeyConstraint("id"),
            sa.UniqueConstraint("username"),
        )
        op.create_index("ix_admin_users_username", "admin_users", ["username"], unique=True)

    if not _has_table(inspector, "admin_audit_logs"):
        op.create_table(
            "admin_audit_logs",
            sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
            sa.Column("admin_id", sa.String(length=36), nullable=True),
            sa.Column("admin_username", sa.String(length=64), nullable=False),
            sa.Column("action", sa.String(length=64), nullable=False),
            sa.Column("target_type", sa.String(length=32), nullable=True),
            sa.Column("target_id", sa.String(length=64), nullable=True),
            sa.Column("detail_json", sa.Text(), nullable=True),
            sa.Column("ip_address", sa.String(length=64), nullable=True),
            sa.Column("created_at", sa.DateTime(), nullable=False),
            sa.PrimaryKeyConstraint("id"),
        )
        op.create_index("ix_admin_audit_logs_admin_id", "admin_audit_logs", ["admin_id"])
        op.create_index("ix_admin_audit_logs_action", "admin_audit_logs", ["action"])
        op.create_index("ix_admin_audit_logs_created_at", "admin_audit_logs", ["created_at"])

    # Add teacher_id column to tenant-scoped tables safely (works on SQLite & Postgres/MySQL)
    for table_name in (
        "projects",
        "materials",
        "user_templates",
        "user_style_templates",
        "reference_files",
    ):
        if _has_table(inspector, table_name) and not _has_column(inspector, table_name, "teacher_id"):
            with op.batch_alter_table(table_name) as batch_op:
                batch_op.add_column(sa.Column("teacher_id", sa.String(length=36), nullable=True))
                batch_op.create_index(f"ix_{table_name}_teacher_id", ["teacher_id"])


def downgrade():
    bind = op.get_bind()
    inspector = sa.inspect(bind)

    for table_name in (
        "reference_files",
        "user_style_templates",
        "user_templates",
        "materials",
        "projects",
    ):
        if _has_column(inspector, table_name, "teacher_id"):
            with op.batch_alter_table(table_name) as batch_op:
                batch_op.drop_index(f"ix_{table_name}_teacher_id")
                batch_op.drop_column("teacher_id")

    for table_name in (
        "admin_audit_logs",
        "admin_users",
        "sms_verification_codes",
        "invite_codes",
        "teacher_usage_logs",
        "teachers",
        "platform_settings",
    ):
        if _has_table(inspector, table_name):
            op.drop_table(table_name)

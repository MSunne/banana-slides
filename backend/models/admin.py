"""Admin user accounts and audit logs stored in SQL."""
import json
import uuid
from datetime import datetime, timezone
from . import db


def _utcnow_naive():
    return datetime.now(timezone.utc).replace(tzinfo=None)


def _iso_utc(dt):
    if not dt:
        return None
    return dt.isoformat() + "Z" if not dt.tzinfo else dt.isoformat()


class AdminUser(db.Model):
    """SQL-stored administrator account (no .env edit or restart needed to manage)."""

    __tablename__ = "admin_users"

    id = db.Column(db.String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    username = db.Column(db.String(64), unique=True, nullable=False, index=True)
    password_hash = db.Column(db.String(255), nullable=False)
    display_name = db.Column(db.String(64), nullable=False, default="平台管理员")
    role = db.Column(db.String(32), nullable=False, default="super_admin")  # super_admin | operator
    is_active = db.Column(db.Boolean, nullable=False, default=True)
    last_login_at = db.Column(db.DateTime, nullable=True)
    created_at = db.Column(db.DateTime, nullable=False, default=_utcnow_naive)
    updated_at = db.Column(
        db.DateTime, nullable=False, default=_utcnow_naive, onupdate=_utcnow_naive
    )

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "username": self.username,
            "display_name": self.display_name,
            "role": self.role,
            "is_active": bool(self.is_active),
            "last_login_at": _iso_utc(self.last_login_at),
            "created_at": _iso_utc(self.created_at),
            "updated_at": _iso_utc(self.updated_at),
        }


class AdminAuditLog(db.Model):
    """Audit trail of all administrative user/authorization/settings actions."""

    __tablename__ = "admin_audit_logs"

    id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    admin_id = db.Column(db.String(36), nullable=True, index=True)
    admin_username = db.Column(db.String(64), nullable=False)
    action = db.Column(db.String(64), nullable=False, index=True)
    target_type = db.Column(db.String(32), nullable=True)
    target_id = db.Column(db.String(64), nullable=True)
    detail_json = db.Column(db.Text, nullable=True)
    ip_address = db.Column(db.String(64), nullable=True)
    created_at = db.Column(db.DateTime, nullable=False, default=_utcnow_naive, index=True)

    def to_dict(self) -> dict:
        detail = {}
        if self.detail_json:
            try:
                detail = json.loads(self.detail_json)
            except (json.JSONDecodeError, TypeError):
                detail = {"raw": self.detail_json}
        return {
            "id": self.id,
            "admin_id": self.admin_id,
            "admin_username": self.admin_username,
            "action": self.action,
            "target_type": self.target_type or "",
            "target_id": self.target_id or "",
            "detail": detail,
            "ip_address": self.ip_address or "",
            "created_at": _iso_utc(self.created_at),
        }

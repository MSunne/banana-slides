"""Teacher accounts, usage logs, invite codes, and SMS verification codes."""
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


TEACHER_STATUS_PENDING = "pending"
TEACHER_STATUS_APPROVED = "approved"
TEACHER_STATUS_REJECTED = "rejected"
TEACHER_STATUS_DISABLED = "disabled"
VALID_TEACHER_STATUSES = {
    TEACHER_STATUS_PENDING,
    TEACHER_STATUS_APPROVED,
    TEACHER_STATUS_REJECTED,
    TEACHER_STATUS_DISABLED,
}

PRESET_AVATARS = [
    {"id": "preset:warm-book", "label": "书卷暖橙", "bg": "#FDF3E7", "fg": "#D95F22"},
    {"id": "preset:sage-chalk", "label": "青松板书", "bg": "#ECFDF5", "fg": "#0F766E"},
    {"id": "preset:indigo-star", "label": "星图深蓝", "bg": "#EEF2FF", "fg": "#3730A3"},
    {"id": "preset:amber-lamp", "label": "案头暖灯", "bg": "#FFFBEB", "fg": "#B45309"},
    {"id": "preset:rose-ink", "label": "朱砂批注", "bg": "#FFF1F2", "fg": "#BE123C"},
    {"id": "preset:slate-lab", "label": "理科实验", "bg": "#F1F5F9", "fg": "#334155"},
]


class Teacher(db.Model):
    """Authenticated teacher account."""

    __tablename__ = "teachers"

    id = db.Column(db.String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    phone = db.Column(db.String(20), unique=True, nullable=False, index=True)
    password_hash = db.Column(db.String(255), nullable=True)

    name = db.Column(db.String(64), nullable=False)
    school = db.Column(db.String(128), nullable=False)
    stage = db.Column(db.String(32), nullable=True)  # 小学/初中/高中/高校/教培/其他
    subject = db.Column(db.String(64), nullable=True)
    avatar_url = db.Column(db.String(500), nullable=True, default="preset:warm-book")

    # pending | approved | rejected | disabled
    status = db.Column(db.String(20), nullable=False, default=TEACHER_STATUS_APPROVED, index=True)
    reject_reason = db.Column(db.String(255), nullable=True)
    admin_note = db.Column(db.Text, nullable=True)
    authorized_by = db.Column(db.String(64), nullable=True)
    authorized_at = db.Column(db.DateTime, nullable=True)

    # Optional per-teacher quota overrides (None = inherit global default; 0 = unlimited)
    daily_project_limit = db.Column(db.Integer, nullable=True)
    daily_image_limit = db.Column(db.Integer, nullable=True)

    # Personal non-sensitive editor preferences (JSON)
    preferences_json = db.Column(db.Text, nullable=True)

    invite_code_used = db.Column(db.String(64), nullable=True)
    agreed_terms_at = db.Column(db.DateTime, nullable=True)
    agreed_terms_version = db.Column(db.String(32), nullable=True)
    last_login_at = db.Column(db.DateTime, nullable=True)
    created_at = db.Column(db.DateTime, nullable=False, default=_utcnow_naive, index=True)
    updated_at = db.Column(
        db.DateTime, nullable=False, default=_utcnow_naive, onupdate=_utcnow_naive
    )

    def get_preferences(self) -> dict:
        if not self.preferences_json:
            return {}
        try:
            data = json.loads(self.preferences_json)
            return data if isinstance(data, dict) else {}
        except (json.JSONDecodeError, TypeError):
            return {}

    def set_preferences(self, updates: dict) -> dict:
        prefs = self.get_preferences()
        prefs.update(updates)
        self.preferences_json = json.dumps(prefs, ensure_ascii=False)
        return prefs

    def to_dict(self, include_admin_fields: bool = False) -> dict:
        from services.storage_service import get_storage_service, is_qiniu_ref

        raw_avatar = self.avatar_url or "preset:warm-book"
        if is_qiniu_ref(raw_avatar):
            resolved_avatar = get_storage_service().resolve_url(
                raw_avatar,
                thumbnail_width=256,
                thumbnail_height=256,
                thumbnail_mode=1,
                quality=88,
                image_format="webp",
            )
        else:
            resolved_avatar = raw_avatar

        data = {
            "id": self.id,
            "phone": self.phone,
            "name": self.name,
            "school": self.school,
            "stage": self.stage or "",
            "subject": self.subject or "",
            "avatar_url": resolved_avatar,
            "status": self.status,
            "reject_reason": self.reject_reason or "",
            "has_password": bool(self.password_hash),
            "preferences": self.get_preferences(),
            "agreed_terms_version": self.agreed_terms_version or "",
            "agreed_terms_at": _iso_utc(self.agreed_terms_at),
            "last_login_at": _iso_utc(self.last_login_at),
            "created_at": _iso_utc(self.created_at),
            "updated_at": _iso_utc(self.updated_at),
        }
        if include_admin_fields:
            data.update(
                {
                    "admin_note": self.admin_note or "",
                    "authorized_by": self.authorized_by or "",
                    "authorized_at": _iso_utc(self.authorized_at),
                    "daily_project_limit": self.daily_project_limit,
                    "daily_image_limit": self.daily_image_limit,
                    "invite_code_used": self.invite_code_used or "",
                }
            )
        return data


class TeacherUsageLog(db.Model):
    """Granular usage log for daily quota checks and admin analytics."""

    __tablename__ = "teacher_usage_logs"

    id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    teacher_id = db.Column(db.String(36), db.ForeignKey("teachers.id"), nullable=False, index=True)
    action_type = db.Column(db.String(32), nullable=False, index=True)
    project_id = db.Column(db.String(36), nullable=True)
    count = db.Column(db.Integer, nullable=False, default=1)
    usage_date = db.Column(db.String(10), nullable=False, index=True)  # YYYY-MM-DD (UTC+8 or UTC)
    created_at = db.Column(db.DateTime, nullable=False, default=_utcnow_naive, index=True)


class InviteCode(db.Model):
    """Invite codes managed live in Admin SQL."""

    __tablename__ = "invite_codes"

    id = db.Column(db.String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    code = db.Column(db.String(32), unique=True, nullable=False, index=True)
    label = db.Column(db.String(128), nullable=False, default="")
    school_hint = db.Column(db.String(128), nullable=True)
    max_uses = db.Column(db.Integer, nullable=False, default=0)  # 0 = unlimited
    used_count = db.Column(db.Integer, nullable=False, default=0)
    auto_approve = db.Column(db.Boolean, nullable=False, default=True)
    expires_at = db.Column(db.DateTime, nullable=True)
    is_active = db.Column(db.Boolean, nullable=False, default=True)
    created_by = db.Column(db.String(64), nullable=True)
    created_at = db.Column(db.DateTime, nullable=False, default=_utcnow_naive)

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "code": self.code,
            "label": self.label,
            "school_hint": self.school_hint or "",
            "max_uses": self.max_uses,
            "used_count": self.used_count,
            "auto_approve": bool(self.auto_approve),
            "expires_at": _iso_utc(self.expires_at),
            "is_active": bool(self.is_active),
            "created_by": self.created_by or "",
            "created_at": _iso_utc(self.created_at),
        }


class SmsVerificationCode(db.Model):
    """SQL-backed OTP verification codes with replay & brute-force protection."""

    __tablename__ = "sms_verification_codes"

    id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    phone = db.Column(db.String(20), nullable=False, index=True)
    purpose = db.Column(db.String(32), nullable=False, default="auth")
    code_hash = db.Column(db.String(128), nullable=False)
    expires_at = db.Column(db.DateTime, nullable=False)
    used_at = db.Column(db.DateTime, nullable=True)
    attempts = db.Column(db.Integer, nullable=False, default=0)
    ip_address = db.Column(db.String(64), nullable=True)
    created_at = db.Column(db.DateTime, nullable=False, default=_utcnow_naive, index=True)

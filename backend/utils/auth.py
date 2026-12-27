"""Dual-track HttpOnly Cookie auth (Teacher + Admin), admin bootstrap, audit & quota helpers."""
import json
import logging
import os
import secrets
from datetime import datetime, timedelta, timezone
from functools import wraps
from typing import Optional, Tuple

import jwt
from flask import current_app, g, request
from sqlalchemy import func
from werkzeug.security import check_password_hash, generate_password_hash

from models import (
    db,
    AdminAuditLog,
    AdminUser,
    PlatformSettings,
    Project,
    Teacher,
    TeacherUsageLog,
)
from models.teacher import (
    TEACHER_STATUS_APPROVED,
    TEACHER_STATUS_DISABLED,
    TEACHER_STATUS_PENDING,
    TEACHER_STATUS_REJECTED,
)
from utils.response import error_response

logger = logging.getLogger(__name__)

TEACHER_COOKIE_NAME = "edu_teacher_session"
ADMIN_COOKIE_NAME = "edu_admin_session"
TEACHER_SESSION_DAYS = 14
ADMIN_SESSION_HOURS = 12


def _utcnow_naive() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def _today_str() -> str:
    # Use UTC+8 business date for Chinese teachers
    cst = timezone(timedelta(hours=8))
    return datetime.now(cst).strftime("%Y-%m-%d")


def _get_jwt_secret() -> str:
    try:
        ps = PlatformSettings.get_settings()
        if ps.jwt_secret:
            return ps.jwt_secret
    except Exception:
        pass
    return current_app.config.get("SECRET_KEY", "lxx-fallback-secret")


def hash_password(raw: str) -> str:
    return generate_password_hash(raw, method="pbkdf2:sha256", salt_length=16)


def verify_password(hashed: Optional[str], raw: str) -> bool:
    if not hashed or not raw:
        return False
    return check_password_hash(hashed, raw)


def create_session_token(subject_id: str, role: str) -> str:
    now = datetime.now(timezone.utc)
    exp = (
        now + timedelta(hours=ADMIN_SESSION_HOURS)
        if role == "admin"
        else now + timedelta(days=TEACHER_SESSION_DAYS)
    )
    payload = {
        "sub": subject_id,
        "typ": role,
        "iat": int(now.timestamp()),
        "exp": int(exp.timestamp()),
    }
    return jwt.encode(payload, _get_jwt_secret(), algorithm="HS256")


def decode_session_token(token: Optional[str], expected_role: str) -> Optional[str]:
    if not token:
        return None
    try:
        payload = jwt.decode(token, _get_jwt_secret(), algorithms=["HS256"])
        if payload.get("typ") != expected_role:
            return None
        return payload.get("sub")
    except jwt.PyJWTError:
        return None


def set_session_cookie(response, token: str, role: str):
    cookie_name = ADMIN_COOKIE_NAME if role == "admin" else TEACHER_COOKIE_NAME
    max_age = ADMIN_SESSION_HOURS * 3600 if role == "admin" else TEACHER_SESSION_DAYS * 86400
    is_secure = request.is_secure or request.headers.get("X-Forwarded-Proto", "").lower() == "https"
    response.set_cookie(
        cookie_name,
        token,
        max_age=max_age,
        httponly=True,
        samesite="Lax",
        secure=is_secure,
        path="/",
    )
    return response


def clear_session_cookie(response, role: str):
    cookie_name = ADMIN_COOKIE_NAME if role == "admin" else TEACHER_COOKIE_NAME
    response.delete_cookie(cookie_name, path="/", samesite="Lax")
    return response


def get_current_teacher() -> Optional[Teacher]:
    if hasattr(g, "_current_teacher_loaded"):
        return g._current_teacher
    token = request.cookies.get(TEACHER_COOKIE_NAME)
    teacher_id = decode_session_token(token, "teacher")
    teacher = db.session.get(Teacher, teacher_id) if teacher_id else None
    g._current_teacher = teacher
    g._current_teacher_loaded = True
    return teacher


def get_current_admin() -> Optional[AdminUser]:
    if hasattr(g, "_current_admin_loaded"):
        return g._current_admin
    token = request.cookies.get(ADMIN_COOKIE_NAME)
    admin_id = decode_session_token(token, "admin")
    admin = db.session.get(AdminUser, admin_id) if admin_id else None
    if admin and not admin.is_active:
        admin = None
    g._current_admin = admin
    g._current_admin_loaded = True
    return admin


def is_auth_enforced() -> bool:
    """Enforce auth in all real deployments; allow opt-in bypass only for legacy pytest suites."""
    if current_app.config.get("ENFORCE_AUTH") is True:
        return True
    if current_app.config.get("TESTING") and current_app.config.get("ENFORCE_AUTH") is not True:
        return False
    return True


def require_admin(fn):
    @wraps(fn)
    def wrapper(*args, **kwargs):
        if is_auth_enforced():
            admin = get_current_admin()
            if not admin:
                return error_response("ADMIN_UNAUTHORIZED", "请先登录管理员账号", 401)
        return fn(*args, **kwargs)

    return wrapper


def require_teacher(fn):
    @wraps(fn)
    def wrapper(*args, **kwargs):
        if is_auth_enforced():
            teacher = get_current_teacher()
            if not teacher:
                return error_response("UNAUTHORIZED", "请先完成教师登录或认证", 401)
            if teacher.status == TEACHER_STATUS_PENDING:
                return error_response("TEACHER_PENDING_APPROVAL", "您的教师认证正在审核中，请稍候", 403)
            if teacher.status == TEACHER_STATUS_REJECTED:
                return error_response(
                    "TEACHER_REJECTED",
                    f"您的认证申请未通过：{teacher.reject_reason or '请修改资料后重新提交'}",
                    403,
                )
            if teacher.status == TEACHER_STATUS_DISABLED:
                return error_response("TEACHER_DISABLED", "您的账号已被停用，请联系平台管理员", 403)
            if teacher.status != TEACHER_STATUS_APPROVED:
                return error_response("TEACHER_FORBIDDEN", "当前账号暂无使用权限", 403)
        return fn(*args, **kwargs)

    return wrapper


def ensure_default_admin_exists() -> Optional[str]:
    """Bootstrap the initial SQL admin user on first run if admin_users is empty.

    Returns the initial password if a new default admin was created, otherwise None.
    """
    if AdminUser.query.count() > 0:
        return None
    username = (os.getenv("ADMIN_USERNAME") or "admin").strip() or "admin"
    env_password = (os.getenv("ADMIN_PASSWORD") or "").strip()
    initial_password = env_password or secrets.token_urlsafe(12)
    admin = AdminUser(
        username=username,
        password_hash=hash_password(initial_password),
        display_name="平台管理员",
        role="super_admin",
        is_active=True,
    )
    db.session.add(admin)
    db.session.commit()
    if not env_password:
        logger.warning(
            "============================================================\n"
            "[初始化管理员账号] 首次启动已自动创建管理员账号（存 SQL）：\n"
            "  登录入口: /admin/login\n"
            "  用户名:   %s\n"
            "  初始密码: %s\n"
            "  提示: 登录后可在管理后台在线修改密码，无需重启服务。\n"
            "============================================================",
            username,
            initial_password,
        )
    else:
        logger.info("Initialized default SQL admin user '%s' from environment.", username)
    return initial_password


def record_admin_audit(
    admin: Optional[AdminUser],
    action: str,
    target_type: Optional[str] = None,
    target_id: Optional[str] = None,
    detail: Optional[dict] = None,
) -> None:
    try:
        log = AdminAuditLog(
            admin_id=admin.id if admin else None,
            admin_username=admin.username if admin else "system",
            action=action,
            target_type=target_type,
            target_id=str(target_id) if target_id is not None else None,
            detail_json=json.dumps(detail or {}, ensure_ascii=False),
            ip_address=request.headers.get("X-Forwarded-For", request.remote_addr or "")[:64],
            created_at=_utcnow_naive(),
        )
        db.session.add(log)
        db.session.commit()
    except Exception as exc:
        logger.warning("Failed to write admin audit log: %s", exc)


def get_teacher_quota_summary(teacher: Teacher) -> dict:
    """Compute teacher's today and total usage vs effective SQL limits."""
    ps = PlatformSettings.get_settings()
    today = _today_str()

    daily_project_limit = (
        teacher.daily_project_limit
        if teacher.daily_project_limit is not None
        else ps.default_daily_project_limit
    )
    daily_image_limit = (
        teacher.daily_image_limit
        if teacher.daily_image_limit is not None
        else ps.default_daily_image_limit
    )
    total_project_limit = ps.default_total_project_limit

    today_projects = (
        db.session.query(func.coalesce(func.sum(TeacherUsageLog.count), 0))
        .filter(
            TeacherUsageLog.teacher_id == teacher.id,
            TeacherUsageLog.action_type == "project_create",
            TeacherUsageLog.usage_date == today,
        )
        .scalar()
        or 0
    )
    today_images = (
        db.session.query(func.coalesce(func.sum(TeacherUsageLog.count), 0))
        .filter(
            TeacherUsageLog.teacher_id == teacher.id,
            TeacherUsageLog.action_type == "image_generate",
            TeacherUsageLog.usage_date == today,
        )
        .scalar()
        or 0
    )
    total_projects = Project.query.filter_by(teacher_id=teacher.id).count()

    return {
        "usage_date": today,
        "today_projects": int(today_projects),
        "daily_project_limit": int(daily_project_limit),
        "today_images": int(today_images),
        "daily_image_limit": int(daily_image_limit),
        "total_projects": int(total_projects),
        "total_project_limit": int(total_project_limit),
    }


def check_and_record_quota(
    action_type: str, count: int = 1, project_id: Optional[str] = None
) -> Tuple[bool, Optional[str]]:
    """Check current teacher's quota and record usage when allowed.

    Admins or non-enforced legacy test contexts bypass quota checks.
    """
    if not is_auth_enforced():
        return True, None
    if get_current_admin() is not None and get_current_teacher() is None:
        return True, None
    teacher = get_current_teacher()
    if not teacher:
        return True, None

    ps = PlatformSettings.get_settings()
    contact = (ps.contact_info or "").strip()
    contact_suffix = f"（{contact}）" if contact else ""

    summary = get_teacher_quota_summary(teacher)
    count = max(1, int(count))

    if action_type == "project_create":
        limit = summary["daily_project_limit"]
        if limit > 0 and summary["today_projects"] + count > limit:
            return (
                False,
                f"您今日制作 PPT 课件已超出每日限额（{limit} 份），如需继续制作或提升额度，请与我们联系{contact_suffix}，或明天再继续使用。",
            )
        total_limit = summary["total_project_limit"]
        if total_limit > 0 and summary["total_projects"] + count > total_limit:
            return (
                False,
                f"您的课件保存数量已达上限（{total_limit} 份），请清理历史课件，或请与我们联系{contact_suffix}提升额度。",
            )
    elif action_type == "image_generate":
        limit = summary["daily_image_limit"]
        if limit > 0 and summary["today_images"] + count > limit:
            return (
                False,
                f"您今日课件版面生成张数已超出每日限额（{limit} 页，今日已用 {summary['today_images']} 页），如需提升额度请与我们联系{contact_suffix}，或明天再继续使用。",
            )

    log = TeacherUsageLog(
        teacher_id=teacher.id,
        action_type=action_type,
        project_id=project_id,
        count=count,
        usage_date=_today_str(),
        created_at=_utcnow_naive(),
    )
    db.session.add(log)
    db.session.commit()
    return True, None


def quota_exceeded_response(message: str, action_type: str = "project_create"):
    """Build a structured HTTP 429 QUOTA_EXCEEDED error response with quota & contact details."""
    ps = PlatformSettings.get_settings()
    teacher = get_current_teacher()
    extra = {
        "action_type": action_type,
        "contact_info": (ps.contact_info or "").strip(),
    }
    if teacher:
        extra["quota"] = get_teacher_quota_summary(teacher)
    return error_response("QUOTA_EXCEEDED", message, 429, extra=extra)

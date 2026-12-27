"""Independent Admin Panel API controller.

Provides SQL-backed hot configuration (brand, auth policy, quotas, Alibaba Cloud SMS,
legal documents), teacher directory/management/authorization approval, invite codes,
admin accounts, and audit logs.
"""
import io
import json
import logging
import secrets
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path

from flask import Blueprint, current_app, make_response, request
from PIL import Image
from sqlalchemy import func, or_

from models import (
    db,
    AdminAuditLog,
    AdminUser,
    InviteCode,
    PlatformSettings,
    Project,
    Teacher,
    TeacherUsageLog,
)
from models.platform_settings import (
    ALLOWED_EXPORT_EXTRACTOR_METHODS,
    ALLOWED_EXPORT_INPAINT_METHODS,
    SMS_PROVIDER_DEFAULTS,
)
from models.teacher import (
    TEACHER_STATUS_APPROVED,
    TEACHER_STATUS_DISABLED,
    TEACHER_STATUS_PENDING,
    TEACHER_STATUS_REJECTED,
    VALID_TEACHER_STATUSES,
)
from services.aliyun_sms_service import send_test_sms
from utils.auth import (
    clear_session_cookie,
    create_session_token,
    get_current_admin,
    get_teacher_quota_summary,
    hash_password,
    record_admin_audit,
    require_admin,
    set_session_cookie,
    verify_password,
)
from utils.response import bad_request, error_response, not_found, success_response

logger = logging.getLogger(__name__)

admin_bp = Blueprint("admin", __name__, url_prefix="/api/admin")

ALLOWED_LOGO_EXTS = {"png", "jpg", "jpeg", "webp", "svg"}


def _utcnow_naive():
    return datetime.now(timezone.utc).replace(tzinfo=None)


def _today_str():
    cst = timezone(timedelta(hours=8))
    return datetime.now(cst).strftime("%Y-%m-%d")


# ---------------------------------------------------------------------------
# Admin Authentication & Account Management
# ---------------------------------------------------------------------------
@admin_bp.route("/auth/login", methods=["POST"])
def admin_login():
    data = request.get_json(silent=True) or {}
    username = (data.get("username") or "").strip()
    password = (data.get("password") or "").strip()
    if not username or not password:
        return bad_request("请输入管理员用户名和密码")

    admin = AdminUser.query.filter_by(username=username).first()
    if not admin or not verify_password(admin.password_hash, password):
        return error_response("INVALID_CREDENTIALS", "用户名或密码错误", 401)
    if not admin.is_active:
        return error_response("ADMIN_DISABLED", "该管理员账号已停用", 403)

    admin.last_login_at = _utcnow_naive()
    db.session.commit()
    record_admin_audit(admin, "admin_login", "admin", admin.id)

    token = create_session_token(admin.id, "admin")
    resp = make_response(success_response({"admin": admin.to_dict()}, "管理员登录成功"))
    return set_session_cookie(resp, token, "admin")


@admin_bp.route("/auth/logout", methods=["POST"])
def admin_logout():
    resp = make_response(success_response(message="已退出管理后台"))
    return clear_session_cookie(resp, "admin")


@admin_bp.route("/auth/me", methods=["GET"])
def admin_me():
    admin = get_current_admin()
    if not admin:
        return error_response("ADMIN_UNAUTHORIZED", "未登录管理后台", 401)
    return success_response({"admin": admin.to_dict()})


@admin_bp.route("/auth/password", methods=["PUT"])
@require_admin
def admin_change_password():
    admin = get_current_admin()
    if not admin:
        return error_response("ADMIN_UNAUTHORIZED", "未登录", 401)
    data = request.get_json(silent=True) or {}
    current_pw = str(data.get("current_password") or "")
    new_pw = str(data.get("new_password") or "").strip()
    if not verify_password(admin.password_hash, current_pw):
        return bad_request("当前密码不正确")
    if len(new_pw) < 6:
        return bad_request("新密码至少需要 6 位字符")
    admin.password_hash = hash_password(new_pw)
    admin.updated_at = _utcnow_naive()
    db.session.commit()
    record_admin_audit(admin, "admin_change_password", "admin", admin.id)
    return success_response(message="管理员密码已更新（SQL 即时生效）")


@admin_bp.route("/admins", methods=["GET"])
@require_admin
def list_admins():
    admins = AdminUser.query.order_by(AdminUser.created_at.asc()).all()
    return success_response({"admins": [a.to_dict() for a in admins]})


@admin_bp.route("/admins", methods=["POST"])
@require_admin
def create_admin():
    operator = get_current_admin()
    if operator and operator.role != "super_admin":
        return error_response("FORBIDDEN", "仅超级管理员可创建管理员账号", 403)
    data = request.get_json(silent=True) or {}
    username = (data.get("username") or "").strip()
    password = (data.get("password") or "").strip()
    display_name = (data.get("display_name") or username).strip()[:64]
    role = (data.get("role") or "operator").strip()
    if role not in ("super_admin", "operator"):
        role = "operator"
    if len(username) < 3 or len(username) > 64:
        return bad_request("用户名需为 3-64 个字符")
    if len(password) < 6:
        return bad_request("密码至少 6 位")
    if AdminUser.query.filter_by(username=username).first():
        return error_response("CONFLICT", "该用户名已存在", 409)

    new_admin = AdminUser(
        username=username,
        password_hash=hash_password(password),
        display_name=display_name,
        role=role,
        is_active=True,
    )
    db.session.add(new_admin)
    db.session.commit()
    record_admin_audit(operator, "create_admin", "admin", new_admin.id, {"username": username, "role": role})
    return success_response({"admin": new_admin.to_dict()}, "管理员已创建", 201)


@admin_bp.route("/admins/<admin_id>", methods=["PUT"])
@require_admin
def update_admin(admin_id):
    operator = get_current_admin()
    if operator and operator.role != "super_admin":
        return error_response("FORBIDDEN", "仅超级管理员可修改管理员账号", 403)
    target = db.session.get(AdminUser, admin_id)
    if not target:
        return not_found("AdminUser")
    data = request.get_json(silent=True) or {}
    if "is_active" in data:
        if operator and target.id == operator.id and not data["is_active"]:
            return bad_request("不能停用当前登录的管理员账号")
        target.is_active = bool(data["is_active"])
    if "display_name" in data and str(data["display_name"]).strip():
        target.display_name = str(data["display_name"]).strip()[:64]
    if "password" in data and str(data["password"]).strip():
        pw = str(data["password"]).strip()
        if len(pw) < 6:
            return bad_request("密码至少 6 位")
        target.password_hash = hash_password(pw)
    target.updated_at = _utcnow_naive()
    db.session.commit()
    record_admin_audit(operator, "update_admin", "admin", target.id, {"is_active": target.is_active})
    return success_response({"admin": target.to_dict()}, "管理员信息已更新")


# ---------------------------------------------------------------------------
# Dashboard Overview
# ---------------------------------------------------------------------------
@admin_bp.route("/dashboard", methods=["GET"])
@require_admin
def admin_dashboard():
    today = _today_str()
    status_rows = (
        db.session.query(Teacher.status, func.count(Teacher.id))
        .group_by(Teacher.status)
        .all()
    )
    status_counts = {s: c for s, c in status_rows}
    total_teachers = sum(status_counts.values())
    total_projects = Project.query.count()

    today_projects = (
        db.session.query(func.coalesce(func.sum(TeacherUsageLog.count), 0))
        .filter(TeacherUsageLog.action_type == "project_create", TeacherUsageLog.usage_date == today)
        .scalar()
        or 0
    )
    today_images = (
        db.session.query(func.coalesce(func.sum(TeacherUsageLog.count), 0))
        .filter(TeacherUsageLog.action_type == "image_generate", TeacherUsageLog.usage_date == today)
        .scalar()
        or 0
    )

    # Last 7 days activity
    cst = timezone(timedelta(hours=8))
    now_cst = datetime.now(cst)
    days = [(now_cst - timedelta(days=i)).strftime("%Y-%m-%d") for i in range(6, -1, -1)]
    usage_rows = (
        db.session.query(
            TeacherUsageLog.usage_date,
            TeacherUsageLog.action_type,
            func.coalesce(func.sum(TeacherUsageLog.count), 0),
        )
        .filter(TeacherUsageLog.usage_date.in_(days))
        .group_by(TeacherUsageLog.usage_date, TeacherUsageLog.action_type)
        .all()
    )
    trend_map = {d: {"date": d, "projects": 0, "images": 0} for d in days}
    for d, act, cnt in usage_rows:
        if d in trend_map:
            if act == "project_create":
                trend_map[d]["projects"] = int(cnt)
            elif act == "image_generate":
                trend_map[d]["images"] = int(cnt)

    ps = PlatformSettings.get_settings()
    return success_response(
        {
            "teachers": {
                "total": total_teachers,
                "approved": status_counts.get(TEACHER_STATUS_APPROVED, 0),
                "pending": status_counts.get(TEACHER_STATUS_PENDING, 0),
                "rejected": status_counts.get(TEACHER_STATUS_REJECTED, 0),
                "disabled": status_counts.get(TEACHER_STATUS_DISABLED, 0),
            },
            "projects": {
                "total": total_projects,
                "today_created": int(today_projects),
                "today_images": int(today_images),
            },
            "trend_7d": [trend_map[d] for d in days],
            "policy": {
                "sms_enabled": bool(ps.sms_enabled),
                "teacher_auto_approve": bool(ps.teacher_auto_approve),
                "require_invite_code": bool(ps.require_invite_code),
                "allow_registration": bool(ps.allow_registration),
            },
        }
    )


# ---------------------------------------------------------------------------
# Teacher Management: View / Edit / Authorize / Batch Authorize / Reset Password
# ---------------------------------------------------------------------------
@admin_bp.route("/teachers", methods=["GET"])
@require_admin
def list_teachers():
    status_filter = (request.args.get("status") or "all").strip().lower()
    keyword = (request.args.get("q") or "").strip()
    page = max(1, request.args.get("page", 1, type=int))
    page_size = min(100, max(1, request.args.get("page_size", 20, type=int)))

    query = Teacher.query
    if status_filter in VALID_TEACHER_STATUSES:
        query = query.filter(Teacher.status == status_filter)
    if keyword:
        like = f"%{keyword}%"
        query = query.filter(
            or_(
                Teacher.name.ilike(like),
                Teacher.phone.ilike(like),
                Teacher.school.ilike(like),
                Teacher.subject.ilike(like),
            )
        )

    total = query.count()
    items = (
        query.order_by(Teacher.created_at.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
        .all()
    )

    teacher_ids = [t.id for t in items]
    today = _today_str()
    project_counts = {}
    today_project_map = {}
    today_image_map = {}

    if teacher_ids:
        for tid, cnt in (
            db.session.query(Project.teacher_id, func.count(Project.id))
            .filter(Project.teacher_id.in_(teacher_ids))
            .group_by(Project.teacher_id)
            .all()
        ):
            project_counts[tid] = int(cnt)

        for tid, act, cnt in (
            db.session.query(
                TeacherUsageLog.teacher_id,
                TeacherUsageLog.action_type,
                func.coalesce(func.sum(TeacherUsageLog.count), 0),
            )
            .filter(
                TeacherUsageLog.teacher_id.in_(teacher_ids),
                TeacherUsageLog.usage_date == today,
            )
            .group_by(TeacherUsageLog.teacher_id, TeacherUsageLog.action_type)
            .all()
        ):
            if act == "project_create":
                today_project_map[tid] = int(cnt)
            elif act == "image_generate":
                today_image_map[tid] = int(cnt)

    ps = PlatformSettings.get_settings()
    teachers_out = []
    for t in items:
        d = t.to_dict(include_admin_fields=True)
        d["project_count"] = project_counts.get(t.id, 0)
        d["today_projects"] = today_project_map.get(t.id, 0)
        d["today_images"] = today_image_map.get(t.id, 0)
        d["effective_daily_project_limit"] = (
            t.daily_project_limit
            if t.daily_project_limit is not None
            else ps.default_daily_project_limit
        )
        d["effective_daily_image_limit"] = (
            t.daily_image_limit
            if t.daily_image_limit is not None
            else ps.default_daily_image_limit
        )
        teachers_out.append(d)

    return success_response(
        {
            "teachers": teachers_out,
            "total": total,
            "page": page,
            "page_size": page_size,
        }
    )


@admin_bp.route("/teachers/<teacher_id>", methods=["GET"])
@require_admin
def get_teacher_detail(teacher_id):
    teacher = db.session.get(Teacher, teacher_id)
    if not teacher:
        return not_found("Teacher")

    projects = (
        Project.query.filter_by(teacher_id=teacher.id)
        .order_by(Project.updated_at.desc())
        .limit(30)
        .all()
    )
    data = teacher.to_dict(include_admin_fields=True)
    data["quota"] = get_teacher_quota_summary(teacher)
    data["recent_projects"] = [
        {
            "project_id": p.id,
            "title": p.project_title or (p.idea_prompt or "")[:40] or "未命名课件",
            "creation_type": p.creation_type,
            "status": p.status,
            "page_count": len(p.pages),
            "created_at": p.created_at.isoformat() + "Z" if p.created_at else None,
            "updated_at": p.updated_at.isoformat() + "Z" if p.updated_at else None,
        }
        for p in projects
    ]
    return success_response(data)


@admin_bp.route("/teachers/<teacher_id>", methods=["PUT"])
@require_admin
def update_teacher_by_admin(teacher_id):
    admin = get_current_admin()
    teacher = db.session.get(Teacher, teacher_id)
    if not teacher:
        return not_found("Teacher")

    data = request.get_json(silent=True) or {}
    changes = {}
    for field in ("name", "school", "stage", "subject", "admin_note"):
        if field in data:
            val = (data.get(field) or "").strip()
            if field in ("name", "school") and not val:
                return bad_request(f"{field} 不能为空")
            setattr(teacher, field, val or None if field not in ("name", "school") else val)
            changes[field] = val

    for quota_field in ("daily_project_limit", "daily_image_limit"):
        if quota_field in data:
            raw_val = data[quota_field]
            if raw_val is None or raw_val == "":
                setattr(teacher, quota_field, None)
                changes[quota_field] = None
            else:
                try:
                    num = int(raw_val)
                    if num < 0:
                        return bad_request("限额不能小于 0（0 表示不限制）")
                    setattr(teacher, quota_field, num)
                    changes[quota_field] = num
                except (ValueError, TypeError):
                    return bad_request("限额必须为整数")

    teacher.updated_at = _utcnow_naive()
    db.session.commit()
    record_admin_audit(admin, "update_teacher", "teacher", teacher.id, changes)
    return success_response(teacher.to_dict(include_admin_fields=True), "教师资料与额度已更新")


@admin_bp.route("/teachers/<teacher_id>/authorize", methods=["POST"])
@require_admin
def authorize_teacher(teacher_id):
    """Approve, reject, disable, or re-enable a teacher (takes effect immediately via SQL)."""
    admin = get_current_admin()
    teacher = db.session.get(Teacher, teacher_id)
    if not teacher:
        return not_found("Teacher")

    data = request.get_json(silent=True) or {}
    action = (data.get("action") or "").strip().lower()
    reason = (data.get("reason") or "").strip()[:255]
    now = _utcnow_naive()

    if action in ("approve", "enable"):
        teacher.status = TEACHER_STATUS_APPROVED
        teacher.reject_reason = None
        teacher.authorized_by = admin.username if admin else "admin"
        teacher.authorized_at = now
        msg = "已授权通过该教师"
    elif action == "reject":
        teacher.status = TEACHER_STATUS_REJECTED
        teacher.reject_reason = reason or "认证资料未通过审核，请核对后重新提交"
        teacher.authorized_by = admin.username if admin else "admin"
        teacher.authorized_at = now
        msg = "已驳回该教师认证申请"
    elif action == "disable":
        teacher.status = TEACHER_STATUS_DISABLED
        if reason:
            teacher.admin_note = reason
        msg = "已撤销授权并停用该账号"
    elif action == "pending":
        teacher.status = TEACHER_STATUS_PENDING
        msg = "已重置为待审核状态"
    else:
        return bad_request("不支持的操作类型，请使用 approve / reject / disable / enable / pending")

    teacher.updated_at = now
    db.session.commit()
    record_admin_audit(
        admin,
        f"teacher_{action}",
        "teacher",
        teacher.id,
        {"phone": teacher.phone, "name": teacher.name, "reason": reason, "new_status": teacher.status},
    )
    return success_response(teacher.to_dict(include_admin_fields=True), msg)


@admin_bp.route("/teachers/batch-authorize", methods=["POST"])
@require_admin
def batch_authorize_teachers():
    admin = get_current_admin()
    data = request.get_json(silent=True) or {}
    ids = data.get("teacher_ids") or []
    action = (data.get("action") or "").strip().lower()
    reason = (data.get("reason") or "").strip()[:255]

    if not isinstance(ids, list) or not ids:
        return bad_request("请选择至少一位教师")
    if action not in ("approve", "reject", "disable", "enable"):
        return bad_request("批量操作仅支持 approve / reject / disable / enable")

    teachers = Teacher.query.filter(Teacher.id.in_(ids)).all()
    now = _utcnow_naive()
    for t in teachers:
        if action in ("approve", "enable"):
            t.status = TEACHER_STATUS_APPROVED
            t.reject_reason = None
            t.authorized_by = admin.username if admin else "admin"
            t.authorized_at = now
        elif action == "reject":
            t.status = TEACHER_STATUS_REJECTED
            t.reject_reason = reason or "未通过审核"
            t.authorized_by = admin.username if admin else "admin"
            t.authorized_at = now
        elif action == "disable":
            t.status = TEACHER_STATUS_DISABLED
        t.updated_at = now

    db.session.commit()
    record_admin_audit(
        admin,
        f"batch_teacher_{action}",
        "teacher",
        ",".join(str(x) for x in ids[:10]),
        {"count": len(teachers), "reason": reason},
    )
    return success_response({"updated": len(teachers)}, f"已批量处理 {len(teachers)} 位教师")


@admin_bp.route("/teachers/<teacher_id>/reset-password", methods=["POST"])
@require_admin
def reset_teacher_password(teacher_id):
    admin = get_current_admin()
    teacher = db.session.get(Teacher, teacher_id)
    if not teacher:
        return not_found("Teacher")
    data = request.get_json(silent=True) or {}
    new_pw = (data.get("new_password") or "").strip()
    if len(new_pw) < 6:
        return bad_request("重置密码至少需要 6 位字符")
    teacher.password_hash = hash_password(new_pw)
    teacher.updated_at = _utcnow_naive()
    db.session.commit()
    record_admin_audit(admin, "reset_teacher_password", "teacher", teacher.id, {"phone": teacher.phone})
    return success_response(message="已重置该教师密码")


# ---------------------------------------------------------------------------
# Platform Settings & Alibaba Cloud SMS (SQL hot-reloaded)
# ---------------------------------------------------------------------------
@admin_bp.route("/platform-settings", methods=["GET"])
@require_admin
def get_platform_settings():
    ps = PlatformSettings.get_settings()
    return success_response(ps.to_admin_dict())


@admin_bp.route("/platform-settings", methods=["PUT"])
@require_admin
def update_platform_settings():
    admin = get_current_admin()
    data = request.get_json(silent=True) or {}
    ps = PlatformSettings.get_settings()

    str_fields = [
        "brand_name",
        "brand_subtitle",
        "brand_tagline",
        "footer_copyright",
        "icp_number",
        "contact_info",
        "qiniu_endpoint",
        "qiniu_upload_url",
        "qiniu_public_domain",
        "qiniu_access_key",
        "qiniu_bucket",
        "qiniu_prefix",
        "sms_access_key_id",
        "sms_sign_name",
        "sms_template_code",
        "sms_template_param",
        "sms_endpoint",
        "sms_region_id",
        "sms_scheme_name",
        "sms_country_code",
        "sms_out_id",
        "sms_up_extend_code",
        "terms_version",
    ]
    updated_keys = []
    for f in str_fields:
        if f in data:
            val = str(data[f] or "").strip()
            if f == "qiniu_prefix":
                val = val.strip("/")
                ps.qiniu_prefix = val
            elif f in ("brand_name", "brand_subtitle", "brand_tagline", "footer_copyright", "terms_version"):
                if val:
                    setattr(ps, f, val)
            elif f in ("qiniu_endpoint", "qiniu_public_domain", "qiniu_bucket"):
                if val:
                    setattr(ps, f, val.rstrip("/"))
            else:
                setattr(ps, f, val or None)
            updated_keys.append(f)

    if data.get("clear_qiniu_secret"):
        ps.qiniu_secret_key = None
        updated_keys.append("qiniu_secret_key_cleared")
    elif "qiniu_secret_key" in data and str(data["qiniu_secret_key"] or "").strip():
        ps.qiniu_secret_key = str(data["qiniu_secret_key"]).strip()
        updated_keys.append("qiniu_secret_key")

    if "storage_provider" in data:
        sp = str(data["storage_provider"] or "").strip().lower()
        if sp not in ("qiniu", "local"):
            return bad_request("storage_provider 必须为 qiniu 或 local")
        ps.storage_provider = sp
        updated_keys.append("storage_provider")

    if "qiniu_bucket_access" in data:
        ba = str(data["qiniu_bucket_access"] or "").strip().lower()
        if ba not in ("public", "private"):
            return bad_request("qiniu_bucket_access 必须为 public 或 private")
        ps.qiniu_bucket_access = ba
        updated_keys.append("qiniu_bucket_access")

    # Secret field: only overwrite if non-empty, or explicitly cleared via clear_sms_secret
    if data.get("clear_sms_secret"):
        ps.sms_access_key_secret = None
        updated_keys.append("sms_access_key_secret_cleared")
    elif "sms_access_key_secret" in data and str(data["sms_access_key_secret"] or "").strip():
        ps.sms_access_key_secret = str(data["sms_access_key_secret"]).strip()
        updated_keys.append("sms_access_key_secret")

    if "sms_provider" in data:
        prov = str(data["sms_provider"] or "").strip()
        if prov not in SMS_PROVIDER_DEFAULTS:
            return bad_request("sms_provider 必须为 aliyun_dysmsapi 或 aliyun_dypnsapi")
        ps.sms_provider = prov
        updated_keys.append("sms_provider")

    if "auth_mode" in data:
        mode = str(data["auth_mode"] or "").strip()
        if mode not in ("password_only", "sms_only", "sms_or_password"):
            return bad_request("auth_mode 必须为 password_only / sms_only / sms_or_password")
        ps.auth_mode = mode
        updated_keys.append("auth_mode")

    if "export_extractor_method" in data:
        method = str(data["export_extractor_method"] or "").strip()
        if method not in ALLOWED_EXPORT_EXTRACTOR_METHODS:
            return bad_request("export_extractor_method 必须为 hybrid 或 mineru")
        ps.export_extractor_method = method
        updated_keys.append("export_extractor_method")

    if "export_inpaint_method" in data:
        method = str(data["export_inpaint_method"] or "").strip()
        if method not in ALLOWED_EXPORT_INPAINT_METHODS:
            return bad_request("export_inpaint_method 必须为 hybrid / generative / baidu")
        ps.export_inpaint_method = method
        updated_keys.append("export_inpaint_method")

    if "sms_extra_params_json" in data:
        raw_extra = str(data["sms_extra_params_json"] or "").strip()
        if raw_extra:
            try:
                parsed = json.loads(raw_extra)
                if not isinstance(parsed, dict):
                    return bad_request("额外扩展参数必须为 JSON 对象，如 {\"ExtendKey\":\"Value\"}")
                ps.sms_extra_params_json = json.dumps(parsed, ensure_ascii=False)
            except json.JSONDecodeError as exc:
                return bad_request(f"额外扩展参数 JSON 格式错误：{exc}")
        else:
            ps.sms_extra_params_json = None
        updated_keys.append("sms_extra_params_json")

    for bf in (
        "allow_registration",
        "teacher_auto_approve",
        "require_invite_code",
        "sms_enabled",
        "qiniu_use_https",
        "enable_icon_subject_extraction",
        "export_allow_partial",
    ):
        if bf in data:
            setattr(ps, bf, bool(data[bf]))
            updated_keys.append(bf)

    int_specs = [
        ("default_daily_project_limit", 0, 10000),
        ("default_daily_image_limit", 0, 50000),
        ("default_total_project_limit", 0, 100000),
        ("file_retention_days", 1, 365),
        ("sms_code_ttl_seconds", 60, 1800),
        ("sms_cooldown_seconds", 15, 600),
        ("sms_daily_limit_per_phone", 1, 200),
    ]
    for key, lo, hi in int_specs:
        if key in data:
            try:
                v = int(data[key])
            except (ValueError, TypeError):
                return bad_request(f"{key} 必须为整数")
            if v < lo or v > hi:
                return bad_request(f"{key} 范围需在 {lo} 到 {hi} 之间")
            setattr(ps, key, v)
            updated_keys.append(key)

    for text_f in ("terms_content", "privacy_content"):
        if text_f in data and str(data[text_f] or "").strip():
            setattr(ps, text_f, str(data[text_f]))
            updated_keys.append(text_f)

    if data.get("clear_brand_logo"):
        ps.brand_logo_url = None
        updated_keys.append("brand_logo_url")

    ps.updated_at = _utcnow_naive()
    db.session.commit()
    record_admin_audit(admin, "update_platform_settings", "platform_settings", "1", {"fields": updated_keys})
    return success_response(ps.to_admin_dict(), "平台配置已保存到 SQL 并实时生效")


@admin_bp.route("/platform-settings/logo", methods=["POST"])
@require_admin
def upload_brand_logo():
    from services.storage_service import get_storage_service, to_qiniu_ref

    admin = get_current_admin()
    storage = get_storage_service()
    json_data = request.get_json(silent=True) or {}

    if json_data.get("storage_key"):
        try:
            key = storage.validate_key_prefix(json_data["storage_key"], "brand")
        except ValueError as exc:
            return bad_request(str(exc))
        ps = PlatformSettings.get_settings()
        ps.brand_logo_url = to_qiniu_ref(key)
        ps.updated_at = _utcnow_naive()
        db.session.commit()
        resolved = storage.resolve_url(ps.brand_logo_url)
        record_admin_audit(admin, "upload_brand_logo", "platform_settings", "1", {"logo": ps.brand_logo_url})
        return success_response({"brand_logo_url": resolved}, "品牌 Logo 已更新")

    if "logo" not in request.files:
        return bad_request("请选择要上传的 Logo 文件")
    f = request.files["logo"]
    ext = (f.filename or "").rsplit(".", 1)[-1].lower() if "." in (f.filename or "") else ""
    if ext not in ALLOWED_LOGO_EXTS:
        return bad_request("仅支持 PNG、JPG、WEBP、SVG 格式")

    raw = f.read(5 * 1024 * 1024 + 1)
    if len(raw) > 5 * 1024 * 1024:
        return bad_request("Logo 文件不能超过 5MB")

    if ext == "svg":
        out_name = f"logo-{uuid.uuid4().hex[:10]}.svg"
        out_bytes = raw
        mime = "image/svg+xml"
    else:
        try:
            img = Image.open(io.BytesIO(raw)).convert("RGBA")
            img.thumbnail((256, 256), Image.Resampling.LANCZOS)
        except Exception:
            return bad_request("无法解析图片文件")
        out_name = f"logo-{uuid.uuid4().hex[:10]}.png"
        buf = io.BytesIO()
        img.save(buf, format="PNG")
        out_bytes = buf.getvalue()
        mime = "image/png"

    ps = PlatformSettings.get_settings()
    if storage.is_qiniu_enabled:
        key = storage.build_key("brand", out_name)
        ref = storage.upload_bytes(key, out_bytes, filename=out_name, content_type=mime, delete_after_days=0)
        ps.brand_logo_url = ref
        resolved = storage.resolve_url(ref)
    else:
        brand_dir = Path(current_app.config["UPLOAD_FOLDER"]) / "brand"
        brand_dir.mkdir(parents=True, exist_ok=True)
        (brand_dir / out_name).write_bytes(out_bytes)
        ps.brand_logo_url = f"/files/brand/{out_name}"
        resolved = ps.brand_logo_url

    ps.updated_at = _utcnow_naive()
    db.session.commit()
    record_admin_audit(admin, "upload_brand_logo", "platform_settings", "1", {"logo": ps.brand_logo_url})
    return success_response({"brand_logo_url": resolved}, "品牌 Logo 已更新")


@admin_bp.route("/storage/test", methods=["POST"])
@require_admin
def admin_test_storage():
    """Test Qiniu Cloud connectivity (upload probe -> CDN read -> auto delete)."""
    from services.storage_service import (
        StorageConfig,
        StorageService,
        _clean_prefix,
        _normalize_domain,
        get_storage_config,
        infer_qiniu_upload_url,
    )

    admin = get_current_admin()
    data = request.get_json(silent=True) or {}
    override = data.get("config") if isinstance(data.get("config"), dict) else {}
    base = get_storage_config()

    endpoint = str(override.get("qiniu_endpoint") or base.endpoint).strip()
    use_https = base.use_https if "qiniu_use_https" not in override else bool(override.get("qiniu_use_https"))
    cfg = StorageConfig(
        provider="qiniu",
        endpoint=endpoint,
        upload_url=infer_qiniu_upload_url(endpoint, override.get("qiniu_upload_url") or base.upload_url),
        public_domain=_normalize_domain(override.get("qiniu_public_domain") or base.public_domain, use_https),
        use_https=use_https,
        access_key=str(override.get("qiniu_access_key") or base.access_key).strip(),
        secret_key=str(override.get("qiniu_secret_key") or base.secret_key).strip(),
        bucket=str(override.get("qiniu_bucket") or base.bucket).strip(),
        prefix=_clean_prefix(
            override["qiniu_prefix"] if "qiniu_prefix" in override else base.prefix
        ),
        bucket_access=str(override.get("qiniu_bucket_access") or base.bucket_access).strip().lower(),
        retention_days=int(override.get("file_retention_days") or base.retention_days or 14),
    )

    result = StorageService(cfg).test_connection()
    record_admin_audit(
        admin,
        "test_storage",
        "storage",
        cfg.bucket,
        {"ok": result.get("ok"), "prefix": cfg.prefix, "domain": cfg.public_domain},
    )
    if result.get("ok"):
        return success_response(result, result.get("message", "七牛云连通性测试通过"))
    return error_response("STORAGE_TEST_FAILED", result.get("message", "七牛云连通性测试失败"), 400, extra={"diagnostic": result})


@admin_bp.route("/storage/cleanup", methods=["POST"])
@require_admin
def admin_trigger_retention_cleanup():
    """Manually run one 14-day retention cleanup sweep."""
    from services.retention_cleanup_service import cleanup_expired_resources

    admin = get_current_admin()
    stats = cleanup_expired_resources(current_app._get_current_object(), force=True)
    record_admin_audit(admin, "retention_cleanup", "storage", "expired", stats)
    return success_response(stats, "过期文件与项目清扫完成")


@admin_bp.route("/sms/test", methods=["POST"])
@require_admin
def admin_test_sms():
    admin = get_current_admin()
    data = request.get_json(silent=True) or {}
    phone = data.get("phone", "")
    override = data.get("config") if isinstance(data.get("config"), dict) else None
    try:
        result = send_test_sms(phone=phone, override=override)
        record_admin_audit(
            admin,
            "test_sms",
            "sms",
            phone[-4:] if len(str(phone)) >= 4 else phone,
            {"ok": result["ok"], "code": result["code"], "request_id": result["request_id"]},
        )
        if result["ok"]:
            return success_response(result, f"测试短信发送成功（验证码 {result['test_code']}）")
        return error_response(
            "SMS_TEST_FAILED",
            f"阿里云返回失败（{result['code'] or result['http_status']}）：{result['message']}",
            400,
            extra={"diagnostic": result},
        )
    except ValueError as exc:
        return bad_request(str(exc))
    except RuntimeError as exc:
        return error_response("SMS_NETWORK_ERROR", str(exc), 502)


# ---------------------------------------------------------------------------
# Invite Codes & Audit Logs
# ---------------------------------------------------------------------------
@admin_bp.route("/invite-codes", methods=["GET"])
@require_admin
def list_invite_codes():
    codes = InviteCode.query.order_by(InviteCode.created_at.desc()).all()
    return success_response({"invite_codes": [c.to_dict() for c in codes]})


@admin_bp.route("/invite-codes", methods=["POST"])
@require_admin
def create_invite_code():
    admin = get_current_admin()
    data = request.get_json(silent=True) or {}
    raw_code = (data.get("code") or "").strip().upper()
    if not raw_code:
        raw_code = f"EDU-{secrets.token_hex(3).upper()}"
    if len(raw_code) < 3 or len(raw_code) > 32:
        return bad_request("邀请码长度需在 3-32 个字符之间")
    if InviteCode.query.filter_by(code=raw_code).first():
        return error_response("CONFLICT", "该邀请码已存在", 409)

    expires_at = None
    if data.get("expires_at"):
        try:
            expires_at = datetime.fromisoformat(str(data["expires_at"]).replace("Z", "")).replace(tzinfo=None)
        except ValueError:
            return bad_request("过期时间格式不正确")

    inv = InviteCode(
        code=raw_code,
        label=(data.get("label") or "").strip()[:128],
        school_hint=(data.get("school_hint") or "").strip()[:128] or None,
        max_uses=max(0, int(data.get("max_uses") or 0)),
        auto_approve=bool(data.get("auto_approve", True)),
        expires_at=expires_at,
        is_active=True,
        created_by=admin.username if admin else "admin",
    )
    db.session.add(inv)
    db.session.commit()
    record_admin_audit(admin, "create_invite_code", "invite_code", inv.id, {"code": inv.code})
    return success_response({"invite_code": inv.to_dict()}, "邀请码已创建", 201)


@admin_bp.route("/invite-codes/<invite_id>", methods=["PUT"])
@require_admin
def update_invite_code(invite_id):
    admin = get_current_admin()
    inv = db.session.get(InviteCode, invite_id)
    if not inv:
        return not_found("InviteCode")
    data = request.get_json(silent=True) or {}
    if "is_active" in data:
        inv.is_active = bool(data["is_active"])
    if "auto_approve" in data:
        inv.auto_approve = bool(data["auto_approve"])
    if "label" in data:
        inv.label = (data.get("label") or "").strip()[:128]
    if "max_uses" in data:
        inv.max_uses = max(0, int(data["max_uses"] or 0))
    db.session.commit()
    record_admin_audit(admin, "update_invite_code", "invite_code", inv.id, {"is_active": inv.is_active})
    return success_response({"invite_code": inv.to_dict()}, "邀请码已更新")


@admin_bp.route("/invite-codes/<invite_id>", methods=["DELETE"])
@require_admin
def delete_invite_code(invite_id):
    admin = get_current_admin()
    inv = db.session.get(InviteCode, invite_id)
    if not inv:
        return not_found("InviteCode")
    code = inv.code
    db.session.delete(inv)
    db.session.commit()
    record_admin_audit(admin, "delete_invite_code", "invite_code", invite_id, {"code": code})
    return success_response(message="邀请码已删除")


@admin_bp.route("/audit-logs", methods=["GET"])
@require_admin
def list_audit_logs():
    page = max(1, request.args.get("page", 1, type=int))
    page_size = min(100, max(1, request.args.get("page_size", 30, type=int)))
    query = AdminAuditLog.query.order_by(AdminAuditLog.created_at.desc())
    total = query.count()
    logs = query.offset((page - 1) * page_size).limit(page_size).all()
    return success_response(
        {
            "logs": [l.to_dict() for l in logs],
            "total": total,
            "page": page,
            "page_size": page_size,
        }
    )

"""Direct browser-to-Qiniu upload presign controller.

Clients request a short-lived, single-key Qiniu UploadToken via JSON metadata,
upload the binary file straight to Qiniu's edge upload node (zero server bandwidth
or disk usage), and then register the resulting ``storage_key`` with the business
endpoint.
"""
import logging
import secrets
from flask import Blueprint, current_app, request

from config import Config
from models import Project, db
from models.teacher import (
    TEACHER_STATUS_APPROVED,
    TEACHER_STATUS_DISABLED,
    TEACHER_STATUS_PENDING,
    TEACHER_STATUS_REJECTED,
)
from services.storage_service import get_storage_service
from utils.auth import get_current_admin, get_current_teacher, is_auth_enforced
from utils.response import bad_request, error_response, not_found, success_response

logger = logging.getLogger(__name__)

storage_bp = Blueprint("storage", __name__, url_prefix="/api/storage")

IMAGE_EXTS = {"png", "jpg", "jpeg", "gif", "webp"}
LOGO_EXTS = {"png", "jpg", "jpeg", "webp", "svg"}
RENOVATION_EXTS = {"pdf", "pptx", "ppt"}
PDF_EXTS = {"pdf"}

# purpose -> (allowed_exts_or_None_for_ref_exts, max_bytes, permanent_no_ttl)
PURPOSE_RULES = {
    "reference_file": (None, 200 * 1024 * 1024, False),
    "renovation_source": (RENOVATION_EXTS, 200 * 1024 * 1024, False),
    "project_template": (IMAGE_EXTS, 20 * 1024 * 1024, False),
    "user_template": (IMAGE_EXTS, 20 * 1024 * 1024, False),
    "template_asset": (IMAGE_EXTS, 20 * 1024 * 1024, False),
    "template_pdf": (PDF_EXTS, 200 * 1024 * 1024, False),
    "material": (IMAGE_EXTS, 20 * 1024 * 1024, False),
    "edit_context": (IMAGE_EXTS, 20 * 1024 * 1024, False),
    "avatar": (IMAGE_EXTS, 5 * 1024 * 1024, True),
    "brand_logo": (LOGO_EXTS, 5 * 1024 * 1024, True),
}

PROJECT_REQUIRED_PURPOSES = {
    "project_template",
    "template_asset",
    "template_pdf",
    "edit_context",
}


def _check_teacher_or_admin_access(purpose: str):
    """Enforce role rules per upload purpose."""
    if not is_auth_enforced():
        return None
    if purpose == "avatar":
        # Registration onboarding page uploads avatar before teacher session exists
        return None
    if purpose == "brand_logo":
        if not get_current_admin():
            return error_response("ADMIN_UNAUTHORIZED", "请先登录平台管理后台", 401)
        return None

    admin = get_current_admin()
    teacher = get_current_teacher()
    if not teacher and admin:
        return None
    if not teacher:
        return error_response("UNAUTHORIZED", "请先完成教师登录或认证", 401)
    if teacher.status == TEACHER_STATUS_PENDING:
        return error_response("TEACHER_PENDING_APPROVAL", "您的教师认证正在审核中，请稍候", 403)
    if teacher.status == TEACHER_STATUS_REJECTED:
        return error_response("TEACHER_REJECTED", "您的认证申请未通过，请修改资料后重新提交", 403)
    if teacher.status == TEACHER_STATUS_DISABLED:
        return error_response("TEACHER_DISABLED", "您的账号已被停用，请联系平台管理员", 403)
    if teacher.status != TEACHER_STATUS_APPROVED:
        return error_response("TEACHER_FORBIDDEN", "当前账号暂无上传权限", 403)
    return None


@storage_bp.route("/presign-upload", methods=["POST"])
def presign_upload():
    """Issue a direct Qiniu upload ticket (or ``direct_upload: false`` when local storage is active)."""
    data = request.get_json(silent=True) or {}
    purpose = str(data.get("purpose") or "").strip().lower()
    if purpose not in PURPOSE_RULES:
        return bad_request(f"Unsupported upload purpose: {purpose}")

    auth_err = _check_teacher_or_admin_access(purpose)
    if auth_err is not None:
        return auth_err

    storage = get_storage_service()
    if not storage.is_qiniu_enabled:
        return success_response({"direct_upload": False, "provider": "local"})

    filename = str(data.get("filename") or "").strip()
    if not filename:
        return bad_request("filename is required")

    ext = filename.rsplit(".", 1)[-1].lower() if "." in filename else ""
    allowed_exts, max_bytes, is_permanent = PURPOSE_RULES[purpose]
    if allowed_exts is None:
        allowed_exts = set(
            current_app.config.get(
                "ALLOWED_REFERENCE_FILE_EXTENSIONS",
                Config.ALLOWED_REFERENCE_FILE_EXTENSIONS,
            )
        )
    if ext not in allowed_exts:
        return bad_request(f"不支持的文件格式 .{ext or '?'}，允许格式：{', '.join(sorted(allowed_exts))}")

    raw_size = data.get("file_size")
    if raw_size is not None:
        try:
            file_size = int(raw_size)
        except (TypeError, ValueError):
            return bad_request("file_size 必须为整数")
        if file_size <= 0:
            return bad_request("文件不能为空")
        if file_size > max_bytes:
            mb = max_bytes // (1024 * 1024)
            return bad_request(f"文件大小超过限制（最大 {mb}MB）")

    raw_project_id = data.get("project_id")
    project_id = None if raw_project_id in (None, "", "none", "global") else str(raw_project_id).strip()

    if purpose in PROJECT_REQUIRED_PURPOSES and not project_id:
        return bad_request("project_id is required for this upload purpose")

    if project_id:
        project = db.session.get(Project, project_id)
        teacher = get_current_teacher()
        if not project or (teacher and project.teacher_id != teacher.id):
            return not_found("Project")

    safe_name = storage.sanitize_filename(filename, default_ext=ext or "bin")
    rand = secrets.token_hex(8)
    preview_thumbnail = None

    if purpose == "avatar":
        key = storage.build_key("avatars", f"{rand}_{safe_name}")
        preview_thumbnail = {
            "thumbnail_width": 256,
            "thumbnail_height": 256,
            "thumbnail_mode": 1,
            "quality": 88,
            "image_format": "webp",
        }
    elif purpose == "brand_logo":
        key = storage.build_key("brand", f"{rand}_{safe_name}")
    elif purpose == "user_template":
        key = storage.build_key("user-templates", f"{rand}_{safe_name}")
    elif purpose == "reference_file":
        key = (
            storage.build_key("projects", project_id, "reference-files", f"{rand}_{safe_name}")
            if project_id
            else storage.build_key("reference-files", f"{rand}_{safe_name}")
        )
    elif purpose == "renovation_source":
        key = storage.build_key("renovation-sources", f"{rand}_{safe_name}")
    elif purpose == "material":
        key = (
            storage.build_key("projects", project_id, "materials", f"{rand}_{safe_name}")
            if project_id
            else storage.build_key("materials", f"{rand}_{safe_name}")
        )
    elif purpose == "project_template":
        key = storage.build_key("projects", project_id, "template", f"{rand}_{safe_name}")
    elif purpose == "template_asset":
        key = storage.build_key("projects", project_id, "template-assets", f"{rand}_{safe_name}")
    elif purpose == "template_pdf":
        key = storage.build_key("projects", project_id, "template-pdf", f"{rand}_{safe_name}")
    elif purpose == "edit_context":
        key = storage.build_key("projects", project_id, "edit-context", f"{rand}_{safe_name}")
    else:
        return bad_request(f"Unsupported upload purpose: {purpose}")

    delete_after_days = None if is_permanent else storage.retention_days
    ticket = storage.create_direct_upload_ticket(
        key=key,
        filename=filename,
        content_type=data.get("content_type"),
        max_size_bytes=max_bytes,
        delete_after_days=delete_after_days,
        preview_thumbnail=preview_thumbnail,
    )
    return success_response(ticket)

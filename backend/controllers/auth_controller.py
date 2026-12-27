"""Teacher authentication, onboarding, profile, avatar upload, and public bootstrap endpoints."""
import io
import logging
import os
import uuid
from datetime import datetime, timezone
from pathlib import Path

from flask import Blueprint, current_app, make_response, request
from PIL import Image

from config import Config
from models import (
    db,
    InviteCode,
    PlatformSettings,
    Settings,
    Teacher,
)
from models.teacher import (
    PRESET_AVATARS,
    TEACHER_STATUS_APPROVED,
    TEACHER_STATUS_DISABLED,
    TEACHER_STATUS_PENDING,
    TEACHER_STATUS_REJECTED,
)
from services.aliyun_sms_service import (
    is_valid_phone,
    normalize_phone,
    send_verification_code,
    verify_sms_code,
)
from utils.auth import (
    clear_session_cookie,
    create_session_token,
    get_current_teacher,
    get_teacher_quota_summary,
    hash_password,
    require_teacher,
    set_session_cookie,
    verify_password,
)
from utils.response import bad_request, error_response, success_response

logger = logging.getLogger(__name__)

public_bp = Blueprint("public", __name__, url_prefix="/api/public")
auth_bp = Blueprint("auth", __name__, url_prefix="/api/auth")

ALLOWED_AVATAR_EXTS = {"png", "jpg", "jpeg", "webp", "gif"}
MAX_AVATAR_BYTES = 5 * 1024 * 1024  # 5MB
PRESET_AVATAR_IDS = {item["id"] for item in PRESET_AVATARS}


def _utcnow_naive():
    return datetime.now(timezone.utc).replace(tzinfo=None)


def _client_ip() -> str:
    return (request.headers.get("X-Forwarded-For") or request.remote_addr or "").split(",")[0].strip()[:64]


def _validate_invite_code(raw_code: str):
    code = (raw_code or "").strip().upper()
    if not code:
        return None, "请输入邀请码"
    invite = InviteCode.query.filter_by(code=code).first()
    if not invite or not invite.is_active:
        return None, "邀请码无效或已停用"
    if invite.expires_at and invite.expires_at < _utcnow_naive():
        return None, "邀请码已过期"
    if invite.max_uses > 0 and invite.used_count >= invite.max_uses:
        return None, "该邀请码使用次数已满"
    return invite, None


def _is_allowed_avatar_value(avatar: str) -> bool:
    if avatar in PRESET_AVATAR_IDS or avatar.startswith("/files/avatars/"):
        return True
    from services.storage_service import get_storage_service, is_http_url, is_qiniu_ref

    if is_qiniu_ref(avatar):
        try:
            get_storage_service().validate_key_prefix(avatar, "avatars")
            return True
        except ValueError:
            return False
    if is_http_url(avatar):
        domain = get_storage_service().config.public_domain.rstrip("/")
        if domain and avatar.startswith(f"{domain}/"):
            return True
    return False


def _save_avatar_image(file_storage) -> str:
    """Validate, center-crop, resize to 256x256 WebP, and save to Qiniu (permanent) or local."""
    from services.storage_service import get_storage_service

    filename = file_storage.filename or ""
    ext = filename.rsplit(".", 1)[-1].lower() if "." in filename else ""
    if ext not in ALLOWED_AVATAR_EXTS:
        raise ValueError("仅支持 PNG、JPG、WEBP、GIF 格式头像")

    raw_bytes = file_storage.read(MAX_AVATAR_BYTES + 1)
    if len(raw_bytes) > MAX_AVATAR_BYTES:
        raise ValueError("头像文件不能超过 5MB")
    if not raw_bytes:
        raise ValueError("上传的头像文件为空")

    try:
        img = Image.open(io.BytesIO(raw_bytes))
        img = img.convert("RGB")
    except Exception as exc:
        raise ValueError("无法解析图片文件，请更换有效的图片") from exc

    w, h = img.size
    side = min(w, h)
    left = (w - side) // 2
    top = (h - side) // 2
    img = img.crop((left, top, left + side, top + side)).resize((256, 256), Image.Resampling.LANCZOS)

    out_name = f"{uuid.uuid4().hex}.webp"
    storage = get_storage_service()
    if storage.is_qiniu_enabled:
        buf = io.BytesIO()
        img.save(buf, format="WEBP", quality=88)
        key = storage.build_key("avatars", out_name)
        ref = storage.upload_bytes(
            key,
            buf.getvalue(),
            filename=out_name,
            content_type="image/webp",
            delete_after_days=0,
        )
        return storage.resolve_url(ref)

    avatar_dir = Path(current_app.config["UPLOAD_FOLDER"]) / "avatars"
    avatar_dir.mkdir(parents=True, exist_ok=True)
    out_path = avatar_dir / out_name
    img.save(str(out_path), format="WEBP", quality=88)
    return f"/files/avatars/{out_name}"


@public_bp.route("/bootstrap", methods=["GET"])
def public_bootstrap():
    """Return non-sensitive platform brand, auth policy & preset avatars."""
    ps = PlatformSettings.get_settings()
    data = ps.to_public_dict()
    data["preset_avatars"] = PRESET_AVATARS
    return success_response(data)


@public_bp.route("/legal", methods=["GET"])
def public_legal():
    """Return SQL-stored Terms of Service and Privacy Policy markdown."""
    ps = PlatformSettings.get_settings()
    return success_response(
        {
            "version": ps.terms_version,
            "brand_name": ps.brand_name,
            "terms_content": ps.terms_content,
            "privacy_content": ps.privacy_content,
            "updated_at": ps.updated_at.isoformat() + "Z" if ps.updated_at else None,
        }
    )


@auth_bp.route("/sms/send", methods=["POST"])
def auth_send_sms():
    """Send SMS verification code using SQL-configured Alibaba Cloud SMS."""
    data = request.get_json(silent=True) or {}
    phone = data.get("phone", "")
    purpose = (data.get("purpose") or "auth").strip()
    if purpose not in ("auth", "register", "login", "reset_password"):
        purpose = "auth"

    try:
        result = send_verification_code(phone=phone, purpose=purpose, ip_address=_client_ip())
        return success_response(result, "验证码已发送，请注意查收")
    except ValueError as exc:
        return bad_request(str(exc))
    except RuntimeError as exc:
        return error_response("SMS_SEND_FAILED", str(exc), 502)


@auth_bp.route("/avatar-upload", methods=["POST"])
def upload_onboarding_avatar():
    """Upload or register a direct-uploaded teacher avatar before or after onboarding."""
    from services.storage_service import get_storage_service, to_qiniu_ref

    json_data = request.get_json(silent=True) or {}
    if json_data.get("storage_key"):
        storage = get_storage_service()
        try:
            key = storage.validate_key_prefix(json_data["storage_key"], "avatars")
        except ValueError as exc:
            return bad_request(str(exc))
        ref = to_qiniu_ref(key)
        avatar_url = storage.resolve_url(
            ref,
            thumbnail_width=256,
            thumbnail_height=256,
            thumbnail_mode=1,
            quality=88,
            image_format="webp",
        )
        return success_response({"avatar_url": avatar_url, "storage_ref": ref}, "头像上传成功")

    if "avatar" not in request.files:
        return bad_request("请选择要上传的头像图片")
    try:
        avatar_url = _save_avatar_image(request.files["avatar"])
        return success_response({"avatar_url": avatar_url}, "头像上传成功")
    except ValueError as exc:
        return bad_request(str(exc))
    except Exception as exc:
        logger.error("Avatar upload failed: %s", exc)
        return error_response("AVATAR_UPLOAD_ERROR", "头像上传失败，请稍后重试", 500)


@auth_bp.route("/register", methods=["POST"])
def teacher_register():
    """Teacher onboarding certification submission (with optional SMS, password, invite code)."""
    ps = PlatformSettings.get_settings()
    if not ps.allow_registration:
        return error_response("REGISTRATION_CLOSED", "平台当前暂未开放新教师入驻，请联系管理员", 403)

    data = request.get_json(silent=True) or {}
    phone = normalize_phone(data.get("phone", ""))
    name = (data.get("name") or "").strip()
    school = (data.get("school") or "").strip()
    stage = (data.get("stage") or "").strip()[:32]
    subject = (data.get("subject") or "").strip()[:64]
    avatar_url = (data.get("avatar_url") or "preset:warm-book").strip()
    password = (data.get("password") or "").strip()
    sms_code = (data.get("sms_code") or "").strip()
    invite_code_raw = (data.get("invite_code") or "").strip()
    agreed_terms = bool(data.get("agreed_terms"))

    if not is_valid_phone(phone):
        return bad_request("请输入正确的 11 位中国大陆手机号")
    if len(name) < 2 or len(name) > 32:
        return bad_request("请输入真实教师姓名（2-32个字符）")
    if len(school) < 2 or len(school) > 100:
        return bad_request("请输入所在学校名称（2-100个字符）")
    if not agreed_terms:
        return bad_request("请先阅读并同意《用户服务协议》和《个人信息与隐私保护政策》")

    if not _is_allowed_avatar_value(avatar_url):
        avatar_url = "preset:warm-book"

    auth_mode = ps.effective_auth_mode()
    if auth_mode in ("sms_only", "sms_or_password"):
        if not sms_code:
            return bad_request("请输入短信验证码")
        ok, err_msg = verify_sms_code(phone, sms_code)
        if not ok:
            return bad_request(err_msg)
        if password and len(password) < 6:
            return bad_request("登录密码至少需要 6 位字符")
    else:
        if len(password) < 6:
            return bad_request("请设置至少 6 位的登录密码")

    if Teacher.query.filter_by(phone=phone).first():
        return error_response("PHONE_ALREADY_EXISTS", "该手机号已完成注册，请直接登录", 409)

    invite_obj = None
    if ps.require_invite_code or invite_code_raw:
        if ps.require_invite_code and not invite_code_raw:
            return bad_request("当前需要邀请码方可入驻，请向教研负责人或管理员获取")
        if invite_code_raw:
            invite_obj, inv_err = _validate_invite_code(invite_code_raw)
            if inv_err:
                return bad_request(inv_err)

    auto_approve = bool(ps.teacher_auto_approve) or (bool(invite_obj and invite_obj.auto_approve))
    now = _utcnow_naive()

    teacher = Teacher(
        phone=phone,
        password_hash=hash_password(password) if password else None,
        name=name,
        school=school,
        stage=stage or None,
        subject=subject or None,
        avatar_url=avatar_url,
        status=TEACHER_STATUS_APPROVED if auto_approve else TEACHER_STATUS_PENDING,
        authorized_by="auto" if auto_approve else None,
        authorized_at=now if auto_approve else None,
        invite_code_used=invite_obj.code if invite_obj else None,
        agreed_terms_at=now,
        agreed_terms_version=ps.terms_version,
        last_login_at=now,
    )
    db.session.add(teacher)
    if invite_obj:
        invite_obj.used_count += 1
    db.session.commit()

    token = create_session_token(teacher.id, "teacher")
    payload = {
        "teacher": teacher.to_dict(),
        "quota": get_teacher_quota_summary(teacher),
    }
    msg = "教师认证已完成，欢迎开始备课" if auto_approve else "认证资料已提交，正在等待管理员审核授权"
    resp = make_response(success_response(payload, msg, 201))
    return set_session_cookie(resp, token, "teacher")


@auth_bp.route("/login", methods=["POST"])
def teacher_login():
    """Teacher login supporting password or Alibaba Cloud SMS OTP."""
    ps = PlatformSettings.get_settings()
    data = request.get_json(silent=True) or {}
    phone = normalize_phone(data.get("phone", ""))
    login_type = (data.get("login_type") or "").strip()
    password = (data.get("password") or "").strip()
    sms_code = (data.get("sms_code") or "").strip()

    if not is_valid_phone(phone):
        return bad_request("请输入正确的 11 位中国大陆手机号")

    teacher = Teacher.query.filter_by(phone=phone).first()
    if not teacher:
        return error_response("TEACHER_NOT_FOUND", "该手机号尚未认证入驻，请先提交教师认证", 404)

    auth_mode = ps.effective_auth_mode()
    use_sms = (login_type == "sms") or (auth_mode == "sms_only") or (bool(sms_code) and not password)

    if use_sms:
        if not ps.sms_enabled:
            return bad_request("当前未启用短信登录，请使用密码登录")
        if not sms_code:
            return bad_request("请输入短信验证码")
        ok, err_msg = verify_sms_code(phone, sms_code)
        if not ok:
            return bad_request(err_msg)
    else:
        if not password:
            return bad_request("请输入登录密码")
        if not teacher.password_hash:
            return bad_request("该账号未设置密码，请使用短信验证码登录或联系管理员重置密码")
        if not verify_password(teacher.password_hash, password):
            return error_response("INVALID_CREDENTIALS", "手机号或密码错误", 401)

    teacher.last_login_at = _utcnow_naive()
    db.session.commit()

    token = create_session_token(teacher.id, "teacher")
    payload = {
        "teacher": teacher.to_dict(),
        "quota": get_teacher_quota_summary(teacher),
    }
    resp = make_response(success_response(payload, "登录成功"))
    return set_session_cookie(resp, token, "teacher")


@auth_bp.route("/logout", methods=["POST"])
def teacher_logout():
    resp = make_response(success_response(message="已退出登录"))
    return clear_session_cookie(resp, "teacher")


@auth_bp.route("/me", methods=["GET"])
def teacher_me():
    teacher = get_current_teacher()
    if not teacher:
        return error_response("UNAUTHORIZED", "未登录", 401)
    return success_response(
        {
            "teacher": teacher.to_dict(),
            "quota": get_teacher_quota_summary(teacher),
        }
    )


@auth_bp.route("/profile", methods=["PUT"])
def update_teacher_profile():
    teacher = get_current_teacher()
    if not teacher:
        return error_response("UNAUTHORIZED", "请先登录", 401)

    data = request.get_json(silent=True) or {}
    if "name" in data:
        name = (data.get("name") or "").strip()
        if len(name) < 2 or len(name) > 32:
            return bad_request("教师姓名需为 2-32 个字符")
        teacher.name = name
    if "school" in data:
        school = (data.get("school") or "").strip()
        if len(school) < 2 or len(school) > 100:
            return bad_request("学校名称需为 2-100 个字符")
        teacher.school = school
    if "stage" in data:
        teacher.stage = (data.get("stage") or "").strip()[:32] or None
    if "subject" in data:
        teacher.subject = (data.get("subject") or "").strip()[:64] or None
    if "avatar_url" in data:
        avatar = (data.get("avatar_url") or "").strip()
        if _is_allowed_avatar_value(avatar):
            teacher.avatar_url = avatar
    if data.get("new_password"):
        new_pw = str(data["new_password"]).strip()
        if len(new_pw) < 6:
            return bad_request("新密码至少需要 6 位字符")
        if teacher.password_hash:
            old_pw = str(data.get("current_password") or "")
            if not verify_password(teacher.password_hash, old_pw):
                return bad_request("当前密码不正确")
        teacher.password_hash = hash_password(new_pw)

    # Allow rejected teachers to resubmit for review
    if data.get("resubmit") and teacher.status == TEACHER_STATUS_REJECTED:
        ps = PlatformSettings.get_settings()
        teacher.reject_reason = None
        if ps.teacher_auto_approve:
            teacher.status = TEACHER_STATUS_APPROVED
            teacher.authorized_by = "auto"
            teacher.authorized_at = _utcnow_naive()
        else:
            teacher.status = TEACHER_STATUS_PENDING

    teacher.updated_at = _utcnow_naive()
    db.session.commit()
    return success_response(
        {
            "teacher": teacher.to_dict(),
            "quota": get_teacher_quota_summary(teacher),
        },
        "个人资料已更新",
    )


@auth_bp.route("/runtime-config", methods=["GET"])
def teacher_runtime_config():
    """Non-sensitive runtime configuration for DetailEditor & SlidePreview.

    Merges global non-sensitive defaults from Settings with the current teacher's
    personal preferences_json so teachers never touch /api/settings.
    """
    teacher = get_current_teacher()
    settings = Settings.get_settings()
    base = {
        "output_language": settings.output_language or Config.OUTPUT_LANGUAGE,
        "image_resolution": settings.image_resolution or Config.DEFAULT_RESOLUTION,
        "image_aspect_ratio": settings.image_aspect_ratio or Config.DEFAULT_ASPECT_RATIO,
        "elevenlabs_enabled": bool(settings.elevenlabs_enabled and settings.elevenlabs_api_key),
        "description_generation_mode": settings.description_generation_mode or "streaming",
        "description_extra_fields": settings.get_description_extra_fields(),
        "image_prompt_extra_fields": settings.get_image_prompt_extra_fields(),
        "enable_image_quality_control": bool(settings.enable_image_quality_control),
    }
    if teacher:
        prefs = teacher.get_preferences()
        for k in (
            "description_generation_mode",
            "description_extra_fields",
            "image_prompt_extra_fields",
            "enable_image_quality_control",
        ):
            if k in prefs and prefs[k] is not None:
                base[k] = prefs[k]
    return success_response(base)


@auth_bp.route("/preferences", methods=["PUT"])
def update_teacher_preferences():
    """Persist teacher-scoped editor preferences without touching global SQL settings."""
    teacher = get_current_teacher()
    if not teacher:
        return error_response("UNAUTHORIZED", "请先登录", 401)
    if teacher.status == TEACHER_STATUS_DISABLED:
        return error_response("TEACHER_DISABLED", "账号已停用", 403)

    data = request.get_json(silent=True) or {}
    updates = {}
    if "description_generation_mode" in data:
        mode = str(data["description_generation_mode"] or "streaming")
        if mode in ("streaming", "parallel"):
            updates["description_generation_mode"] = mode
    if "description_extra_fields" in data and isinstance(data["description_extra_fields"], list):
        updates["description_extra_fields"] = [
            str(x).strip() for x in data["description_extra_fields"] if str(x).strip()
        ][:12]
    if "image_prompt_extra_fields" in data and isinstance(data["image_prompt_extra_fields"], list):
        updates["image_prompt_extra_fields"] = [
            str(x).strip() for x in data["image_prompt_extra_fields"] if str(x).strip()
        ][:12]
    if "enable_image_quality_control" in data:
        updates["enable_image_quality_control"] = bool(data["enable_image_quality_control"])

    if updates:
        teacher.set_preferences(updates)
        teacher.updated_at = _utcnow_naive()
        db.session.commit()

    return teacher_runtime_config()


@auth_bp.route("/elevenlabs-voices", methods=["GET"])
@require_teacher
def teacher_elevenlabs_voices():
    """Read-only ElevenLabs voice catalog for approved teachers when enabled by admin."""
    from controllers.settings_controller import build_elevenlabs_voices_response
    return build_elevenlabs_voices_response(require_enabled=True)

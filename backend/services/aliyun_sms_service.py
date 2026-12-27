"""Alibaba Cloud SMS service supporting both Dysmsapi (SendSms) and Dypnsapi (SendSmsVerifyCode).

Uses pure standard-library HMAC-SHA256 (ACS3 OpenAPI V3) + httpx so no heavy SDK
dependencies are needed and every credential/template parameter is hot-loaded from SQL.
"""
import hashlib
import hmac
import json
import logging
import re
import secrets
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, Optional, Tuple
from urllib.parse import quote

import httpx

from models import db, PlatformSettings, SmsVerificationCode

logger = logging.getLogger(__name__)

CHINA_PHONE_RE = re.compile(r"^1[3-9]\d{9}$")
MAX_OTP_ATTEMPTS = 5


def normalize_phone(raw: str) -> str:
    phone = (raw or "").strip().replace(" ", "").replace("-", "")
    if phone.startswith("+86"):
        phone = phone[3:]
    elif phone.startswith("86") and len(phone) == 13:
        phone = phone[2:]
    return phone


def is_valid_phone(phone: str) -> bool:
    return bool(CHINA_PHONE_RE.match(phone))


def _utcnow_naive() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def _percent_encode(value: str) -> str:
    return quote(str(value), safe="-_.~")


def _sha256_hex(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _render_template_param(template_param: str, code: str, ttl_seconds: int) -> str:
    """Substitute ${code} and ${min} placeholders and validate JSON output."""
    minutes = max(1, (int(ttl_seconds) + 59) // 60)
    raw = (template_param or "").strip() or '{"code":"${code}"}'
    rendered = raw.replace("${code}", code).replace("${min}", str(minutes))
    # Support Alibaba Cloud Dypnsapi ##code## placeholder as well if user keeps it literally
    try:
        parsed = json.loads(rendered)
        if isinstance(parsed, dict):
            return json.dumps(parsed, ensure_ascii=False, separators=(",", ":"))
    except (json.JSONDecodeError, TypeError):
        pass
    return json.dumps({"code": code}, ensure_ascii=False, separators=(",", ":"))


def _sign_acs3_request(
    *,
    method: str,
    host: str,
    action: str,
    version: str,
    query_params: Dict[str, Any],
    access_key_id: str,
    access_key_secret: str,
    region_id: str = "cn-hangzhou",
) -> Tuple[str, Dict[str, str]]:
    """Build URL and headers signed with Alibaba Cloud OpenAPI V3 (ACS3-HMAC-SHA256)."""
    now = datetime.now(timezone.utc)
    iso_date = now.strftime("%Y-%m-%dT%H:%M:%SZ")
    nonce = uuid.uuid4().hex
    payload_hash = _sha256_hex(b"")

    sorted_items = sorted(
        ((str(k), str(v)) for k, v in query_params.items() if v is not None and str(v) != ""),
        key=lambda kv: kv[0],
    )
    canonical_query = "&".join(f"{_percent_encode(k)}={_percent_encode(v)}" for k, v in sorted_items)

    headers_to_sign = {
        "host": host,
        "x-acs-action": action,
        "x-acs-content-sha256": payload_hash,
        "x-acs-date": iso_date,
        "x-acs-signature-nonce": nonce,
        "x-acs-version": version,
    }
    if region_id:
        headers_to_sign["x-acs-region-id"] = region_id
    sorted_header_keys = sorted(headers_to_sign.keys())
    canonical_headers = "".join(f"{k}:{headers_to_sign[k].strip()}\n" for k in sorted_header_keys)
    signed_headers = ";".join(sorted_header_keys)

    canonical_request = "\n".join(
        [
            method.upper(),
            "/",
            canonical_query,
            canonical_headers,
            signed_headers,
            payload_hash,
        ]
    )
    string_to_sign = f"ACS3-HMAC-SHA256\n{_sha256_hex(canonical_request.encode('utf-8'))}"
    signature = hmac.new(
        access_key_secret.encode("utf-8"),
        string_to_sign.encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()

    authorization = (
        f"ACS3-HMAC-SHA256 Credential={access_key_id},"
        f"SignedHeaders={signed_headers},Signature={signature}"
    )

    request_headers = {
        "Host": host,
        "x-acs-action": action,
        "x-acs-version": version,
        "x-acs-date": iso_date,
        "x-acs-signature-nonce": nonce,
        "x-acs-content-sha256": payload_hash,
        "Authorization": authorization,
        "Accept": "application/json",
    }
    if region_id:
        request_headers["x-acs-region-id"] = region_id

    url = f"https://{host}/"
    if canonical_query:
        url = f"{url}?{canonical_query}"
    return url, request_headers


def _build_aliyun_sms_payload(
    cfg: Dict[str, Any], phone: str, code: str
) -> Tuple[str, str, str, Dict[str, Any]]:
    """Build (host, action, version, query_params) for either Dysmsapi or Dypnsapi."""
    provider = cfg.get("provider", "aliyun_dysmsapi")
    host = (cfg.get("endpoint") or "").strip().replace("https://", "").replace("http://", "").rstrip("/")
    template_param = _render_template_param(
        cfg.get("template_param", ""),
        code=code,
        ttl_seconds=cfg.get("code_ttl_seconds", 300),
    )

    extra = cfg.get("extra_params") if isinstance(cfg.get("extra_params"), dict) else {}

    if provider == "aliyun_dypnsapi":
        host = host or "dypnsapi.aliyuncs.com"
        action = "SendSmsVerifyCode"
        version = "2017-05-25"
        params: Dict[str, Any] = {
            "PhoneNumber": phone,
            "SignName": cfg["sign_name"],
            "TemplateCode": cfg["template_code"],
            "TemplateParam": template_param,
            "CountryCode": cfg.get("country_code") or "86",
        }
        if "##code##" in template_param:
            params["ValidTime"] = str(cfg.get("code_ttl_seconds", 300))
            params["CodeLength"] = str(len(code))
            params["Interval"] = str(cfg.get("cooldown_seconds", 60))
            params["ReturnVerifyCode"] = "true"
        if cfg.get("scheme_name"):
            params["SchemeName"] = cfg["scheme_name"]
        if cfg.get("out_id"):
            params["OutId"] = cfg["out_id"]
        if cfg.get("up_extend_code"):
            params["SmsUpExtendCode"] = cfg["up_extend_code"]
    else:
        host = host or "dysmsapi.aliyuncs.com"
        action = "SendSms"
        version = "2017-05-25"
        params = {
            "PhoneNumbers": phone,
            "SignName": cfg["sign_name"],
            "TemplateCode": cfg["template_code"],
            "TemplateParam": template_param,
        }
        if cfg.get("out_id"):
            params["OutId"] = cfg["out_id"]
        if cfg.get("up_extend_code"):
            params["SmsUpExtendCode"] = cfg["up_extend_code"]

    for k, v in extra.items():
        if k and v is not None and str(v) != "" and k not in params:
            params[str(k)] = str(v)

    return host, action, version, params


def dispatch_aliyun_sms(
    cfg: Dict[str, Any], phone: str, code: str, timeout: float = 12.0
) -> Dict[str, Any]:
    """Send SMS via Alibaba Cloud OpenAPI V3 and return normalized result."""
    ak_id = (cfg.get("access_key_id") or "").strip()
    ak_secret = (cfg.get("access_key_secret") or "").strip()
    if not ak_id or not ak_secret:
        raise ValueError("尚未配置阿里云 AccessKey ID 或 AccessKey Secret，请先在管理后台完成配置")

    host, action, version, params = _build_aliyun_sms_payload(cfg, phone, code)
    url, headers = _sign_acs3_request(
        method="POST",
        host=host,
        action=action,
        version=version,
        query_params=params,
        access_key_id=ak_id,
        access_key_secret=ak_secret,
        region_id=cfg.get("region_id") or "cn-hangzhou",
    )

    try:
        with httpx.Client(timeout=timeout) as client:
            resp = client.post(url, headers=headers)
    except httpx.HTTPError as exc:
        logger.error("Alibaba Cloud SMS network error: %s", exc)
        raise RuntimeError(f"短信服务网络连接失败：{exc}") from exc

    try:
        body = resp.json()
    except ValueError:
        body = {"RawBody": resp.text[:500]}

    resp_code = str(body.get("Code", ""))
    message = str(body.get("Message", resp.reason_phrase or ""))
    request_id = str(body.get("RequestId", ""))
    ok = resp.status_code == 200 and resp_code.upper() == "OK"
    model_data = body.get("Model") if isinstance(body.get("Model"), dict) else {}
    returned_code = str(model_data.get("VerifyCode") or "").strip()

    return {
        "ok": ok,
        "http_status": resp.status_code,
        "code": resp_code,
        "message": message,
        "request_id": request_id,
        "resolved_code": returned_code or code,
        "provider": cfg.get("provider"),
        "action": action,
        "endpoint": host,
        "sign_name": cfg.get("sign_name"),
        "template_code": cfg.get("template_code"),
        "raw": body,
    }


def _hash_otp(phone: str, code: str, secret: str) -> str:
    return hmac.new(
        secret.encode("utf-8"),
        f"{phone}:{code}".encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()


def send_verification_code(
    phone: str,
    purpose: str = "auth",
    ip_address: Optional[str] = None,
) -> Dict[str, Any]:
    """Rate-limit, persist OTP in SQL, and send through Alibaba Cloud SMS."""
    clean_phone = normalize_phone(phone)
    if not is_valid_phone(clean_phone):
        raise ValueError("请输入正确的 11 位中国大陆手机号")

    ps = PlatformSettings.get_settings()
    cfg = ps.resolved_sms_config()
    if not cfg["enabled"]:
        raise ValueError("平台尚未开启短信验证码服务，请使用密码方式或联系管理员")

    now = _utcnow_naive()

    # Cooldown check
    latest = (
        SmsVerificationCode.query.filter_by(phone=clean_phone)
        .order_by(SmsVerificationCode.created_at.desc())
        .first()
    )
    if latest and latest.created_at:
        elapsed = (now - latest.created_at).total_seconds()
        if elapsed < cfg["cooldown_seconds"]:
            remain = int(cfg["cooldown_seconds"] - elapsed) + 1
            raise ValueError(f"发送过于频繁，请 {remain} 秒后再试")

    # Daily limit per phone
    day_start = now.replace(hour=0, minute=0, second=0, microsecond=0)
    today_count = SmsVerificationCode.query.filter(
        SmsVerificationCode.phone == clean_phone,
        SmsVerificationCode.created_at >= day_start,
    ).count()
    if today_count >= cfg["daily_limit_per_phone"]:
        raise ValueError("今日验证码发送次数已达上限，请明天再试或联系管理员")

    code = f"{secrets.randbelow(1000000):06d}"
    result = dispatch_aliyun_sms(cfg, clean_phone, code)
    if not result["ok"]:
        logger.warning(
            "Alibaba Cloud SMS failed for %s: code=%s msg=%s req=%s",
            clean_phone[-4:],
            result["code"],
            result["message"],
            result["request_id"],
        )
        raise RuntimeError(f"短信发送失败（{result['code'] or result['http_status']}）：{result['message']}")

    effective_code = str(result.get("resolved_code") or code)
    otp_row = SmsVerificationCode(
        phone=clean_phone,
        purpose=purpose,
        code_hash=_hash_otp(clean_phone, effective_code, ps.jwt_secret or "lxx-sms"),
        expires_at=now + timedelta(seconds=cfg["code_ttl_seconds"]),
        ip_address=ip_address,
        created_at=now,
    )
    db.session.add(otp_row)
    db.session.commit()

    return {
        "cooldown_seconds": cfg["cooldown_seconds"],
        "ttl_seconds": cfg["code_ttl_seconds"],
        "request_id": result["request_id"],
    }


def verify_sms_code(phone: str, code: str, purpose: Optional[str] = None) -> Tuple[bool, str]:
    """Verify OTP against SQL table with attempt tracking and replay prevention."""
    clean_phone = normalize_phone(phone)
    clean_code = (code or "").strip()
    if not is_valid_phone(clean_phone) or not clean_code:
        return False, "手机号或验证码格式不正确"

    ps = PlatformSettings.get_settings()
    now = _utcnow_naive()

    query = SmsVerificationCode.query.filter(
        SmsVerificationCode.phone == clean_phone,
        SmsVerificationCode.used_at.is_(None),
    )
    if purpose:
        query = query.filter(SmsVerificationCode.purpose == purpose)
    record = query.order_by(SmsVerificationCode.created_at.desc()).first()

    if not record:
        return False, "验证码不存在或已使用，请重新获取"
    if record.expires_at < now:
        return False, "验证码已过期，请重新获取"
    if record.attempts >= MAX_OTP_ATTEMPTS:
        return False, "验证码错误次数过多，请重新获取"

    expected = _hash_otp(clean_phone, clean_code, ps.jwt_secret or "lxx-sms")
    if not hmac.compare_digest(record.code_hash, expected):
        record.attempts += 1
        db.session.commit()
        return False, "短信验证码错误，请核对后重试"

    record.used_at = now
    db.session.commit()
    return True, ""


def send_test_sms(phone: str, override: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """Send a diagnostic test SMS from Admin panel without requiring sms_enabled=True."""
    clean_phone = normalize_phone(phone)
    if not is_valid_phone(clean_phone):
        raise ValueError("请输入正确的 11 位测试手机号")

    ps = PlatformSettings.get_settings()
    cfg = ps.resolved_sms_config()
    if override:
        from models.platform_settings import SMS_PROVIDER_DEFAULTS

        provider = override.get("sms_provider") or cfg["provider"]
        if provider not in SMS_PROVIDER_DEFAULTS:
            provider = "aliyun_dysmsapi"
        defaults = SMS_PROVIDER_DEFAULTS[provider]
        cfg["provider"] = provider
        if override.get("sms_access_key_id"):
            cfg["access_key_id"] = str(override["sms_access_key_id"]).strip()
        if override.get("sms_access_key_secret"):
            cfg["access_key_secret"] = str(override["sms_access_key_secret"]).strip()
        for field_key, cfg_key, default_val in [
            ("sms_sign_name", "sign_name", defaults["sign_name"]),
            ("sms_template_code", "template_code", defaults["template_code"]),
            ("sms_template_param", "template_param", defaults["template_param"]),
            ("sms_endpoint", "endpoint", defaults["endpoint"]),
            ("sms_region_id", "region_id", defaults["region_id"]),
            ("sms_country_code", "country_code", defaults["country_code"]),
        ]:
            if field_key in override:
                val = str(override.get(field_key) or "").strip()
                cfg[cfg_key] = val or default_val
        for field_key, cfg_key in [
            ("sms_scheme_name", "scheme_name"),
            ("sms_out_id", "out_id"),
            ("sms_up_extend_code", "up_extend_code"),
        ]:
            if field_key in override:
                cfg[cfg_key] = str(override.get(field_key) or "").strip()
        if "sms_extra_params_json" in override:
            raw_extra = str(override.get("sms_extra_params_json") or "").strip()
            if raw_extra:
                try:
                    parsed = json.loads(raw_extra)
                    if isinstance(parsed, dict):
                        cfg["extra_params"] = parsed
                except json.JSONDecodeError as exc:
                    raise ValueError(f"额外扩展参数 JSON 格式有误：{exc}") from exc
            else:
                cfg["extra_params"] = {}

    test_code = f"{secrets.randbelow(1000000):06d}"
    result = dispatch_aliyun_sms(cfg, clean_phone, test_code)
    result["test_code"] = str(result.get("resolved_code") or test_code)
    return result

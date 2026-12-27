"""Unit tests for Alibaba Cloud SMS service (Dysmsapi & Dypnsapi, defaults, signing, OTP replay/cooldown)."""
import json
import sys
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

BACKEND_DIR = Path(__file__).resolve().parents[2]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app import create_app
from models import db, PlatformSettings
from services.aliyun_sms_service import (
    _build_aliyun_sms_payload,
    _render_template_param,
    _sign_acs3_request,
    send_verification_code,
    verify_sms_code,
)


@pytest.fixture()
def sms_app(tmp_path, monkeypatch):
    db_file = tmp_path / "sms_test.db"
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{db_file.as_posix()}")
    monkeypatch.setenv("BANANA_SKIP_AUTO_MIGRATE", "1")
    app = create_app()
    app.config["TESTING"] = True
    with app.app_context():
        db.create_all()
        PlatformSettings.get_settings()
    yield app
    with app.app_context():
        db.session.remove()
        db.engine.dispose()


def test_template_param_defaults_and_placeholder_rendering():
    assert _render_template_param("", "123456", 300) == '{"code":"123456"}'
    assert _render_template_param('{"code":"${code}","min":"${min}"}', "654321", 300) == '{"code":"654321","min":"5"}'


def test_dysmsapi_and_dypnsapi_payload_and_acs3_signature(sms_app):
    with sms_app.app_context():
        ps = PlatformSettings.get_settings()
        ps.sms_access_key_id = "LTAI5tTestId"
        ps.sms_access_key_secret = "SecretKey123456"
        # Leave SignName / TemplateCode / TemplateParam blank -> defaults applied
        ps.sms_provider = "aliyun_dysmsapi"
        cfg_dys = ps.resolved_sms_config()
        host, action, version, params = _build_aliyun_sms_payload(cfg_dys, "13800138000", "246810")
        assert host == "dysmsapi.aliyuncs.com"
        assert action == "SendSms"
        assert version == "2017-05-25"
        assert params["PhoneNumbers"] == "13800138000"
        assert params["SignName"] == "阿里云短信测试"
        assert params["TemplateCode"] == "SMS_154950909"
        assert json.loads(params["TemplateParam"]) == {"code": "246810"}

        url, headers = _sign_acs3_request(
            method="POST",
            host=host,
            action=action,
            version=version,
            query_params=params,
            access_key_id="LTAI5tTestId",
            access_key_secret="SecretKey123456",
        )
        assert url.startswith("https://dysmsapi.aliyuncs.com/?")
        assert headers["Authorization"].startswith("ACS3-HMAC-SHA256 Credential=LTAI5tTestId,")
        assert "x-acs-region-id" in headers["Authorization"]
        assert headers["x-acs-action"] == "SendSms"

        # Switch to Dypnsapi
        ps.sms_provider = "aliyun_dypnsapi"
        ps.sms_scheme_name = "默认方案"
        cfg_dyp = ps.resolved_sms_config()
        host2, action2, _, params2 = _build_aliyun_sms_payload(cfg_dyp, "13800138000", "135790")
        assert host2 == "dypnsapi.aliyuncs.com"
        assert action2 == "SendSmsVerifyCode"
        assert params2["PhoneNumber"] == "13800138000"
        assert params2["SignName"] == "速通互联验证码"
        assert params2["TemplateCode"] == "100001"
        assert params2["SchemeName"] == "默认方案"
        assert params2["ReturnVerifyCode"] == "true"
        assert json.loads(params2["TemplateParam"]) == {"code": "##code##", "min": "5"}


def test_sms_otp_send_verify_cooldown_and_replay_protection(sms_app):
    with sms_app.app_context():
        ps = PlatformSettings.get_settings()
        ps.sms_enabled = True
        ps.sms_access_key_id = "LTAI5tTestId"
        ps.sms_access_key_secret = "SecretKey123456"
        ps.sms_cooldown_seconds = 60
        db.session.commit()

        captured = {}

        def fake_dispatch(cfg, phone, code, timeout=12.0):
            captured["code"] = code
            return {
                "ok": True,
                "http_status": 200,
                "code": "OK",
                "message": "OK",
                "request_id": "req-123",
            }

        with patch("services.aliyun_sms_service.dispatch_aliyun_sms", side_effect=fake_dispatch):
            res = send_verification_code("13800138009", purpose="register")
            assert res["request_id"] == "req-123"
            sent_code = captured["code"]
            assert len(sent_code) == 6

            # Immediate resend blocked by cooldown
            with pytest.raises(ValueError, match="发送过于频繁"):
                send_verification_code("13800138009", purpose="register")

        # Wrong code fails
        ok_bad, msg_bad = verify_sms_code("13800138009", "000000")
        assert ok_bad is False
        assert "错误" in msg_bad

        # Right code succeeds once
        ok_good, _ = verify_sms_code("13800138009", sent_code)
        assert ok_good is True

        # Replay fails
        ok_replay, _ = verify_sms_code("13800138009", sent_code)
        assert ok_replay is False

"""Comprehensive tests for SQL-backed teacher platform, Admin authorization, hot config & tenant isolation."""
import io
import os
import sys
from pathlib import Path
from unittest.mock import patch

import pytest
from PIL import Image

BACKEND_DIR = Path(__file__).resolve().parents[2]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app import create_app
from models import (
    db,
    AdminUser,
    PlatformSettings,
    Project,
    Settings,
    Teacher,
)
from services.export_service import ExportService


@pytest.fixture()
def platform_app(tmp_path, monkeypatch):
    db_file = tmp_path / "platform_test.db"
    upload_dir = tmp_path / "uploads"
    upload_dir.mkdir(parents=True, exist_ok=True)

    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{db_file.as_posix()}")
    monkeypatch.setenv("UPLOAD_FOLDER", str(upload_dir))
    monkeypatch.setenv("ADMIN_USERNAME", "rootadmin")
    monkeypatch.setenv("ADMIN_PASSWORD", "AdminPass123!")
    monkeypatch.setenv("BANANA_SKIP_AUTO_MIGRATE", "1")

    app = create_app()
    app.config["TESTING"] = True
    app.config["ENFORCE_AUTH"] = True
    app.config["UPLOAD_FOLDER"] = str(upload_dir)

    with app.app_context():
        db.create_all()
        PlatformSettings.get_settings()
        from utils.auth import ensure_default_admin_exists
        ensure_default_admin_exists()

    yield app

    with app.app_context():
        db.session.remove()
        db.engine.dispose()


def _login_admin(client):
    res = client.post(
        "/api/admin/auth/login",
        json={"username": "rootadmin", "password": "AdminPass123!"},
    )
    assert res.status_code == 200, res.get_json()
    return res


def _register_teacher(client, phone, name, school, password="Password123!", invite_code=None):
    payload = {
        "phone": phone,
        "name": name,
        "school": school,
        "stage": "高中",
        "subject": "物理",
        "avatar_url": "preset:warm-book",
        "password": password,
        "agreed_terms": True,
    }
    if invite_code:
        payload["invite_code"] = invite_code
    return client.post("/api/auth/register", json=payload)


def test_public_bootstrap_and_legal_from_sql(platform_app):
    client = platform_app.test_client()
    r = client.get("/api/public/bootstrap")
    assert r.status_code == 200
    data = r.get_json()["data"]
    assert data["brand_name"] == "理想学 · 教师备课"
    assert data["sms_enabled"] is False
    assert data["auth_mode"] == "password_only"
    assert len(data["preset_avatars"]) >= 6

    legal = client.get("/api/public/legal")
    assert legal.status_code == 200
    ld = legal.get_json()["data"]
    assert "用户服务协议" in ld["terms_content"]
    assert "个人信息与隐私保护政策" in ld["privacy_content"]


def test_sql_hot_config_and_admin_authorization_lifecycle(platform_app):
    admin_client = platform_app.test_client()
    teacher_client = platform_app.test_client()

    # Unauthenticated cannot access admin or global settings or projects
    assert teacher_client.get("/api/admin/teachers").status_code == 401
    assert teacher_client.get("/api/settings").status_code == 401
    assert teacher_client.get("/api/projects").status_code == 401

    _login_admin(admin_client)

    # Admin updates brand + switches to manual approval in SQL (zero restart!)
    upd = admin_client.put(
        "/api/admin/platform-settings",
        json={
            "brand_name": "理想学 · 备课空间",
            "teacher_auto_approve": False,
            "default_daily_project_limit": 2,
        },
    )
    assert upd.status_code == 200

    # Public bootstrap reflects SQL change immediately
    boot = teacher_client.get("/api/public/bootstrap").get_json()["data"]
    assert boot["brand_name"] == "理想学 · 备课空间"
    assert boot["teacher_auto_approve"] is False

    # Teacher registers -> enters pending state (cannot create project yet)
    reg = _register_teacher(teacher_client, "13800138001", "林清", "北京四中")
    assert reg.status_code == 201
    teacher_id = reg.get_json()["data"]["teacher"]["id"]
    assert reg.get_json()["data"]["teacher"]["status"] == "pending"

    blocked = teacher_client.get("/api/projects")
    assert blocked.status_code == 403
    assert blocked.get_json()["error"]["code"] == "TEACHER_PENDING_APPROVAL"

    # Admin views teachers and approves this teacher -> immediate effect without re-login!
    listing = admin_client.get("/api/admin/teachers?status=pending").get_json()["data"]
    assert listing["total"] == 1
    assert listing["teachers"][0]["id"] == teacher_id

    auth_res = admin_client.post(
        f"/api/admin/teachers/{teacher_id}/authorize",
        json={"action": "approve"},
    )
    assert auth_res.status_code == 200
    assert auth_res.get_json()["data"]["status"] == "approved"

    # Teacher now immediately accesses workspace and creates 2 projects (hits quota on 3rd)
    assert teacher_client.get("/api/projects").status_code == 200
    p1 = teacher_client.post("/api/projects", json={"creation_type": "blank"})
    p2 = teacher_client.post("/api/projects", json={"creation_type": "blank"})
    p3 = teacher_client.post("/api/projects", json={"creation_type": "blank"})
    assert p1.status_code == 201
    assert p2.status_code == 201
    assert p3.status_code == 429
    assert p3.get_json()["error"]["code"] == "QUOTA_EXCEEDED"

    # Admin raises this teacher's personal daily quota -> immediately unblocked!
    q_upd = admin_client.put(
        f"/api/admin/teachers/{teacher_id}",
        json={"daily_project_limit": 5},
    )
    assert q_upd.status_code == 200
    p3_retry = teacher_client.post("/api/projects", json={"creation_type": "blank"})
    assert p3_retry.status_code == 201

    # Admin revokes/disables teacher -> immediate block on next request
    dis = admin_client.post(
        f"/api/admin/teachers/{teacher_id}/authorize",
        json={"action": "disable", "reason": "测试撤销授权"},
    )
    assert dis.status_code == 200
    blocked_again = teacher_client.get("/api/projects")
    assert blocked_again.status_code == 403
    assert blocked_again.get_json()["error"]["code"] == "TEACHER_DISABLED"

    # Audit logs captured the admin actions
    logs = admin_client.get("/api/admin/audit-logs").get_json()["data"]["logs"]
    actions = {l["action"] for l in logs}
    assert {"teacher_approve", "teacher_disable", "update_platform_settings", "update_teacher"} <= actions


def test_strict_multi_tenant_isolation_and_preferences(platform_app):
    t1 = platform_app.test_client()
    t2 = platform_app.test_client()

    assert _register_teacher(t1, "13900139001", "张敏", "人大附中").status_code == 201
    assert _register_teacher(t2, "13900139002", "王伟", "衡水中学").status_code == 201

    # Teacher 1 creates a project and a style template
    p1_res = t1.post("/api/projects", json={"creation_type": "idea", "idea_prompt": "牛顿第二定律"})
    assert p1_res.status_code == 201
    p1_id = p1_res.get_json()["data"]["project_id"]

    s1_res = t1.post(
        "/api/user-style-templates",
        json={"name": "我的板书风", "description": "暖纸板书风格"},
    )
    assert s1_res.status_code == 200
    s1_id = s1_res.get_json()["data"]["id"]

    # Teacher 2 cannot see or access Teacher 1's project or style template
    t2_projects = t2.get("/api/projects").get_json()["data"]["projects"]
    assert t2_projects == []
    assert t2.get(f"/api/projects/{p1_id}").status_code == 404
    assert t2.delete(f"/api/projects/{p1_id}").status_code == 404

    t2_styles = t2.get("/api/user-style-templates").get_json()["data"]["templates"]
    assert t2_styles == []
    assert t2.delete(f"/api/user-style-templates/{s1_id}").status_code == 404

    # Teachers CANNOT access global /api/settings, but CAN use runtime-config & personal preferences
    assert t1.get("/api/settings").status_code == 401
    assert t1.put("/api/settings", json={"api_key": "hacked"}).status_code == 401

    rt = t1.get("/api/auth/runtime-config")
    assert rt.status_code == 200
    assert "api_key" not in rt.get_json()["data"]

    pref = t1.put("/api/auth/preferences", json={"enable_image_quality_control": True})
    assert pref.status_code == 200
    assert pref.get_json()["data"]["enable_image_quality_control"] is True
    # Teacher 2 preference remains unaffected
    assert t2.get("/api/auth/runtime-config").get_json()["data"]["enable_image_quality_control"] is False


def test_invite_code_and_avatar_upload_and_export_metadata(platform_app, tmp_path):
    admin = platform_app.test_client()
    t_client = platform_app.test_client()
    _login_admin(admin)

    # Require invite code + manual approval globally, but invite code grants auto_approve
    admin.put(
        "/api/admin/platform-settings",
        json={"require_invite_code": True, "teacher_auto_approve": False},
    )
    inv_res = admin.post(
        "/api/admin/invite-codes",
        json={"code": "PHYS2026", "label": "物理教研组", "max_uses": 5, "auto_approve": True},
    )
    assert inv_res.status_code == 201

    # Registration without invite code fails
    r_fail = _register_teacher(t_client, "13700137001", "陈岚", "实验中学")
    assert r_fail.status_code == 400

    # Upload avatar image -> served publicly via /files/avatars/
    buf = io.BytesIO()
    Image.new("RGB", (320, 200), color=(240, 120, 50)).save(buf, format="PNG")
    buf.seek(0)
    up = t_client.post(
        "/api/auth/avatar-upload",
        data={"avatar": (buf, "me.png")},
        content_type="multipart/form-data",
    )
    assert up.status_code == 200
    avatar_url = up.get_json()["data"]["avatar_url"]
    assert avatar_url.startswith("/files/avatars/")
    assert t_client.get(avatar_url).status_code == 200

    # Registration with invite code succeeds and auto-approves
    r_ok = _register_teacher(t_client, "13700137001", "陈岚", "实验中学", invite_code="PHYS2026")
    assert r_ok.status_code == 201
    assert r_ok.get_json()["data"]["teacher"]["status"] == "approved"

    # Verify exported PPTX & PDF metadata do not contain "banana-slides"
    sample_img = tmp_path / "slide1.png"
    Image.new("RGB", (640, 360), color=(255, 253, 249)).save(sample_img)
    with platform_app.app_context():
        pptx_bytes = ExportService.create_pptx_from_images([str(sample_img)])
        pdf_bytes = ExportService.create_pdf_from_images([str(sample_img)])

    from pptx import Presentation
    import fitz

    prs = Presentation(io.BytesIO(pptx_bytes))
    assert prs.core_properties.author == "理想学 · 教师备课"
    assert "banana" not in (prs.core_properties.author or "").lower()

    pdf_doc = fitz.open(stream=pdf_bytes, filetype="pdf")
    assert pdf_doc.metadata.get("author") == "理想学 · 教师备课"
    assert "banana" not in (pdf_doc.metadata.get("producer") or "").lower()


def test_teacher_cannot_access_or_mutate_any_global_settings_endpoints(platform_app):
    admin = platform_app.test_client()
    teacher = platform_app.test_client()

    _login_admin(admin)
    assert _register_teacher(teacher, "13600136001", "周明", "清华附中").status_code == 201

    # Admin configures global API and model settings
    admin_put = admin.put(
        "/api/settings",
        json={
            "ai_provider_format": "openai",
            "api_base_url": "https://admin.example.com/v1",
            "api_key": "sk-admin-secret-key-1234567890",
            "text_model": "gpt-admin-model",
        },
    )
    assert admin_put.status_code == 200
    assert admin.get("/api/settings").status_code == 200

    # Approved teacher is blocked from every /api/settings and /api/settings/openai-oauth endpoint
    blocked_requests = [
        ("GET", "/api/settings", None),
        ("PUT", "/api/settings", {"api_base_url": "https://evil.example.com", "api_key": "hacked", "text_model": "evil"}),
        ("POST", "/api/settings/reset", None),
        ("GET", "/api/settings/active-config", None),
        ("POST", "/api/settings/verify", None),
        ("GET", "/api/settings/elevenlabs-voices", None),
        ("POST", "/api/settings/tests/text-model", {"text_model": "evil"}),
        ("GET", "/api/settings/openai-oauth/status", None),
        ("GET", "/api/settings/openai-oauth/authorize", None),
        ("POST", "/api/settings/openai-oauth/disconnect", None),
        ("GET", "/api/settings/openai-oauth/models", None),
        ("POST", "/api/settings/openai-oauth/manual-callback", {"callback_url": "http://localhost:1455/auth/callback?code=x&state=y"}),
    ]
    for method, path, payload in blocked_requests:
        resp = teacher.open(path, method=method, json=payload)
        assert resp.status_code == 401, f"{method} {path} expected 401, got {resp.status_code}: {resp.get_json()}"
        assert resp.get_json()["error"]["code"] == "ADMIN_UNAUTHORIZED"

    # Global settings remain intact after teacher attempts
    verify_admin = admin.get("/api/settings")
    assert verify_admin.status_code == 200
    data = verify_admin.get_json()["data"]
    assert data["api_base_url"] == "https://admin.example.com/v1"
    assert data["text_model"] == "gpt-admin-model"
    assert data["api_key_length"] == len("sk-admin-secret-key-1234567890")

    # Teacher-scoped elevenlabs-voices endpoint returns 400 when disabled by admin (never 401/500 or key leak)
    el_resp = teacher.get("/api/auth/elevenlabs-voices")
    assert el_resp.status_code == 400
    assert el_resp.get_json()["error"]["code"] == "ELEVENLABS_DISABLED"


def test_default_daily_ppt_limit_is_3_and_includes_contact_prompt(platform_app):
    admin = platform_app.test_client()
    teacher = platform_app.test_client()

    _login_admin(admin)

    # Fresh platform defaults to 3 PPTs per teacher per day
    ps_data = admin.get("/api/admin/platform-settings").get_json()["data"]
    assert ps_data["default_daily_project_limit"] == 3

    # Register approved teacher
    reg = _register_teacher(teacher, "13500135001", "赵老师", "育才中学")
    assert reg.status_code == 201
    quota_before = reg.get_json()["data"]["quota"]
    assert quota_before["daily_project_limit"] == 3
    assert quota_before["today_projects"] == 0

    # Teacher creates 3 PPTs successfully
    for idx in range(3):
        resp = teacher.post("/api/projects", json={"creation_type": "blank"})
        assert resp.status_code == 201, f"Project #{idx + 1} failed: {resp.get_json()}"

    # 4th PPT is blocked with 429 QUOTA_EXCEEDED and asks teacher to contact us
    blocked = teacher.post("/api/projects", json={"creation_type": "blank"})
    assert blocked.status_code == 429
    err = blocked.get_json()["error"]
    assert err["code"] == "QUOTA_EXCEEDED"
    assert "超出每日限额" in err["message"]
    assert "3 份" in err["message"]
    assert "请与我们联系" in err["message"]
    assert err["action_type"] == "project_create"
    assert err["quota"]["today_projects"] == 3
    assert err["quota"]["daily_project_limit"] == 3

    # Once admin configures contact_info, 429 prompt & structured payload include it
    upd = admin.put(
        "/api/admin/platform-settings",
        json={"contact_info": "微信：lxx_support"},
    )
    assert upd.status_code == 200

    blocked_with_contact = teacher.post("/api/projects", json={"creation_type": "blank"})
    assert blocked_with_contact.status_code == 429
    err2 = blocked_with_contact.get_json()["error"]
    assert "请与我们联系" in err2["message"]
    assert "微信：lxx_support" in err2["message"]
    assert err2["contact_info"] == "微信：lxx_support"

    # PPT renovation endpoint enforces the same 3-per-day quota
    renovation_blocked = teacher.post(
        "/api/projects/renovation",
        data={"file": (io.BytesIO(b"%PDF-1.4\n"), "lesson.pdf")},
        content_type="multipart/form-data",
    )
    assert renovation_blocked.status_code == 429
    assert renovation_blocked.get_json()["error"]["code"] == "QUOTA_EXCEEDED"
    assert "请与我们联系" in renovation_blocked.get_json()["error"]["message"]


def test_export_settings_are_admin_only_and_apply_to_all_teachers(platform_app, monkeypatch):
    import json
    from models import ExportRun, Page

    admin = platform_app.test_client()
    t1 = platform_app.test_client()
    t2 = platform_app.test_client()

    _login_admin(admin)
    assert _register_teacher(t1, "13400134001", "王老师", "实验一中").status_code == 201
    assert _register_teacher(t2, "13400134002", "李老师", "实验二中").status_code == 201

    # Default global export settings
    defaults = admin.get("/api/admin/platform-settings").get_json()["data"]
    assert defaults["export_extractor_method"] == "hybrid"
    assert defaults["export_inpaint_method"] == "hybrid"
    assert defaults["enable_icon_subject_extraction"] is True
    assert defaults["export_allow_partial"] is False

    # Each teacher creates a project with a generated slide image
    p1_id = t1.post("/api/projects", json={"creation_type": "blank"}).get_json()["data"]["project_id"]
    p2_id = t2.post("/api/projects", json={"creation_type": "blank"}).get_json()["data"]["project_id"]
    with platform_app.app_context():
        for pid in (p1_id, p2_id):
            folder = Path(platform_app.config["UPLOAD_FOLDER"]) / pid / "pages"
            folder.mkdir(parents=True, exist_ok=True)
            img_path = folder / "0.png"
            Image.new("RGB", (320, 180), color=(240, 235, 225)).save(img_path)
            db.session.add(
                Page(
                    project_id=pid,
                    order_index=0,
                    generated_image_path=f"{pid}/pages/0.png",
                )
            )
            # Even if legacy project columns contain divergent values, global admin settings must win
            proj = db.session.get(Project, pid)
            proj.export_extractor_method = "hybrid"
            proj.export_inpaint_method = "generative"
            proj.enable_icon_subject_extraction = True
            proj.export_allow_partial = False
        db.session.commit()

    # Teachers cannot access or mutate global platform-settings or send export settings via PUT /api/projects/<id>
    assert t1.get("/api/admin/platform-settings").status_code == 401
    assert t1.put("/api/admin/platform-settings", json={"export_inpaint_method": "baidu"}).status_code == 401
    for field, val in (
        ("export_extractor_method", "mineru"),
        ("export_inpaint_method", "baidu"),
        ("enable_icon_subject_extraction", False),
        ("export_allow_partial", True),
    ):
        resp = t1.put(f"/api/projects/{p1_id}", json={field: val})
        assert resp.status_code == 403, f"Teacher updating {field} expected 403, got {resp.status_code}"
        assert resp.get_json()["error"]["code"] == "ADMIN_FORBIDDEN"

    # Teachers CAN still update normal project-level settings
    ok_proj_upd = t1.put(
        f"/api/projects/{p1_id}",
        json={"extra_requirements": "字号放大适配教室投影", "template_style": "简约板书风"},
    )
    assert ok_proj_upd.status_code == 200

    # Admin validation rejects invalid export setting values
    assert admin.put("/api/admin/platform-settings", json={"export_extractor_method": "invalid"}).status_code == 400
    assert admin.put("/api/admin/platform-settings", json={"export_inpaint_method": "invalid"}).status_code == 400

    # Admin updates global export settings in SQL
    upd = admin.put(
        "/api/admin/platform-settings",
        json={
            "export_extractor_method": "mineru",
            "export_inpaint_method": "baidu",
            "enable_icon_subject_extraction": False,
            "export_allow_partial": True,
        },
    )
    assert upd.status_code == 200
    upd_data = upd.get_json()["data"]
    assert upd_data["export_extractor_method"] == "mineru"
    assert upd_data["export_inpaint_method"] == "baidu"
    assert upd_data["enable_icon_subject_extraction"] is False
    assert upd_data["export_allow_partial"] is True

    # Both teachers immediately see and use admin's global export settings when exporting
    dispatched = []
    monkeypatch.setattr(
        "services.task_manager.task_manager.submit_task",
        lambda task_id, *_args, **_kwargs: dispatched.append(task_id),
    )

    for teacher_client, pid in ((t1, p1_id), (t2, p2_id)):
        proj_data = teacher_client.get(f"/api/projects/{pid}").get_json()["data"]
        assert proj_data["export_extractor_method"] == "mineru"
        assert proj_data["export_inpaint_method"] == "baidu"
        assert proj_data["enable_icon_subject_extraction"] is False
        assert proj_data["export_allow_partial"] is True

        full_resp = teacher_client.post(
            f"/api/projects/{pid}/export/editable-pptx",
            json={"export_mode": "full"},
        )
        assert full_resp.status_code == 200, full_resp.get_json()
        full_task_id = full_resp.get_json()["data"]["task_id"]

        simple_resp = teacher_client.post(
            f"/api/projects/{pid}/export/editable-pptx",
            json={"export_mode": "simple"},
        )
        assert simple_resp.status_code == 200, simple_resp.get_json()
        simple_task_id = simple_resp.get_json()["data"]["task_id"]

        with platform_app.app_context():
            full_opts = json.loads(db.session.get(ExportRun, full_task_id).request_json)["options"]
            assert full_opts["export_extractor_method"] == "mineru"
            assert full_opts["export_inpaint_method"] == "baidu"
            assert full_opts["enable_icon_subject_extraction"] is False
            assert full_opts["allow_partial"] is True

            simple_opts = json.loads(db.session.get(ExportRun, simple_task_id).request_json)["options"]
            assert simple_opts["export_extractor_method"] == "mineru"
            assert simple_opts["export_inpaint_method"] == "generative"
            assert simple_opts["enable_icon_subject_extraction"] is False
            assert simple_opts["allow_partial"] is True

    # Audit log captured the export settings update
    logs = admin.get("/api/admin/audit-logs").get_json()["data"]["logs"]
    export_audit = [
        l for l in logs
        if l["action"] == "update_platform_settings"
        and "export_extractor_method" in (l.get("detail") or {}).get("fields", [])
    ]
    assert len(export_audit) >= 1

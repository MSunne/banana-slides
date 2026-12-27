"""Unit & API tests for Qiniu Cloud direct upload, CDN URLs, prefix isolation & 14-day retention."""
import base64
import hashlib
import hmac
import io
import json
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest
from PIL import Image

BACKEND_DIR = Path(__file__).resolve().parents[2]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app import create_app
from models import (
    db,
    Material,
    Page,
    PageImageVersion,
    PlatformSettings,
    Project,
    ProjectExportArtifact,
    ReferenceFile,
    Teacher,
    TeacherUsageLog,
    UserTemplate,
)
from services.retention_cleanup_service import cleanup_expired_resources
from services.storage_service import (
    StorageConfig,
    StorageService,
    infer_qiniu_upload_url,
    to_qiniu_ref,
)


def _make_test_config(**overrides) -> StorageConfig:
    defaults = dict(
        provider="qiniu",
        endpoint="https://s3.cn-south-1.qiniucs.com",
        upload_url="https://upload-z2.qiniup.com",
        public_domain="https://edoss.sunne.xyz",
        use_https=True,
        access_key="test_ak_dummy",
        secret_key="test_sk_dummy",
        bucket="udk",
        prefix="lxx-ppt",
        bucket_access="public",
        retention_days=14,
    )
    defaults.update(overrides)
    return StorageConfig(**defaults)


@pytest.fixture()
def qiniu_app(tmp_path, monkeypatch):
    db_file = tmp_path / "qiniu_test.db"
    upload_dir = tmp_path / "uploads"
    upload_dir.mkdir(parents=True, exist_ok=True)

    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{db_file.as_posix()}")
    monkeypatch.setenv("UPLOAD_FOLDER", str(upload_dir))
    monkeypatch.setenv("ADMIN_USERNAME", "rootadmin")
    monkeypatch.setenv("ADMIN_PASSWORD", "AdminPass123!")
    monkeypatch.setenv("BANANA_SKIP_AUTO_MIGRATE", "1")
    monkeypatch.delenv("QINIU_ACCESS_KEY", raising=False)
    monkeypatch.delenv("QINIU_SECRET_KEY", raising=False)

    app = create_app()
    app.config["TESTING"] = True
    app.config["ENABLE_QINIU_IN_TESTS"] = True
    app.config["ENFORCE_AUTH"] = True
    app.config["UPLOAD_FOLDER"] = str(upload_dir)

    with app.app_context():
        db.create_all()
        ps = PlatformSettings.get_settings()
        ps.storage_provider = "qiniu"
        ps.qiniu_endpoint = "https://s3.cn-south-1.qiniucs.com"
        ps.qiniu_public_domain = "https://edoss.sunne.xyz"
        ps.qiniu_use_https = True
        ps.qiniu_access_key = "test_ak_dummy"
        ps.qiniu_secret_key = "test_sk_dummy"
        ps.qiniu_bucket = "udk"
        ps.qiniu_prefix = "lxx-ppt"
        ps.qiniu_bucket_access = "public"
        ps.file_retention_days = 14
        db.session.commit()
        from utils.auth import ensure_default_admin_exists
        ensure_default_admin_exists()

    yield app

    with app.app_context():
        db.session.remove()
        db.engine.dispose()


def _register_teacher(client, phone="13900001111"):
    res = client.post(
        "/api/auth/register",
        json={
            "phone": phone,
            "name": "李老师",
            "school": "第一中学",
            "stage": "高中",
            "subject": "数学",
            "avatar_url": "preset:warm-book",
            "password": "Password123!",
            "agreed_terms": True,
        },
    )
    assert res.status_code == 201, res.get_json()
    return res.get_json()["data"]["teacher"]


def _login_admin(client):
    res = client.post(
        "/api/admin/auth/login",
        json={"username": "rootadmin", "password": "AdminPass123!"},
    )
    assert res.status_code == 200, res.get_json()
    return res


def test_qiniu_upload_token_signing_and_ttl():
    svc = StorageService(config=_make_test_config())
    token = svc.create_upload_token(
        "lxx-ppt/projects/p1/pages/a.png",
        delete_after_days=14,
        max_size_bytes=20 * 1024 * 1024,
    )
    parts = token.split(":")
    assert len(parts) == 3
    ak, encoded_sign, encoded_policy = parts
    assert ak == "test_ak_dummy"

    expected_sign = base64.urlsafe_b64encode(
        hmac.new(b"test_sk_dummy", encoded_policy.encode("ascii"), hashlib.sha1).digest()
    ).decode("ascii")
    assert encoded_sign == expected_sign

    policy = json.loads(base64.urlsafe_b64decode(encoded_policy).decode("utf-8"))
    assert policy["scope"] == "udk:lxx-ppt/projects/p1/pages/a.png"
    assert policy["deleteAfterDays"] == 14
    assert policy["fsizeLimit"] == 20 * 1024 * 1024

    # Permanent asset (avatar / brand logo) omits deleteAfterDays
    perm_token = svc.create_upload_token("lxx-ppt/avatars/a.png", delete_after_days=None)
    perm_policy = json.loads(base64.urlsafe_b64decode(perm_token.split(":")[2]).decode("utf-8"))
    assert "deleteAfterDays" not in perm_policy


def test_prefix_isolation_guards_other_projects_in_shared_bucket():
    svc = StorageService(config=_make_test_config())
    assert svc.validate_key_prefix("lxx-ppt/materials/abc.png") == "lxx-ppt/materials/abc.png"
    assert svc.validate_key_prefix("qiniu://lxx-ppt/projects/p1/template/t.png", "projects/p1/template") == (
        "lxx-ppt/projects/p1/template/t.png"
    )

    with pytest.raises(ValueError):
        svc.validate_key_prefix("xinghuo/secret/file.png")
    with pytest.raises(ValueError):
        svc.validate_key_prefix("lxx-ppt/../xinghuo/file.png")
    with pytest.raises(ValueError):
        svc.validate_key_prefix("lxx-ppt/projects/p2/template/t.png", "projects/p1/template")

    # delete_keys MUST refuse keys outside lxx-ppt/
    with patch("services.storage_service.requests.post") as mock_post:
        mock_resp = MagicMock(status_code=200)
        mock_resp.json.return_value = [{"code": 200}]
        mock_post.return_value = mock_resp

        deleted = svc.delete_keys([
            "qiniu://xinghuo/keep_me.png",
            "qiniu://lxx-ppt/projects/p1/pages/old.png",
        ])
        assert deleted == 1
        assert mock_post.call_count == 1
        from urllib.parse import unquote
        sent_body = unquote(mock_post.call_args.kwargs["data"])
        assert "xinghuo" not in sent_body
        encoded_entry = base64.urlsafe_b64encode(
            b"udk:lxx-ppt/projects/p1/pages/old.png"
        ).decode("ascii")
        assert encoded_entry in sent_body


def test_cdn_urls_imageview2_attname_and_private_signature():
    pub_svc = StorageService(config=_make_test_config(bucket_access="public"))
    thumb_url = pub_svc.build_public_url(
        "qiniu://lxx-ppt/projects/p1/pages/slide.png",
        thumbnail_width=1920,
        image_format="jpg",
        quality=85,
    )
    assert thumb_url == (
        "https://edoss.sunne.xyz/lxx-ppt/projects/p1/pages/slide.png"
        "?imageView2/2/w/1920/format/jpg/q/85"
    )

    dl_url = pub_svc.build_public_url(
        "qiniu://lxx-ppt/projects/p1/exports/out.pptx",
        attachment_filename="牛顿第二定律.pptx",
    )
    assert dl_url.startswith("https://edoss.sunne.xyz/lxx-ppt/projects/p1/exports/out.pptx?attname=")
    assert "%E7%89%9B%E9%A1%BF" in dl_url

    priv_svc = StorageService(config=_make_test_config(bucket_access="private"))
    signed = priv_svc.build_public_url("qiniu://lxx-ppt/projects/p1/pages/slide.png")
    assert "?e=" in signed and "&token=test_ak_dummy:" in signed
    assert infer_qiniu_upload_url("https://s3.cn-south-1.qiniucs.com") == "https://upload-z2.qiniup.com"


def test_presign_and_direct_upload_registrations(qiniu_app):
    client = qiniu_app.test_client()

    # Bootstrap exposes retention days & direct_upload_enabled
    boot = client.get("/api/public/bootstrap").get_json()["data"]
    assert boot["file_retention_days"] == 14
    assert boot["direct_upload_enabled"] is True

    # Unauthenticated request rejected for teacher purposes
    unauth = client.post(
        "/api/storage/presign-upload",
        json={"purpose": "reference_file", "filename": "lesson.pdf", "file_size": 1024},
    )
    assert unauth.status_code == 401

    # Avatar presign allowed even before login (for registration flow) and permanent (TTL=0)
    av_res = client.post(
        "/api/storage/presign-upload",
        json={"purpose": "avatar", "filename": "me.png", "file_size": 1024},
    )
    assert av_res.status_code == 200
    av_ticket = av_res.get_json()["data"]
    assert av_ticket["direct_upload"] is True
    assert av_ticket["upload_url"] == "https://upload-z2.qiniup.com"
    assert av_ticket["delete_after_days"] == 0
    assert av_ticket["key"].startswith("lxx-ppt/avatars/")

    # Register & login teacher
    _register_teacher(client)

    # Create a project -> exposes retention_days & expires_at
    proj_res = client.post("/api/projects", json={"creation_type": "idea", "idea_prompt": "牛顿第二定律"})
    assert proj_res.status_code == 201
    proj_data = proj_res.get_json()["data"]
    project_id = proj_data["project_id"]
    assert proj_data["retention_days"] == 14
    assert proj_data["expires_at"] is not None

    # Presign & register reference file (zero server upload bytes)
    rf_ticket = client.post(
        "/api/storage/presign-upload",
        json={
            "purpose": "reference_file",
            "filename": "教案.pdf",
            "file_size": 4096,
            "project_id": project_id,
        },
    ).get_json()["data"]
    assert rf_ticket["delete_after_days"] == 14
    assert rf_ticket["key"].startswith(f"lxx-ppt/projects/{project_id}/reference-files/")

    rf_reg = client.post(
        "/api/reference-files/upload",
        json={
            "storage_key": rf_ticket["key"],
            "filename": "教案.pdf",
            "file_size": 4096,
            "project_id": project_id,
        },
    )
    assert rf_reg.status_code == 200
    rf_id = rf_reg.get_json()["data"]["file"]["id"]
    with qiniu_app.app_context():
        rf_row = db.session.get(ReferenceFile, rf_id)
        assert rf_row.file_path == to_qiniu_ref(rf_ticket["key"])

    # Presign & register material
    mat_ticket = client.post(
        "/api/storage/presign-upload",
        json={"purpose": "material", "filename": "diagram.png", "file_size": 2048, "project_id": project_id},
    ).get_json()["data"]
    mat_reg = client.post(
        f"/api/projects/{project_id}/materials/upload",
        json={"storage_key": mat_ticket["key"], "filename": "diagram.png", "project_id": project_id},
    )
    assert mat_reg.status_code == 201
    assert mat_reg.get_json()["data"]["url"].startswith("https://edoss.sunne.xyz/lxx-ppt/")

    # Presign & register project template
    tpl_ticket = client.post(
        "/api/storage/presign-upload",
        json={"purpose": "project_template", "filename": "bg.png", "file_size": 2048, "project_id": project_id},
    ).get_json()["data"]
    tpl_reg = client.post(
        f"/api/projects/{project_id}/template",
        json={"storage_key": tpl_ticket["key"]},
    )
    assert tpl_reg.status_code == 200
    assert tpl_reg.get_json()["data"]["template_image_url"].startswith("https://edoss.sunne.xyz/lxx-ppt/")

    # Presign & register user template
    ut_ticket = client.post(
        "/api/storage/presign-upload",
        json={"purpose": "user_template", "filename": "my_tpl.png", "file_size": 2048},
    ).get_json()["data"]
    ut_reg = client.post(
        "/api/user-templates",
        json={"storage_key": ut_ticket["key"], "name": "物理板书风格", "file_size": 2048},
    )
    assert ut_reg.status_code == 200
    ut_data = ut_reg.get_json()["data"]
    assert ut_data["template_image_url"].startswith("https://edoss.sunne.xyz/lxx-ppt/")
    assert "imageView2/2/w/600" in ut_data["thumb_url"]

    # Reject cross-prefix registration attempt
    bad_reg = client.post(
        f"/api/projects/{project_id}/template",
        json={"storage_key": "xinghuo/hijack.png"},
    )
    assert bad_reg.status_code == 400


def test_export_publishes_to_qiniu_and_cleans_local_disk(qiniu_app):
    client = qiniu_app.test_client()
    _register_teacher(client)
    proj_id = client.post("/api/projects", json={"creation_type": "idea", "idea_prompt": "光现象"}).get_json()["data"]["project_id"]

    # Create a real local slide image to export
    upload_dir = Path(qiniu_app.config["UPLOAD_FOLDER"])
    slide_dir = upload_dir / proj_id / "pages"
    slide_dir.mkdir(parents=True, exist_ok=True)
    slide_path = slide_dir / "p1.png"
    Image.new("RGB", (320, 180), color=(240, 120, 60)).save(slide_path)

    with qiniu_app.app_context():
        page = Page(
            project_id=proj_id,
            order_index=0,
            status="COMPLETED",
            generated_image_path=f"{proj_id}/pages/p1.png",
        )
        db.session.add(page)
        db.session.commit()

    uploaded_keys = []

    def fake_upload_file(self, key, local_path, **kwargs):
        assert Path(local_path).is_file()
        assert Path(local_path).stat().st_size > 0
        uploaded_keys.append(key)
        return to_qiniu_ref(key)

    with patch.object(StorageService, "upload_file", fake_upload_file):
        exp_res = client.get(f"/api/projects/{proj_id}/export/pptx")
        assert exp_res.status_code == 200, exp_res.get_json()
        exp_data = exp_res.get_json()["data"]
        assert exp_data["download_url"].startswith("https://edoss.sunne.xyz/lxx-ppt/")
        assert "attname=" in exp_data["download_url"]
        assert len(uploaded_keys) == 1

    # No persistent local exports directory left behind
    assert not (upload_dir / proj_id / "exports").exists()

    # list_exports returns DB-tracked cloud artifact with expires_at
    list_res = client.get(f"/api/projects/{proj_id}/exports")
    assert list_res.status_code == 200
    files = list_res.get_json()["data"]["files"]
    assert len(files) == 1
    assert files[0]["storage_provider"] == "qiniu"
    assert files[0]["expires_at"] is not None

    # delete_export deletes cloud key and DB record
    with patch.object(StorageService, "delete_ref", return_value=True) as mock_del:
        del_res = client.delete(f"/api/projects/{proj_id}/exports/{files[0]['filename']}")
        assert del_res.status_code == 200
        assert mock_del.call_count == 1
    assert client.get(f"/api/projects/{proj_id}/exports").get_json()["data"]["files"] == []


def test_retention_cleanup_deletes_expired_only_and_preserves_teacher_and_logs(qiniu_app):
    client = qiniu_app.test_client()
    teacher_data = _register_teacher(client, phone="13900002222")
    teacher_id = teacher_data["id"]

    old_ts = datetime.now(timezone.utc).replace(tzinfo=None) - timedelta(days=16)
    fresh_ts = datetime.now(timezone.utc).replace(tzinfo=None) - timedelta(days=2)

    with qiniu_app.app_context():
        old_proj = Project(
            teacher_id=teacher_id,
            idea_prompt="过期课件",
            template_image_path="qiniu://lxx-ppt/projects/old/template/t.png",
            created_at=old_ts,
            updated_at=old_ts,
        )
        fresh_proj = Project(
            teacher_id=teacher_id,
            idea_prompt="近期课件",
            template_image_path="qiniu://lxx-ppt/projects/fresh/template/t.png",
            created_at=fresh_ts,
            updated_at=fresh_ts,
        )
        db.session.add_all([old_proj, fresh_proj])
        db.session.flush()

        old_page = Page(
            project_id=old_proj.id,
            order_index=0,
            status="COMPLETED",
            generated_image_path="qiniu://lxx-ppt/projects/old/pages/p1.png",
        )
        db.session.add(old_page)
        db.session.flush()
        db.session.add(
            PageImageVersion(
                page_id=old_page.id,
                image_path="qiniu://lxx-ppt/projects/old/pages/p1_v1.png",
                version_number=1,
                is_current=True,
            )
        )
        db.session.add(
            ProjectExportArtifact(
                project_id=old_proj.id,
                teacher_id=teacher_id,
                file_type="pptx",
                filename="old.pptx",
                storage_provider="qiniu",
                storage_key="qiniu://lxx-ppt/projects/old/exports/old.pptx",
                file_size=1234,
                created_at=old_ts,
                expires_at=old_ts + timedelta(days=14),
            )
        )
        db.session.add(
            Material(
                teacher_id=teacher_id,
                project_id=None,
                filename="old_mat.png",
                relative_path="qiniu://lxx-ppt/materials/old_mat.png",
                url="https://edoss.sunne.xyz/lxx-ppt/materials/old_mat.png",
                created_at=old_ts,
                updated_at=old_ts,
            )
        )
        db.session.add(
            UserTemplate(
                teacher_id=teacher_id,
                name="旧模板",
                file_path="qiniu://lxx-ppt/user-templates/old_tpl.png",
                created_at=old_ts,
                updated_at=old_ts,
            )
        )
        db.session.add(
            ReferenceFile(
                teacher_id=teacher_id,
                project_id=None,
                filename="old_ref.pdf",
                file_path="qiniu://lxx-ppt/reference-files/old_ref.pdf",
                file_size=100,
                file_type="pdf",
                created_at=old_ts,
                updated_at=old_ts,
            )
        )
        db.session.add(
            TeacherUsageLog(
                teacher_id=teacher_id,
                usage_date="2026-12-01",
                action_type="project_create",
                count=1,
                project_id=old_proj.id,
                created_at=old_ts,
            )
        )
        db.session.commit()
        old_proj_id = old_proj.id
        fresh_proj_id = fresh_proj.id

    deleted_batches = []

    def fake_delete_keys(self, refs):
        batch = list(refs)
        deleted_batches.extend(batch)
        return len(batch)

    with patch.object(StorageService, "delete_keys", fake_delete_keys):
        summary = cleanup_expired_resources(qiniu_app)

    assert summary["deleted_projects"] == 1
    assert summary["deleted_materials"] == 1
    assert summary["deleted_user_templates"] == 1
    assert summary["deleted_reference_files"] == 1
    assert any("projects/old/pages/p1.png" in k for k in deleted_batches)
    assert any("projects/old/exports/old.pptx" in k for k in deleted_batches)
    assert not any("projects/fresh/" in k for k in deleted_batches)

    with qiniu_app.app_context():
        assert db.session.get(Project, old_proj_id) is None
        assert db.session.get(Project, fresh_proj_id) is not None
        # Teacher account & historical usage logs are preserved
        assert db.session.get(Teacher, teacher_id) is not None
        assert TeacherUsageLog.query.filter_by(teacher_id=teacher_id).count() == 1

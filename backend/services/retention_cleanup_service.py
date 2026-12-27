"""14-day automatic retention cleanup service for projects, exports, materials & Qiniu objects.

Qiniu PutPolicy ``deleteAfterDays`` handles physical expiry at the object level without
affecting other prefixes in the same bucket (e.g. ``xinghuo/``). This companion service
cleans expired SQL rows and proactively removes any remaining Qiniu objects or local
temp files belonging to expired projects so teachers never see broken/dead slides.
"""
from __future__ import annotations

import logging
import shutil
import threading
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import List

from filelock import FileLock, Timeout

from models import (
    Material,
    Page,
    PageImageVersion,
    Project,
    ProjectExportArtifact,
    ProjectTemplateAsset,
    ReferenceFile,
    UserTemplate,
    db,
)
from services.storage_service import get_storage_service

logger = logging.getLogger(__name__)

_cleanup_thread_lock = threading.Lock()
_cleanup_thread_started = False


def _utcnow_naive() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def collect_project_storage_refs(project: Project) -> List[str]:
    """Gather all storage references (Qiniu or local) associated with a project."""
    refs: List[str] = []
    if project.template_image_path:
        refs.append(project.template_image_path)

    for page in project.pages:
        if page.generated_image_path:
            refs.append(page.generated_image_path)
        if page.cached_image_path:
            refs.append(page.cached_image_path)
        for ver in page.image_versions.all():
            if ver.image_path:
                refs.append(ver.image_path)

    for mat in project.materials:
        if mat.relative_path:
            refs.append(mat.relative_path)

    for asset in project.template_assets:
        if asset.image_path:
            refs.append(asset.image_path)
        if asset.thumb_path:
            refs.append(asset.thumb_path)

    for ref_file in ReferenceFile.query.filter_by(project_id=project.id).all():
        if ref_file.file_path:
            refs.append(ref_file.file_path)

    for artifact in ProjectExportArtifact.query.filter_by(project_id=project.id).all():
        if artifact.storage_key:
            refs.append(artifact.storage_key)

    return refs


def cleanup_expired_resources(app=None, *, force: bool = False) -> dict:
    """Delete projects, export artifacts, orphan materials, reference files & user templates older than retention_days.

    Preserves Teacher accounts, TeacherUsageLog, InviteCode, and AdminAuditLog.
    """
    from flask import current_app, has_app_context

    target_app = app or (current_app._get_current_object() if has_app_context() else None)
    if target_app is None:
        return {"skipped": True, "reason": "no_app_context"}

    with target_app.app_context():
        upload_root = Path(target_app.config["UPLOAD_FOLDER"])
        upload_root.mkdir(parents=True, exist_ok=True)
        lock_file = upload_root / ".retention-cleanup.lock"

        lock = FileLock(str(lock_file))
        try:
            lock.acquire(timeout=0 if not force else 5)
        except Timeout:
            return {"skipped": True, "reason": "busy"}

        try:
            storage = get_storage_service(str(upload_root))
            retention_days = max(1, int(storage.retention_days))
            now = _utcnow_naive()
            cutoff = now - timedelta(days=retention_days)

            keys_to_delete: List[str] = []
            stats = {
                "retention_days": retention_days,
                "cutoff": cutoff.isoformat() + "Z",
                "deleted_projects": 0,
                "deleted_artifacts": 0,
                "deleted_reference_files": 0,
                "deleted_materials": 0,
                "deleted_user_templates": 0,
                "deleted_qiniu_objects": 0,
            }

            # 1. Expired projects (created_at < cutoff)
            expired_projects = Project.query.filter(Project.created_at < cutoff).all()
            for proj in expired_projects:
                keys_to_delete.extend(collect_project_storage_refs(proj))
                # Delete project reference files & export artifacts explicitly
                ReferenceFile.query.filter_by(project_id=proj.id).delete(synchronize_session=False)
                ProjectExportArtifact.query.filter_by(project_id=proj.id).delete(synchronize_session=False)
                local_proj_dir = upload_root / proj.id
                if local_proj_dir.exists() and local_proj_dir.is_dir():
                    shutil.rmtree(local_proj_dir, ignore_errors=True)
                db.session.delete(proj)
                stats["deleted_projects"] += 1

            # 2. Expired export artifacts (on still-active projects, if artifact itself expired)
            expired_artifacts = ProjectExportArtifact.query.filter(
                (ProjectExportArtifact.expires_at < now) | (ProjectExportArtifact.created_at < cutoff)
            ).all()
            for art in expired_artifacts:
                if art.storage_key:
                    keys_to_delete.append(art.storage_key)
                if not str(art.storage_key).startswith("qiniu://"):
                    local_file = upload_root / art.project_id / "exports" / art.filename
                    local_file.unlink(missing_ok=True)
                db.session.delete(art)
                stats["deleted_artifacts"] += 1

            # 3. Expired global / orphan reference files
            expired_refs = ReferenceFile.query.filter(ReferenceFile.created_at < cutoff).all()
            for rf in expired_refs:
                if rf.file_path:
                    keys_to_delete.append(rf.file_path)
                    if not rf.file_path.startswith("qiniu://"):
                        (upload_root / rf.file_path).unlink(missing_ok=True)
                db.session.delete(rf)
                stats["deleted_reference_files"] += 1

            # 4. Expired global materials (project_id IS NULL)
            expired_mats = Material.query.filter(
                Material.project_id.is_(None),
                Material.created_at < cutoff,
            ).all()
            for mat in expired_mats:
                if mat.relative_path:
                    keys_to_delete.append(mat.relative_path)
                    if not mat.relative_path.startswith("qiniu://"):
                        (upload_root / mat.relative_path).unlink(missing_ok=True)
                db.session.delete(mat)
                stats["deleted_materials"] += 1

            # 5. Expired user templates
            expired_tpls = UserTemplate.query.filter(UserTemplate.created_at < cutoff).all()
            for tpl in expired_tpls:
                if tpl.file_path:
                    keys_to_delete.append(tpl.file_path)
                if tpl.thumb_path:
                    keys_to_delete.append(tpl.thumb_path)
                local_tpl_dir = upload_root / "user-templates" / tpl.id
                if local_tpl_dir.exists() and local_tpl_dir.is_dir():
                    shutil.rmtree(local_tpl_dir, ignore_errors=True)
                db.session.delete(tpl)
                stats["deleted_user_templates"] += 1

            db.session.commit()

            if keys_to_delete and storage.is_qiniu_enabled:
                stats["deleted_qiniu_objects"] = storage.delete_keys(keys_to_delete)

            if any(
                stats[k] > 0
                for k in (
                    "deleted_projects",
                    "deleted_artifacts",
                    "deleted_reference_files",
                    "deleted_materials",
                    "deleted_user_templates",
                )
            ):
                logger.info("14-day retention cleanup finished: %s", stats)
            return stats
        except Exception as exc:
            db.session.rollback()
            logger.warning("Retention cleanup failed: %s", exc)
            return {"error": str(exc)}
        finally:
            try:
                lock.release()
            except Exception:
                pass


def start_retention_cleanup_daemon(app, interval_seconds: int = 6 * 3600) -> None:
    """Start a lightweight background daemon that periodically sweeps expired >14-day items."""
    global _cleanup_thread_started
    with _cleanup_thread_lock:
        if _cleanup_thread_started:
            return
        _cleanup_thread_started = True

    def _loop():
        while True:
            time.sleep(max(300, int(interval_seconds)))
            try:
                cleanup_expired_resources(app, force=False)
            except Exception as exc:
                logger.debug("Scheduled retention cleanup error: %s", exc)

    t = threading.Thread(target=_loop, name="lxx-retention-cleanup", daemon=True)
    t.start()

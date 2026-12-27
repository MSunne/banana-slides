"""Exported artifact metadata model (cloud-first, 14-day retention tracking)."""
import uuid
from datetime import datetime, timedelta, timezone
from . import db


def _utcnow_naive():
    return datetime.now(timezone.utc).replace(tzinfo=None)


class ProjectExportArtifact(db.Model):
    """Metadata for exported PPTX / PDF / images / MP4 video files stored on Qiniu or local disk."""

    __tablename__ = "project_export_artifacts"

    id = db.Column(db.String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    project_id = db.Column(
        db.String(36),
        db.ForeignKey("projects.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    teacher_id = db.Column(db.String(36), db.ForeignKey("teachers.id"), nullable=True, index=True)
    task_id = db.Column(db.String(36), nullable=True, index=True)

    filename = db.Column(db.String(255), nullable=False)
    file_type = db.Column(db.String(32), nullable=False, default="other")  # pptx|pdf|images|video|other
    file_size = db.Column(db.Integer, nullable=False, default=0)

    storage_provider = db.Column(db.String(20), nullable=False, default="local")  # qiniu|local
    storage_key = db.Column(db.String(500), nullable=False)  # qiniu://<key> or relative path
    sha256 = db.Column(db.String(64), nullable=True)

    created_at = db.Column(db.DateTime, nullable=False, default=_utcnow_naive, index=True)
    expires_at = db.Column(db.DateTime, nullable=True, index=True)

    def to_dict(self) -> dict:
        from services.storage_service import get_storage_service

        storage = get_storage_service()
        download_url = storage.resolve_url(
            self.storage_key,
            fallback_local_url=f"/files/{self.project_id}/exports/{self.filename}",
            attachment_filename=self.filename,
        )
        created_iso = self.created_at.isoformat() + "Z" if self.created_at else None
        expires_dt = self.expires_at or (
            self.created_at + timedelta(days=storage.retention_days) if self.created_at else None
        )
        expires_iso = expires_dt.isoformat() + "Z" if expires_dt else None
        return {
            "id": self.id,
            "filename": self.filename,
            "type": self.file_type,
            "size": int(self.file_size or 0),
            "storage_provider": self.storage_provider,
            "modified_at": created_iso,
            "created_at": created_iso,
            "expires_at": expires_iso,
            "download_url": download_url,
        }

    def __repr__(self):
        return f"<ProjectExportArtifact {self.id}: {self.project_id}/{self.filename}>"

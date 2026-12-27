"""
User Template model - stores user-uploaded templates
"""
import uuid
from datetime import datetime
from . import db


class UserTemplate(db.Model):
    """
    User Template model - represents a user-uploaded template
    """
    __tablename__ = 'user_templates'

    id = db.Column(db.String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    teacher_id = db.Column(db.String(36), db.ForeignKey('teachers.id'), nullable=True, index=True)
    name = db.Column(db.String(200), nullable=True)  # Optional template name
    file_path = db.Column(db.String(500), nullable=False)
    thumb_path = db.Column(db.String(500), nullable=True)  # Thumbnail path for faster loading
    file_size = db.Column(db.Integer, nullable=True)  # File size in bytes
    created_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow, onupdate=datetime.utcnow)

    def to_dict(self):
        """Convert to dictionary"""
        from services.storage_service import get_storage_service, is_qiniu_ref

        storage = get_storage_service()
        if is_qiniu_ref(self.file_path):
            image_url = storage.resolve_url(self.file_path)
            thumb_url = storage.resolve_url(
                self.thumb_path or self.file_path,
                thumbnail_width=600,
                quality=80,
                image_format='jpg',
            )
        else:
            image_url = storage.resolve_url(
                self.file_path,
                fallback_local_url=f'/files/user-templates/{self.id}/{self.file_path.split("/")[-1]}',
            )
            thumb_url = (
                storage.resolve_url(
                    self.thumb_path,
                    fallback_local_url=f'/files/user-templates/{self.id}/{self.thumb_path.split("/")[-1]}',
                )
                if self.thumb_path
                else None
            )

        return {
            'template_id': self.id,
            'name': self.name,
            'template_image_url': image_url,
            'thumb_url': thumb_url,
            'created_at': self.created_at.isoformat() if self.created_at else None,
            'updated_at': self.updated_at.isoformat() if self.updated_at else None,
        }

    def __repr__(self):
        return f'<UserTemplate {self.id}: {self.name or "Unnamed"}>'


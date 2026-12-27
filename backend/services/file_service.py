"""
File Service - handles all file operations (Qiniu Cloud default + local fallback)
"""
import hashlib
import io
import logging
import os
import shutil
import tempfile
import time
import uuid
from pathlib import Path
from typing import Optional
from filelock import FileLock, Timeout
from flask import has_app_context
from werkzeug.utils import secure_filename
from PIL import Image
from models import Project, Task, db
from services.storage_service import (
    extract_qiniu_key,
    get_storage_service,
    is_http_url,
    is_qiniu_ref,
)


logger = logging.getLogger(__name__)

# Spec §4.3: retain original template PDFs for re-split, then age them out.
TEMPLATE_PDF_RETENTION_DAYS = 7
# Opportunistic sweeps (e.g. on upload-pdf) skip if a recent pass already ran.
_TEMPLATE_PDF_CLEANUP_MIN_INTERVAL_SECONDS = 3600
_last_template_pdf_cleanup_at = 0.0


def convert_image_to_rgb(image: Image.Image) -> Image.Image:
    """
    Convert image to RGB mode for JPEG compatibility.
    Handles RGBA, LA, P (palette) and other modes by compositing onto white background.

    Args:
        image: PIL Image object

    Returns:
        PIL Image in RGB mode
    """
    if image.mode in ('RGBA', 'LA', 'P'):
        # Create white background for transparent images
        background = Image.new('RGB', image.size, (255, 255, 255))

        # Convert palette mode to RGBA to handle transparency
        if image.mode == 'P':
            image = image.convert('RGBA')

        # Paste image onto white background using alpha channel as mask
        # For RGBA and LA modes, the last channel is the alpha/transparency channel
        if image.mode in ('RGBA', 'LA'):
            background.paste(image, mask=image.split()[-1])
        else:
            # This shouldn't happen after P->RGBA conversion, but handle just in case
            background.paste(image)

        return background
    elif image.mode != 'RGB':
        return image.convert('RGB')
    return image


def resize_image_for_thumbnail(image: Image.Image, max_width: int = 1920) -> Image.Image:
    """
    Resize image for thumbnail if it exceeds max width.
    Maintains aspect ratio.
    
    Args:
        image: PIL Image object
        max_width: Maximum width in pixels (default 1920)
        
    Returns:
        Resized PIL Image (or original if already smaller)
    """
    if image.width > max_width:
        ratio = max_width / image.width
        new_height = int(image.height * ratio)
        return image.resize((max_width, new_height), Image.Resampling.LANCZOS)
    return image


class FileService:
    """Service for file management"""
    
    def __init__(self, upload_folder: str):
        """Initialize file service"""
        self.upload_folder = Path(upload_folder)
        self.upload_folder.mkdir(exist_ok=True, parents=True)

    def _storage(self):
        return get_storage_service(str(self.upload_folder))

    @staticmethod
    def _encode_pil_image(image: Image.Image, image_format: str = 'PNG') -> tuple[bytes, str, str]:
        fmt = (image_format or 'PNG').upper()
        if fmt == 'JPG':
            fmt = 'JPEG'
        buf = io.BytesIO()
        target = convert_image_to_rgb(image) if fmt == 'JPEG' else image
        save_kwargs = {'quality': 90, 'optimize': True} if fmt == 'JPEG' else {}
        target.save(buf, format=fmt, **save_kwargs)
        ext = 'jpg' if fmt == 'JPEG' else fmt.lower()
        mime = f'image/{"jpeg" if fmt == "JPEG" else ext}'
        return buf.getvalue(), ext, mime

    @staticmethod
    def _materialize_remote_to_cache(ref_or_url: str, storage) -> str:
        """Download a Qiniu/HTTP ref into a bounded temp cache dir for legacy callers."""
        cache_dir = Path(tempfile.gettempdir()) / "lxx_remote_cache"
        cache_dir.mkdir(parents=True, exist_ok=True)
        key = extract_qiniu_key(ref_or_url) or ref_or_url.split("?")[0]
        ext = Path(key).suffix or ".bin"
        digest = hashlib.sha1(ref_or_url.encode("utf-8")).hexdigest()[:24]
        dest = cache_dir / f"{digest}{ext}"
        if not dest.is_file():
            tmp = cache_dir / f".{digest}.{uuid.uuid4().hex[:8]}.tmp"
            storage.download_to_path(ref_or_url, tmp)
            os.replace(tmp, dest)
        # Opportunistic trim if cache grows past 200 files
        try:
            entries = sorted(cache_dir.glob("*"), key=lambda p: p.stat().st_mtime)
            if len(entries) > 200:
                for old in entries[:-120]:
                    if old.is_file():
                        old.unlink(missing_ok=True)
        except Exception:
            pass
        return str(dest)
    
    def _get_project_dir(self, project_id: str) -> Path:
        """Get project directory"""
        project_dir = self.upload_folder / project_id
        project_dir.mkdir(exist_ok=True, parents=True)
        return project_dir
    
    def _get_template_dir(self, project_id: str) -> Path:
        """Get template directory for project"""
        template_dir = self._get_project_dir(project_id) / "template"
        template_dir.mkdir(exist_ok=True, parents=True)
        return template_dir
    
    def _get_pages_dir(self, project_id: str) -> Path:
        """Get pages directory for project"""
        pages_dir = self._get_project_dir(project_id) / "pages"
        pages_dir.mkdir(exist_ok=True, parents=True)
        return pages_dir

    def _get_exports_dir(self, project_id: str) -> Path:
        """Get exports directory for project (for generated PPT/PDF files)"""
        exports_dir = self._get_project_dir(project_id) / "exports"
        exports_dir.mkdir(exist_ok=True, parents=True)
        return exports_dir

    def _get_template_assets_dir(self, project_id: str) -> Path:
        """Get the per-project template asset library directory."""
        assets_dir = self._get_project_dir(project_id) / "template-assets"
        assets_dir.mkdir(exist_ok=True, parents=True)
        return assets_dir

    def _get_template_asset_dir(self, project_id: str, asset_id: str) -> Path:
        """Get the directory of a single template asset."""
        asset_dir = self._get_template_assets_dir(project_id) / asset_id
        asset_dir.mkdir(exist_ok=True, parents=True)
        return asset_dir

    def _get_template_pdf_dir(self, project_id: str) -> Path:
        """Get the directory for template PDF uploads + per-task page renders."""
        pdf_dir = self._get_project_dir(project_id) / "template-pdf"
        pdf_dir.mkdir(exist_ok=True, parents=True)
        return pdf_dir

    def _get_materials_dir(self, project_id: str) -> Path:
        """Get materials directory for project (for standalone generated assets)"""
        materials_dir = self._get_project_dir(project_id) / "materials"
        materials_dir.mkdir(exist_ok=True, parents=True)
        return materials_dir

    def get_materials_dir(self, project_id: str) -> Path:
        """Get materials directory for project."""
        return self._get_materials_dir(project_id)

    def _save_validated_image_upload(self, file, destination: Path) -> None:
        """
        Save an uploaded image only after Pillow confirms the file contents.

        The upload is first written to a sibling temp file so an invalid upload
        cannot replace an existing valid template.
        """
        tmp_path = destination.with_name(f".{destination.name}.{uuid.uuid4().hex}.tmp")
        try:
            file.save(str(tmp_path))
            with Image.open(str(tmp_path)) as image:
                image.verify()
            os.replace(tmp_path, destination)
        except Exception as exc:
            try:
                tmp_path.unlink(missing_ok=True)
            except Exception:
                pass
            raise ValueError("Invalid image file. Please upload a valid PNG, JPG, GIF, or WEBP image.") from exc
    
    def save_template_image(self, file, project_id: str) -> str:
        """
        Save template image file (Qiniu Cloud when enabled, else local disk).
        """
        original_filename = secure_filename(file.filename or '')
        ext = original_filename.rsplit('.', 1)[1].lower() if '.' in original_filename else 'png'
        storage = self._storage()

        if storage.is_qiniu_enabled:
            tmp_dir = Path(tempfile.mkdtemp(prefix='lxx_tpl_'))
            try:
                tmp_path = tmp_dir / f"template.{ext}"
                self._save_validated_image_upload(file, tmp_path)
                key = storage.build_project_key(project_id, 'template', f"template.{ext}")
                return storage.upload_file(key, tmp_path, filename=f"template.{ext}")
            finally:
                shutil.rmtree(tmp_dir, ignore_errors=True)

        template_dir = self._get_template_dir(project_id)
        filename = f"template.{ext}"
        filepath = template_dir / filename
        self._save_validated_image_upload(file, filepath)
        return filepath.relative_to(self.upload_folder).as_posix()
    
    def save_generated_image(self, image: Image.Image, project_id: str,
                           page_id: str, image_format: str = 'PNG',
                           version_number: int = None) -> str:
        """
        Save generated image with version support (uploads directly to Qiniu when enabled).
        """
        storage = self._storage()
        ext = image_format.lower()
        if version_number is not None:
            filename = f"{page_id}_v{version_number}.{ext}"
        else:
            timestamp = int(time.time() * 1000)
            filename = f"{page_id}_{timestamp}.{ext}"

        if storage.is_qiniu_enabled:
            data, encoded_ext, mime = self._encode_pil_image(image, image_format)
            cloud_filename = f"{page_id}_v{version_number}.{encoded_ext}" if version_number is not None else f"{page_id}_{int(time.time() * 1000)}.{encoded_ext}"
            key = storage.build_project_key(project_id, 'pages', cloud_filename)
            return storage.upload_bytes(key, data, filename=cloud_filename, content_type=mime)

        pages_dir = self._get_pages_dir(project_id)
        filepath = pages_dir / filename
        image.save(str(filepath))
        return filepath.relative_to(self.upload_folder).as_posix()

    def get_cached_image_path(self, project_id: str, page_id: str, version_number: int) -> str:
        """Generate the relative path for a cached thumbnail image."""
        filename = f"{page_id}_v{version_number}_thumb.jpg"
        return f"{project_id}/pages/{filename}"

    def save_cached_image(self, image: Image.Image, project_id: str,
                         page_id: str, version_number: int,
                         quality: int = 85, max_width: int = 1920) -> Optional[str]:
        """
        Save compressed JPG thumbnail for faster frontend loading.
        In Qiniu mode returns None because Qiniu CDN generates thumbnails on the fly via imageView2.
        """
        if self._storage().is_qiniu_enabled:
            return None

        pages_dir = self._get_pages_dir(project_id)
        relative_path = self.get_cached_image_path(project_id, page_id, version_number)
        filename = Path(relative_path).name
        filepath = pages_dir / filename

        image = resize_image_for_thumbnail(image, max_width)
        image = convert_image_to_rgb(image)
        image.save(str(filepath), 'JPEG', quality=quality, optimize=True)
        return relative_path

    def save_material_image(self, image: Image.Image, project_id: Optional[str],
                            image_format: str = 'PNG') -> str:
        """
        Save standalone generated material image (uploads directly to Qiniu when enabled).
        """
        storage = self._storage()
        if storage.is_qiniu_enabled:
            data, encoded_ext, mime = self._encode_pil_image(image, image_format)
            filename = f"material_{int(time.time() * 1000)}.{encoded_ext}"
            key = (
                storage.build_project_key(project_id, 'materials', filename)
                if project_id
                else storage.build_key('materials', f"{uuid.uuid4().hex[:8]}_{filename}")
            )
            return storage.upload_bytes(key, data, filename=filename, content_type=mime)

        if project_id is None:
            materials_dir = self.upload_folder / "materials"
            materials_dir.mkdir(exist_ok=True, parents=True)
        else:
            materials_dir = self._get_materials_dir(project_id)

        ext = image_format.lower()
        timestamp = int(time.time() * 1000)
        filename = f"material_{timestamp}.{ext}"
        filepath = materials_dir / filename
        image.save(str(filepath))
        return filepath.relative_to(self.upload_folder).as_posix()
    
    def delete_page_image_version(self, image_path: str) -> bool:
        """Delete a specific image version file and its cache."""
        if is_qiniu_ref(image_path):
            return self._storage().delete_ref(image_path)

        filepath = self.upload_folder / image_path.replace('\\', '/')
        deleted = False

        if filepath.exists() and filepath.is_file():
            filepath.unlink()
            deleted = True

        cache_filepath = filepath.parent / f"{filepath.stem}_thumb.jpg"
        if cache_filepath.exists() and cache_filepath.is_file():
            cache_filepath.unlink()

        return deleted
    
    def get_file_url(self, project_id: Optional[str], file_type: str, filename: str) -> str:
        """Generate file URL for frontend access."""
        if is_qiniu_ref(filename) or is_http_url(filename):
            return self._storage().resolve_url(filename)
        if project_id is None:
            return f"/files/materials/{filename}"
        return f"/files/{project_id}/{file_type}/{filename}"
    
    def get_absolute_path(self, relative_path: str) -> str:
        """Get absolute local file path (downloads Qiniu/HTTP refs into temp cache on demand)."""
        if is_qiniu_ref(relative_path) or is_http_url(relative_path):
            return self._materialize_remote_to_cache(relative_path, self._storage())
        result = (self.upload_folder / relative_path.replace('\\', '/')).resolve()
        if not str(result).startswith(str(self.upload_folder.resolve())):
            raise ValueError(f"Path traversal detected: {relative_path}")
        return str(result)
    
    def delete_template(self, project_id: str) -> bool:
        """
        Delete template for project
        
        Args:
            project_id: Project ID
        
        Returns:
            True if deleted successfully
        """
        template_dir = self._get_template_dir(project_id)
        
        # Delete all files in template directory
        for file in template_dir.iterdir():
            if file.is_file():
                file.unlink()
        
        return True
    
    def delete_page_image(self, project_id: str, page_id: str) -> bool:
        """
        Delete all page images (all versions and their caches)

        Args:
            project_id: Project ID
            page_id: Page ID

        Returns:
            True if deleted successfully
        """
        pages_dir = self._get_pages_dir(project_id)

        # Find and delete all page image files (all versions and caches)
        # Pattern matches: {page_id}_v1.png, {page_id}_v1_thumb.jpg, etc.
        for file in pages_dir.glob(f"{page_id}_*"):
            if file.is_file():
                file.unlink()

        return True
    
    def delete_project_files(self, project_id: str) -> bool:
        """
        Delete all files for a project
        
        Args:
            project_id: Project ID
        
        Returns:
            True if deleted successfully
        """
        import shutil
        project_dir = self._get_project_dir(project_id)
        
        if project_dir.exists():
            shutil.rmtree(project_dir)
        
        return True
    
    def file_exists(self, relative_path: str) -> bool:
        """Check if file exists"""
        if is_qiniu_ref(relative_path) or is_http_url(relative_path):
            return True
        filepath = self.upload_folder / relative_path.replace('\\', '/')
        return filepath.exists() and filepath.is_file()
    
    def get_template_path(self, project_id: str) -> Optional[str]:
        """Get readable local template file path for project."""
        db.session.expire_all()
        project = Project.query.get(project_id)
        if project and project.template_image_path:
            if is_qiniu_ref(project.template_image_path) or is_http_url(project.template_image_path):
                return self.get_absolute_path(project.template_image_path)
            template_path = self.upload_folder / project.template_image_path
            if template_path.exists() and template_path.is_file():
                return str(template_path)
        
        template_dir = self.upload_folder / project_id / "template"
        if template_dir.exists():
            template_files = [
                f for f in template_dir.iterdir() 
                if f.is_file() and f.stem == 'template'
            ]
            if template_files:
                latest_file = max(template_files, key=lambda f: f.stat().st_mtime)
                return str(latest_file)
        
        return None
    
    def _get_user_templates_dir(self) -> Path:
        """Get user templates directory"""
        templates_dir = self.upload_folder / "user-templates"
        templates_dir.mkdir(exist_ok=True, parents=True)
        return templates_dir
    
    def save_user_template(self, file, template_id: str) -> str:
        """Save user template image file (Qiniu Cloud when enabled)."""
        original_filename = secure_filename(file.filename or '')
        ext = original_filename.rsplit('.', 1)[1].lower() if '.' in original_filename else 'png'
        storage = self._storage()

        if storage.is_qiniu_enabled:
            tmp_dir = Path(tempfile.mkdtemp(prefix='lxx_utpl_'))
            try:
                tmp_path = tmp_dir / f"template.{ext}"
                self._save_validated_image_upload(file, tmp_path)
                key = storage.build_key('user-templates', template_id, f"template.{ext}")
                return storage.upload_file(key, tmp_path, filename=f"template.{ext}")
            finally:
                shutil.rmtree(tmp_dir, ignore_errors=True)

        templates_dir = self._get_user_templates_dir()
        template_dir = templates_dir / template_id
        template_dir.mkdir(exist_ok=True, parents=True)
        filename = f"template.{ext}"
        filepath = template_dir / filename
        self._save_validated_image_upload(file, filepath)
        return filepath.relative_to(self.upload_folder).as_posix()
    
    def delete_user_template(self, template_id: str) -> bool:
        """
        Delete user template

        Args:
            template_id: Template ID

        Returns:
            True if deleted successfully
        """
        import shutil
        templates_dir = self._get_user_templates_dir()
        template_dir = templates_dir / template_id

        if template_dir.exists():
            shutil.rmtree(template_dir)

        return True

    # ---------- Template assets (per-page template feature) ----------

    def _make_asset_thumbnail(self, src_image: Image.Image, dest: Path,
                              quality: int = 85, max_width: int = 480) -> None:
        """Resize + convert + save JPEG thumbnail for a template asset."""
        thumb = resize_image_for_thumbnail(src_image, max_width)
        thumb = convert_image_to_rgb(thumb)
        thumb.save(str(dest), 'JPEG', quality=quality, optimize=True)

    def save_template_asset(self, file, project_id: str, asset_id: str) -> tuple[str, str]:
        """Save a template asset upload: original (verified) + thumbnail (CDN imageView2 in Qiniu mode)."""
        original_filename = secure_filename(file.filename or '')
        ext = original_filename.rsplit('.', 1)[1].lower() if '.' in original_filename else 'png'
        if ext == 'jpeg':
            ext = 'jpg'
        storage = self._storage()

        if storage.is_qiniu_enabled:
            tmp_dir = Path(tempfile.mkdtemp(prefix='lxx_asset_'))
            try:
                tmp_path = tmp_dir / f"original.{ext}"
                self._save_validated_image_upload(file, tmp_path)
                key = storage.build_project_key(project_id, 'template-assets', f"{asset_id}.{ext}")
                ref = storage.upload_file(key, tmp_path, filename=f"{asset_id}.{ext}")
                return ref, ref
            finally:
                shutil.rmtree(tmp_dir, ignore_errors=True)

        asset_dir = self._get_template_asset_dir(project_id, asset_id)
        original_dest = asset_dir / f"original.{ext}"
        self._save_validated_image_upload(file, original_dest)

        thumb_dest = asset_dir / "thumb.jpg"
        with Image.open(str(original_dest)) as img:
            self._make_asset_thumbnail(img, thumb_dest)

        image_path = original_dest.relative_to(self.upload_folder).as_posix()
        thumb_path = thumb_dest.relative_to(self.upload_folder).as_posix()
        return image_path, thumb_path

    def save_template_asset_from_path(self, src_path: str, project_id: str,
                                      asset_id: str) -> tuple[str, str]:
        """Copy/upload an existing local image into template-assets (Qiniu Cloud when enabled)."""
        src = Path(src_path)
        if not src.exists() or not src.is_file():
            raise ValueError(f"Source image does not exist: {src_path}")

        ext = src.suffix.lstrip('.').lower() or 'png'
        if ext == 'jpeg':
            ext = 'jpg'
        storage = self._storage()

        if storage.is_qiniu_enabled:
            key = storage.build_project_key(project_id, 'template-assets', f"{asset_id}.{ext}")
            ref = storage.upload_file(key, src, filename=f"{asset_id}.{ext}")
            return ref, ref

        asset_dir = self._get_template_asset_dir(project_id, asset_id)
        original_dest = asset_dir / f"original.{ext}"
        shutil.copyfile(str(src), str(original_dest))

        thumb_dest = asset_dir / "thumb.jpg"
        with Image.open(str(original_dest)) as img:
            self._make_asset_thumbnail(img, thumb_dest)

        image_path = original_dest.relative_to(self.upload_folder).as_posix()
        thumb_path = thumb_dest.relative_to(self.upload_folder).as_posix()
        return image_path, thumb_path

    def delete_template_asset(self, project_id: str, asset_id: str) -> None:
        """Delete the template-assets/<asset_id>/ directory and all its files."""
        import shutil
        asset_dir = self._get_template_assets_dir(project_id) / asset_id
        if asset_dir.exists():
            shutil.rmtree(asset_dir)

    @staticmethod
    def _validate_template_pdf_id(source_pdf_id: str) -> str:
        """Reject path-like stems so PDF lookups stay inside template-pdf/."""
        value = (source_pdf_id or '').strip()
        if (
            not value
            or '/' in value
            or '\\' in value
            or value in ('.', '..')
            or '..' in value
        ):
            raise ValueError('Invalid source_pdf_id')
        return value

    def get_template_pdf_abs_path(self, project_id: str, source_pdf_id: str) -> Path:
        """Absolute path for a retained template PDF (may not exist yet)."""
        safe_id = self._validate_template_pdf_id(source_pdf_id)
        return self._get_template_pdf_dir(project_id) / f'{safe_id}.pdf'

    def template_pdf_lock(self, project_id: str) -> FileLock:
        """Serialize split admission and expiry per project across processes."""
        return FileLock(self._get_template_pdf_dir(project_id) / '.split.lock', timeout=5)

    @staticmethod
    def active_template_pdf_splits(project_id: str) -> dict:
        tasks = (
            Task.query.filter_by(project_id=project_id, task_type='SPLIT_TEMPLATE_PDF')
            .filter(Task.status.in_(('PENDING', 'PROCESSING')))
            .all()
        )
        return {(task.get_progress().get('source_pdf_id') or task.id): task.id
                for task in tasks}

    @staticmethod
    def _retained_pdf_mtime(path: Path, cutoff: float) -> Optional[float]:
        if path.is_symlink() or not path.is_file():
            return None
        try:
            mtime = path.stat().st_mtime
        except FileNotFoundError:
            return None
        return mtime if mtime >= cutoff else None

    def resolve_template_pdf(self, project_id: str, source_pdf_id: str) -> str:
        """
        Resolve a retained template PDF to a relative upload path.

        Raises:
            FileNotFoundError: PDF missing or expired (cleaned up).
            ValueError: ``source_pdf_id`` is not a safe stem.
        """
        dest = self.get_template_pdf_abs_path(project_id, source_pdf_id)
        cutoff = time.time() - TEMPLATE_PDF_RETENTION_DAYS * 86400
        if self._retained_pdf_mtime(dest, cutoff) is None:
            raise FileNotFoundError(
                f'Template PDF not found or expired: {source_pdf_id}'
            )
        return dest.relative_to(self.upload_folder).as_posix()

    def touch_template_pdf(self, project_id: str, source_pdf_id: str) -> None:
        """Refresh mtime so a re-split extends the 7-day retention window."""
        dest = self.get_template_pdf_abs_path(project_id, source_pdf_id)
        if not dest.is_file():
            raise FileNotFoundError(
                f'Template PDF not found or expired: {source_pdf_id}'
            )
        os.utime(dest, None)

    def list_retained_template_pdfs(self, project_id: str) -> list:
        """
        List unexpired template PDFs even when the next sweep is not due yet.

        Returns:
            ``[{source_pdf_id, mtime}, ...]`` sorted by mtime descending.
        """
        pdf_dir = self.upload_folder / project_id / 'template-pdf'
        cutoff = time.time() - TEMPLATE_PDF_RETENTION_DAYS * 86400
        retained = []
        for pdf_path in pdf_dir.glob('*.pdf'):
            mtime = self._retained_pdf_mtime(pdf_path, cutoff)
            if mtime is None:
                continue
            retained.append({
                'source_pdf_id': pdf_path.stem,
                'mtime': mtime,
            })
        retained.sort(key=lambda item: item['mtime'], reverse=True)
        return retained

    def save_template_pdf(self, file, project_id: str, task_id: str) -> str:
        """
        Save an uploaded template PDF as template-pdf/<task_id>.pdf.

        Returns:
            Relative path from upload_folder.
        """
        pdf_dir = self._get_template_pdf_dir(project_id)
        original_filename = secure_filename(file.filename or '')
        if '.' in original_filename and original_filename.rsplit('.', 1)[1].lower() != 'pdf':
            raise ValueError("Template PDF must have a .pdf extension")
        safe_id = self._validate_template_pdf_id(task_id)
        dest = pdf_dir / f"{safe_id}.pdf"
        tmp_path = dest.with_name(f".{dest.name}.{uuid.uuid4().hex}.tmp")
        try:
            file.save(str(tmp_path))
            with open(tmp_path, 'rb') as fh:
                if fh.read(4) != b'%PDF':
                    raise ValueError("Uploaded file is not a valid PDF")
            os.replace(tmp_path, dest)
        except Exception:
            try:
                tmp_path.unlink(missing_ok=True)
            except Exception:
                pass
            raise
        return dest.relative_to(self.upload_folder).as_posix()

    def get_template_pdf_temp_dir(self, project_id: str, task_id: str) -> Path:
        """Return (and create) the per-task scratch dir for PDF page renders."""
        pdf_dir = self._get_template_pdf_dir(project_id)
        safe_id = self._validate_template_pdf_id(task_id)
        task_dir = pdf_dir / safe_id
        task_dir.mkdir(exist_ok=True, parents=True)
        return task_dir

    def cleanup_template_pdf_temp(self, project_id: str, task_id: str) -> None:
        """
        Remove the per-task PDF page-image scratch directory.

        Does NOT delete the original `<task_id>.pdf`; that is retained for
        ``TEMPLATE_PDF_RETENTION_DAYS`` and removed by
        :meth:`cleanup_expired_template_pdfs` (see spec §4.3).
        """
        import shutil
        try:
            safe_id = self._validate_template_pdf_id(task_id)
        except ValueError:
            return
        task_dir = self._get_template_pdf_dir(project_id) / safe_id
        if task_dir.exists() and task_dir.is_dir():
            shutil.rmtree(task_dir)

    def cleanup_expired_template_pdfs(
        self, max_age_days: int = TEMPLATE_PDF_RETENTION_DAYS
    ) -> int:
        """
        Delete retained template PDFs older than ``max_age_days``.

        Scans ``*/template-pdf/*.pdf`` under the upload folder and removes files
        whose mtime is past the retention window. Never deletes in-progress
        scratch directories (``template-pdf/<task_id>/``) or non-PDF files.

        Returns:
            Number of PDF files deleted.
        """
        if max_age_days < 0:
            raise ValueError('max_age_days must be >= 0')

        if not self.upload_folder.exists():
            return 0

        cutoff = time.time() - (max_age_days * 86400)
        deleted = 0
        for pdf_dir in self.upload_folder.glob('*/template-pdf'):
            if pdf_dir.is_symlink() or pdf_dir.parent.is_symlink() or not pdf_dir.is_dir():
                continue
            active = None
            project_id = pdf_dir.parent.name
            for path in pdf_dir.glob('*.pdf'):
                try:
                    if path.is_symlink() or not path.is_file() or path.stat().st_mtime >= cutoff:
                        continue
                    # A job admitted just before expiry still needs its source.
                    # Never wait for a busy project during a sweep.
                    with self.template_pdf_lock(project_id).acquire(timeout=0):
                        if active is None:
                            active = self.active_template_pdf_splits(project_id) if has_app_context() else {}
                        if path.stem not in active and path.stat().st_mtime < cutoff:
                            path.unlink()
                            deleted += 1
                except (Timeout, FileNotFoundError):
                    continue
                except OSError as exc:
                    logger.warning('Failed to delete expired template PDF %s: %s', path, exc)
        return deleted

    # ---------- /Template assets ----------

    def save_user_template_thumbnail(self, template_id: str, original_path: str,
                                      quality: int = 80, max_width: int = 600) -> Optional[str]:
        """Generate and save thumbnail for user template (uses Qiniu imageView2 in cloud mode)."""
        if is_qiniu_ref(original_path):
            return original_path
        try:
            # Get full path to original image
            original_full_path = self.upload_folder / original_path.replace('\\', '/')

            if not original_full_path.exists():
                return None

            # Open and process image
            image = Image.open(str(original_full_path))

            # Resize if needed
            image = resize_image_for_thumbnail(image, max_width)

            # Convert to RGB for JPEG
            image = convert_image_to_rgb(image)

            # Save thumbnail
            templates_dir = self._get_user_templates_dir()
            template_dir = templates_dir / template_id
            template_dir.mkdir(exist_ok=True, parents=True)

            thumb_filename = "template-thumb.webp"
            thumb_filepath = template_dir / thumb_filename

            image.save(str(thumb_filepath), 'WEBP', quality=quality)
            image.close()

            return thumb_filepath.relative_to(self.upload_folder).as_posix()
        except Exception:
            return None


def maybe_cleanup_expired_template_pdfs(
    file_service: FileService,
    max_age_days: int = TEMPLATE_PDF_RETENTION_DAYS,
    min_interval_seconds: int = _TEMPLATE_PDF_CLEANUP_MIN_INTERVAL_SECONDS,
    *,
    force: bool = False,
) -> int:
    """
    Opportunistic wrapper around :meth:`FileService.cleanup_expired_template_pdfs`.

    Skips the scan when a previous pass ran within ``min_interval_seconds``
    unless ``force`` is set (used by the startup sweep). Failures are logged
    and swallowed so callers (e.g. upload-pdf) are never blocked.
    """
    global _last_template_pdf_cleanup_at
    now = time.time()
    if (
        not force
        and _last_template_pdf_cleanup_at
        and (now - _last_template_pdf_cleanup_at) < min_interval_seconds
    ):
        return 0
    try:
        deleted = file_service.cleanup_expired_template_pdfs(max_age_days=max_age_days)
    except Exception as exc:  # pragma: no cover - never block the request path
        logger.warning('Expired template PDF cleanup failed: %s', exc)
        return 0
    _last_template_pdf_cleanup_at = now
    if deleted:
        logger.info('Cleaned up %s expired template PDF(s)', deleted)
    return deleted


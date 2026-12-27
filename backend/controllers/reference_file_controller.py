"""
Reference File Controller - handles file upload and parsing
"""
import os
import logging
import re
import uuid
from flask import Blueprint, request, current_app
from werkzeug.utils import secure_filename
from pathlib import Path
from config import Config
from datetime import datetime
from urllib.parse import unquote
import threading

from models import db, ReferenceFile, Project
from utils.response import success_response, error_response, bad_request, not_found
from utils.auth import get_current_admin, get_current_teacher, is_auth_enforced
from services.file_parser_service import FileParserService
from services.material_import_service import import_reference_markdown_images_to_materials

logger = logging.getLogger(__name__)

_import_lock = threading.Lock()

reference_file_bp = Blueprint('reference_file', __name__)


def _allowed_file(filename: str, allowed_extensions: set) -> bool:
    """Check if file extension is allowed"""
    return '.' in filename and \
           filename.rsplit('.', 1)[1].lower() in allowed_extensions


def _get_file_type(filename: str) -> str:
    """Get file type from filename"""
    if '.' in filename:
        return filename.rsplit('.', 1)[1].lower()
    return 'unknown'


def _parse_file_async(file_id: str, file_path: str, filename: str, app):
    """
    Parse file asynchronously in background
    
    Args:
        file_id: Reference file ID
        file_path: Path to the uploaded file
        filename: Original filename
        app: Flask app instance (for app context)
    """
    with app.app_context():
        try:
            reference_file = ReferenceFile.query.get(file_id)
            if not reference_file:
                logger.error(f"Reference file {file_id} not found")
                return
            
            # Update status to parsing
            reference_file.parse_status = 'parsing'
            db.session.commit()
            
            # Initialize parser service
            parser = FileParserService(
                mineru_token=current_app.config['MINERU_TOKEN'],
                mineru_api_base=current_app.config['MINERU_API_BASE'],
                google_api_key=current_app.config.get('GOOGLE_API_KEY', ''),
                google_api_base=current_app.config.get('GOOGLE_API_BASE', ''),
                openai_api_key=current_app.config.get('OPENAI_API_KEY', ''),
                openai_api_base=current_app.config.get('OPENAI_API_BASE', ''),
                image_caption_model=current_app.config['IMAGE_CAPTION_MODEL'],
                provider_format=current_app.config.get('AI_PROVIDER_FORMAT', 'gemini'),
                lazyllm_image_caption_source=current_app.config.get('IMAGE_CAPTION_MODEL_SOURCE', 'doubao'),
            )
            
            # Parse file (materialize remote Qiniu ref into temp file and auto-clean after parsing)
            from services.storage_service import get_storage_service

            storage = get_storage_service(current_app.config['UPLOAD_FOLDER'])
            logger.info(f"Starting to parse file: {filename}")
            with storage.materialize_local(file_path, suffix=Path(filename).suffix or '.bin') as local_parse_path:
                batch_id, markdown_content, extract_id, error_message, failed_image_count = parser.parse_file(
                    local_parse_path, filename
                )
            
            # Update database
            reference_file.mineru_batch_id = batch_id
            if error_message:
                reference_file.parse_status = 'failed'
                reference_file.error_message = error_message
                logger.error(f"File parsing failed: {error_message}")
            else:
                with _import_lock:
                    reference_file.parse_status = 'completed'
                    reference_file.markdown_content = markdown_content
                    reference_file.updated_at = datetime.utcnow()
                    db.session.commit()
                    db.session.refresh(reference_file)

                    if reference_file.project_id:
                        try:
                            imported_count = import_reference_markdown_images_to_materials(
                                project_id=reference_file.project_id,
                                markdown_content=markdown_content,
                                upload_folder=current_app.config['UPLOAD_FOLDER'],
                            )
                            if imported_count:
                                logger.info(
                                    "Imported %s parsed image(s) from reference file %s to project %s materials",
                                    imported_count,
                                    reference_file.id,
                                    reference_file.project_id,
                                )
                                db.session.commit()
                        except Exception as img_err:
                            logger.error("Failed to import images to materials: %s", img_err, exc_info=True)
                            db.session.rollback()
                if failed_image_count > 0:
                    logger.warning(f"File parsing completed: {filename}, but {failed_image_count} images failed to generate captions")
                else:
                    logger.info(f"File parsing completed: {filename}")
                return

            reference_file.updated_at = datetime.utcnow()
            db.session.commit()
            
        except Exception as e:
            logger.error(f"Error in async file parsing: {str(e)}", exc_info=True)
            db.session.rollback()
            try:
                reference_file = ReferenceFile.query.get(file_id)
                if reference_file:
                    reference_file.parse_status = 'failed'
                    reference_file.error_message = f"Parsing error: {str(e)}"
                    reference_file.updated_at = datetime.utcnow()
                    db.session.commit()
            except Exception as db_error:
                logger.error(f"Failed to update error status: {str(db_error)}")


@reference_file_bp.route('/upload', methods=['POST'])
def upload_reference_file():
    """
    POST /api/reference-files/upload - Upload or register a direct-uploaded reference file.
    
    Supports:
    - JSON direct-upload registration: {"storage_key", "filename", "file_size", "project_id"}
    - multipart/form-data fallback: file, project_id
    """
    try:
        from services.storage_service import get_storage_service, to_qiniu_ref

        storage = get_storage_service(current_app.config['UPLOAD_FOLDER'])
        allowed_extensions = current_app.config.get('ALLOWED_REFERENCE_FILE_EXTENSIONS', Config.ALLOWED_REFERENCE_FILE_EXTENSIONS)
        teacher = get_current_teacher()

        # Path A: Direct browser-to-Qiniu upload registration (zero server file transfer)
        if request.is_json:
            body = request.get_json(silent=True) or {}
            raw_key = (body.get('storage_key') or '').strip()
            original_filename = (body.get('filename') or '').strip()
            if not raw_key or not original_filename:
                return bad_request("storage_key and filename are required")
            if not _allowed_file(original_filename, allowed_extensions):
                return bad_request(f"File type not allowed. Allowed types: {', '.join(allowed_extensions)}")

            project_id = body.get('project_id')
            if project_id == 'none' or not project_id:
                project_id = None
            else:
                project = Project.query.get(project_id)
                if not project or (teacher and project.teacher_id != teacher.id):
                    return not_found('Project')

            try:
                validated_key = storage.validate_key_prefix(raw_key)
            except ValueError as exc:
                return bad_request(str(exc))

            file_size = max(0, int(body.get('file_size') or 0))
            file_type = _get_file_type(original_filename)
            reference_file = ReferenceFile(
                teacher_id=teacher.id if teacher else None,
                project_id=project_id,
                filename=original_filename,
                file_path=to_qiniu_ref(validated_key),
                file_size=file_size,
                file_type=file_type,
                parse_status='pending',
            )
            db.session.add(reference_file)
            db.session.commit()
            logger.info(f"Registered direct-uploaded reference file: {original_filename} (ID: {reference_file.id})")
            return success_response({'file': reference_file.to_dict()})

        # Path B: Multipart upload fallback (also pushes straight to Qiniu when enabled)
        if 'file' not in request.files:
            return bad_request("No file provided")
        
        file = request.files['file']
        
        # Get filename - handle encoding issues with non-ASCII characters
        original_filename = file.filename
        if not original_filename or original_filename == '':
            content_disposition = request.headers.get('Content-Disposition', '')
            if content_disposition:
                filename_match = re.search(r'filename[^;=\n]*=(([\'"]).*?\2|[^;\n]*)', content_disposition)
                if filename_match:
                    original_filename = filename_match.group(1).strip('"\'')
                    try:
                        original_filename = unquote(original_filename)
                    except Exception:
                        pass
        
        if not original_filename or original_filename == '':
            return bad_request("No file selected or filename could not be determined")
        
        logger.info(f"Received file upload: {original_filename}")
        
        if not _allowed_file(original_filename, allowed_extensions):
            return bad_request(f"File type not allowed. Allowed types: {', '.join(allowed_extensions)}")
        
        project_id = request.form.get('project_id')
        if project_id == 'none' or not project_id:
            project_id = None
        else:
            project = Project.query.get(project_id)
            if not project or (teacher and project.teacher_id != teacher.id):
                return not_found('Project')
        
        filename = secure_filename(original_filename)
        if not filename or filename == '':
            ext = _get_file_type(original_filename)
            if ext == 'unknown':
                ext = 'file'
            filename = f"file_{uuid.uuid4().hex[:8]}.{ext}"
            logger.warning(f"Original filename '{original_filename}' was sanitized to '{filename}'")
        
        file_type = _get_file_type(original_filename)
        upload_folder = current_app.config['UPLOAD_FOLDER']

        if storage.is_qiniu_enabled:
            import tempfile
            tmp_dir = Path(tempfile.mkdtemp(prefix='lxx_ref_'))
            try:
                tmp_path = tmp_dir / filename
                file.save(str(tmp_path))
                file_size = os.path.getsize(tmp_path)
                key = (
                    storage.build_project_key(project_id, 'reference-files', filename)
                    if project_id
                    else storage.build_key('reference-files', f"{uuid.uuid4().hex[:8]}_{filename}")
                )
                stored_path = storage.upload_file(key, tmp_path, filename=original_filename)
            finally:
                import shutil
                shutil.rmtree(tmp_dir, ignore_errors=True)
        else:
            reference_files_dir = Path(upload_folder) / 'reference_files'
            reference_files_dir.mkdir(parents=True, exist_ok=True)
            unique_id = str(uuid.uuid4())[:8]
            unique_filename = f"{unique_id}_{filename}"
            file_path = reference_files_dir / unique_filename
            file.save(str(file_path))
            file_size = os.path.getsize(file_path)
            stored_path = str(file_path.relative_to(upload_folder))
        
        reference_file = ReferenceFile(
            teacher_id=teacher.id if teacher else None,
            project_id=project_id,
            filename=original_filename,
            file_path=stored_path,
            file_size=file_size,
            file_type=file_type,
            parse_status='pending'
        )
        
        db.session.add(reference_file)
        db.session.commit()
        
        logger.info(f"File uploaded: {original_filename} (ID: {reference_file.id})")
        
        return success_response({'file': reference_file.to_dict()})
        
    except Exception as e:
        logger.error(f"Error uploading reference file: {str(e)}", exc_info=True)
        return error_response('SERVER_ERROR', str(e), 500)


@reference_file_bp.route('/<file_id>', methods=['GET'])
def get_reference_file(file_id):
    """
    GET /api/reference-files/<file_id> - Get reference file information
    
    Returns:
        Reference file information including parse status
    """
    try:
        reference_file = ReferenceFile.query.get(file_id)
        teacher = get_current_teacher()
        if not reference_file or (teacher and reference_file.teacher_id != teacher.id):
            return not_found('Reference file')
        
        # 单个文件查询时包含内容和失败计数（会在 to_dict 中根据状态判断是否计算）
        return success_response({'file': reference_file.to_dict(include_content=True, include_failed_count=True)})
        
    except Exception as e:
        logger.error(f"Error getting reference file: {str(e)}", exc_info=True)
        return error_response('SERVER_ERROR', str(e), 500)


@reference_file_bp.route('/<file_id>', methods=['DELETE'])
def delete_reference_file(file_id):
    """
    DELETE /api/reference-files/<file_id> - Delete a reference file
    
    Returns:
        Success message
    """
    try:
        reference_file = ReferenceFile.query.get(file_id)
        teacher = get_current_teacher()
        if not reference_file or (teacher and reference_file.teacher_id != teacher.id):
            return not_found('Reference file')
        
        # Delete file from cloud storage or local disk
        try:
            from services.storage_service import get_storage_service
            storage = get_storage_service(current_app.config['UPLOAD_FOLDER'])
            storage.delete_ref(reference_file.file_path)
        except Exception as e:
            logger.warning(f"Failed to delete reference file asset: {str(e)}")
        
        # Delete from database
        db.session.delete(reference_file)
        db.session.commit()
        
        logger.info(f"Deleted reference file: {file_id}")
        
        return success_response({'message': 'File deleted successfully'})
        
    except Exception as e:
        logger.error(f"Error deleting reference file: {str(e)}", exc_info=True)
        return error_response('SERVER_ERROR', str(e), 500)


@reference_file_bp.route('/project/<project_id>', methods=['GET'])
def list_project_reference_files(project_id):
    """
    GET /api/reference-files/project/<project_id> - List all reference files for a project
    
    Special values:
    - 'all': List all reference files (global + all projects)
    - 'global' or 'none': List only global files (not associated with any project)
    - project_id: List files for specific project
    
    Returns:
        List of reference files
    """
    try:
        teacher = get_current_teacher()
        base_q = ReferenceFile.query
        if teacher:
            base_q = base_q.filter(ReferenceFile.teacher_id == teacher.id)
        elif is_auth_enforced() and not get_current_admin():
            base_q = base_q.filter(ReferenceFile.id == '__none__')

        # Special case: 'all' means list all files
        if project_id == 'all':
            reference_files = base_q.all()
        # Special case: 'global' or 'none' means list global files (not associated with any project)
        elif project_id in ['global', 'none']:
            reference_files = base_q.filter_by(project_id=None).all()
        else:
            # Verify project exists and belongs to current teacher
            project = Project.query.get(project_id)
            if not project or (teacher and project.teacher_id != teacher.id):
                return not_found('Project')
            
            reference_files = base_q.filter_by(project_id=project_id).all()
        
        # 列表查询时不包含 markdown_content 和失败计数，加快响应速度
        return success_response({
            'files': [f.to_dict(include_content=False) for f in reference_files]
        })
        
    except Exception as e:
        logger.error(f"Error listing reference files: {str(e)}", exc_info=True)
        return error_response('SERVER_ERROR', str(e), 500)


@reference_file_bp.route('/<file_id>/parse', methods=['POST'])
def trigger_file_parse(file_id):
    """
    POST /api/reference-files/<file_id>/parse - Trigger parsing for a reference file
    
    Returns:
        Updated reference file information
    """
    try:
        reference_file = ReferenceFile.query.get(file_id)
        teacher = get_current_teacher()
        if not reference_file or (teacher and reference_file.teacher_id != teacher.id):
            return not_found('Reference file')
        
        # 如果正在解析，直接返回
        if reference_file.parse_status == 'parsing':
            return success_response({
                'file': reference_file.to_dict(),
                'message': 'File is already being parsed'
            })
        
        # 如果解析完成或失败，可以重新解析
        if reference_file.parse_status in ['completed', 'failed']:
            reference_file.parse_status = 'pending'
            reference_file.error_message = None
            # 清空之前的解析结果，以便重新解析
            reference_file.markdown_content = None
            reference_file.mineru_batch_id = None
            db.session.commit()
        
        # 获取文件路径（支持七牛云引用与本地相对路径）
        from services.storage_service import is_qiniu_ref

        upload_folder = current_app.config['UPLOAD_FOLDER']
        if is_qiniu_ref(reference_file.file_path):
            parse_target = reference_file.file_path
        else:
            file_path = Path(upload_folder) / reference_file.file_path
            if not file_path.exists():
                return error_response('FILE_NOT_FOUND', f'File not found: {file_path}', 404)
            parse_target = str(file_path)
        
        # 启动异步解析
        thread = threading.Thread(
            target=_parse_file_async,
            args=(reference_file.id, parse_target, reference_file.filename, current_app._get_current_object())
        )
        thread.daemon = True
        thread.start()
        
        logger.info(f"Triggered parsing for file: {reference_file.filename} (ID: {file_id})")
        
        return success_response({
            'file': reference_file.to_dict(),
            'message': 'Parsing started'
        })
        
    except Exception as e:
        logger.error(f"Error triggering file parse: {str(e)}", exc_info=True)
        return error_response('SERVER_ERROR', str(e), 500)


@reference_file_bp.route('/<file_id>/associate', methods=['POST'])
def associate_file_to_project(file_id):
    """
    POST /api/reference-files/<file_id>/associate - Associate a reference file to a project
    
    Request body:
    {
        "project_id": "project-id-here"
    }
    
    Returns:
        Updated reference file information
    """
    try:
        reference_file = ReferenceFile.query.get(file_id)
        teacher = get_current_teacher()
        if not reference_file or (teacher and reference_file.teacher_id != teacher.id):
            return not_found('Reference file')
        
        data = request.get_json() or {}
        project_id = data.get('project_id')
        
        if not project_id:
            return bad_request("project_id is required")
        
        # Verify project exists and belongs to teacher
        project = Project.query.get(project_id)
        if not project or (teacher and project.teacher_id != teacher.id):
            return not_found('Project')
        
        # Persist the association first, then refresh parsing state to close the
        # race with the background parser finishing at the same time.
        with _import_lock:
            reference_file.project_id = project_id
            reference_file.updated_at = datetime.utcnow()
            db.session.commit()
            db.session.refresh(reference_file)

            if reference_file.parse_status == 'completed' and reference_file.markdown_content:
                try:
                    imported_count = import_reference_markdown_images_to_materials(
                        project_id=project_id,
                        markdown_content=reference_file.markdown_content,
                        upload_folder=current_app.config['UPLOAD_FOLDER'],
                    )
                    if imported_count:
                        logger.info(
                            "Imported %s parsed image(s) while associating reference file %s to project %s",
                            imported_count,
                            reference_file.id,
                            project_id,
                        )
                        db.session.commit()
                except Exception as img_err:
                    logger.error("Failed to import images to materials during association: %s", img_err, exc_info=True)
                    db.session.rollback()
        
        logger.info(f"Associated reference file {file_id} to project {project_id}")
        
        return success_response({'file': reference_file.to_dict()})
        
    except Exception as e:
        logger.error(f"Error associating reference file: {str(e)}", exc_info=True)
        return error_response('SERVER_ERROR', str(e), 500)


@reference_file_bp.route('/<file_id>/dissociate', methods=['POST'])
def dissociate_file_from_project(file_id):
    """
    POST /api/reference-files/<file_id>/dissociate - Remove a reference file from its project
    
    This sets the file's project_id to None, effectively making it a global file.
    The file itself is not deleted.
    
    Returns:
        Updated reference file information
    """
    try:
        reference_file = ReferenceFile.query.get(file_id)
        teacher = get_current_teacher()
        if not reference_file or (teacher and reference_file.teacher_id != teacher.id):
            return not_found('Reference file')
        
        # Remove project association
        reference_file.project_id = None
        reference_file.updated_at = datetime.utcnow()
        db.session.commit()
        
        logger.info(f"Dissociated reference file {file_id} from project")
        
        return success_response({'file': reference_file.to_dict(), 'message': 'File removed from project'})
        
    except Exception as e:
        logger.error(f"Error dissociating reference file: {str(e)}", exc_info=True)
        return error_response('SERVER_ERROR', str(e), 500)

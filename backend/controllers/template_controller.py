"""
Template Controller - handles template-related endpoints
"""
import logging
from flask import Blueprint, request, current_app
from models import db, Project, UserTemplate, UserStyleTemplate
from utils import success_response, error_response, not_found, bad_request, allowed_file
from utils.auth import get_current_admin, get_current_teacher, is_auth_enforced
from services import FileService
from datetime import datetime

logger = logging.getLogger(__name__)

template_bp = Blueprint('templates', __name__, url_prefix='/api/projects')
user_template_bp = Blueprint('user_templates', __name__, url_prefix='/api/user-templates')
user_style_template_bp = Blueprint('user_style_templates', __name__, url_prefix='/api/user-style-templates')


@template_bp.route('/<project_id>/template', methods=['POST'])
def upload_template(project_id):
    """
    POST /api/projects/{project_id}/template - Upload or register direct-uploaded template image
    """
    try:
        from services.storage_service import get_storage_service, to_qiniu_ref

        project = Project.query.get(project_id)
        if not project:
            return not_found('Project')

        storage = get_storage_service(current_app.config['UPLOAD_FOLDER'])
        if request.is_json:
            body = request.get_json(silent=True) or {}
            raw_key = (body.get('storage_key') or '').strip()
            if not raw_key:
                return bad_request("storage_key is required")
            try:
                validated_key = storage.validate_key_prefix(raw_key, f"projects/{project_id}/template")
            except ValueError as exc:
                return bad_request(str(exc))
            if project.template_image_path and project.template_image_path.startswith('qiniu://'):
                storage.delete_ref(project.template_image_path)
            project.template_image_path = to_qiniu_ref(validated_key)
            project.updated_at = datetime.utcnow()
            db.session.commit()
            return success_response({
                'template_image_url': storage.resolve_url(project.template_image_path)
            })

        # Check if file is in request
        if 'template_image' not in request.files:
            return bad_request("No file uploaded")
        
        file = request.files['template_image']
        if file.filename == '':
            return bad_request("No file selected")
        
        if not allowed_file(file.filename, current_app.config['ALLOWED_EXTENSIONS']):
            return bad_request("Invalid file type. Allowed types: png, jpg, jpeg, gif, webp")
        
        file_service = FileService(current_app.config['UPLOAD_FOLDER'])
        file_path = file_service.save_template_image(file, project_id)
        
        project.template_image_path = file_path
        project.updated_at = datetime.utcnow()
        db.session.commit()
        
        return success_response({
            'template_image_url': storage.resolve_url(
                file_path,
                fallback_local_url=f'/files/{project_id}/template/{file_path.split("/")[-1]}',
            )
        })
    
    except ValueError as e:
        db.session.rollback()
        return bad_request(str(e))
    except Exception as e:
        db.session.rollback()
        return error_response('SERVER_ERROR', str(e), 500)


@template_bp.route('/<project_id>/template', methods=['DELETE'])
def delete_template(project_id):
    """
    DELETE /api/projects/{project_id}/template - Delete template
    """
    try:
        project = Project.query.get(project_id)
        
        if not project:
            return not_found('Project')
        
        if not project.template_image_path:
            return bad_request("No template to delete")
        
        # Delete template file (Qiniu or local)
        from services.storage_service import get_storage_service, is_qiniu_ref

        if is_qiniu_ref(project.template_image_path):
            get_storage_service(current_app.config['UPLOAD_FOLDER']).delete_ref(project.template_image_path)
        else:
            file_service = FileService(current_app.config['UPLOAD_FOLDER'])
            file_service.delete_template(project_id)
        
        # Update project
        project.template_image_path = None
        project.updated_at = datetime.utcnow()
        
        db.session.commit()
        
        return success_response(message="Template deleted successfully")
    
    except Exception as e:
        db.session.rollback()
        return error_response('SERVER_ERROR', str(e), 500)


@template_bp.route('/templates', methods=['GET'])
def get_system_templates():
    """
    GET /api/templates - Get system preset templates
    
    Note: This is a placeholder for future implementation
    """
    # TODO: Implement system templates
    templates = []
    
    return success_response({
        'templates': templates
    })


# ========== User Template Endpoints ==========

@user_template_bp.route('', methods=['POST'])
def upload_user_template():
    """
    POST /api/user-templates - Upload or register direct-uploaded user template image
    """
    try:
        import uuid
        from services.storage_service import get_storage_service, to_qiniu_ref

        storage = get_storage_service(current_app.config['UPLOAD_FOLDER'])
        teacher = get_current_teacher()

        if request.is_json:
            body = request.get_json(silent=True) or {}
            raw_key = (body.get('storage_key') or '').strip()
            if not raw_key:
                return bad_request("storage_key is required")
            try:
                validated_key = storage.validate_key_prefix(raw_key, 'user-templates')
            except ValueError as exc:
                return bad_request(str(exc))
            ref = to_qiniu_ref(validated_key)
            template = UserTemplate(
                id=str(uuid.uuid4()),
                teacher_id=teacher.id if teacher else None,
                name=(body.get('name') or '').strip() or None,
                file_path=ref,
                thumb_path=ref,
                file_size=int(body.get('file_size') or 0) or None,
            )
            db.session.add(template)
            db.session.commit()
            return success_response(template.to_dict())

        # Check if file is in request
        if 'template_image' not in request.files:
            return bad_request("No file uploaded")

        file = request.files['template_image']
        if file.filename == '':
            return bad_request("No file selected")
        if not allowed_file(file.filename, current_app.config['ALLOWED_EXTENSIONS']):
            return bad_request("Invalid file type. Allowed types: png, jpg, jpeg, gif, webp")

        name = request.form.get('name', None)
        file.seek(0, 2)
        file_size = file.tell()
        file.seek(0)

        template_id = str(uuid.uuid4())
        file_service = FileService(current_app.config['UPLOAD_FOLDER'])
        file_path = file_service.save_user_template(file, template_id)
        thumb_path = file_service.save_user_template_thumbnail(template_id, file_path)

        template = UserTemplate(
            id=template_id,
            teacher_id=teacher.id if teacher else None,
            name=name,
            file_path=file_path,
            thumb_path=thumb_path,
            file_size=file_size
        )
        db.session.add(template)
        db.session.commit()

        return success_response(template.to_dict())
    
    except ValueError as e:
        db.session.rollback()
        return bad_request(str(e))
    except Exception as e:
        import traceback
        db.session.rollback()
        error_msg = str(e)
        logger.error(f"Error uploading user template: {error_msg}", exc_info=True)
        # 在开发环境中返回详细错误，生产环境返回通用错误
        if current_app.config.get('DEBUG', False):
            return error_response('SERVER_ERROR', f"{error_msg}\n{traceback.format_exc()}", 500)
        else:
            return error_response('SERVER_ERROR', error_msg, 500)


@user_template_bp.route('', methods=['GET'])
def list_user_templates():
    """
    GET /api/user-templates - Get list of user templates
    """
    try:
        teacher = get_current_teacher()
        query = UserTemplate.query
        if teacher:
            query = query.filter(UserTemplate.teacher_id == teacher.id)
        elif is_auth_enforced() and not get_current_admin():
            query = query.filter(UserTemplate.id == '__none__')
        templates = query.order_by(UserTemplate.created_at.desc()).all()
        
        return success_response({
            'templates': [template.to_dict() for template in templates]
        })
    
    except Exception as e:
        return error_response('SERVER_ERROR', str(e), 500)


@user_template_bp.route('/<template_id>', methods=['DELETE'])
def delete_user_template(template_id):
    """
    DELETE /api/user-templates/{template_id} - Delete user template
    """
    try:
        template = UserTemplate.query.get(template_id)
        
        if not template:
            return not_found('UserTemplate')

        teacher = get_current_teacher()
        if teacher and template.teacher_id != teacher.id:
            return not_found('UserTemplate')
        
        # Delete template file (Qiniu or local)
        from services.storage_service import get_storage_service, is_qiniu_ref

        if is_qiniu_ref(template.file_path):
            get_storage_service(current_app.config['UPLOAD_FOLDER']).delete_keys(
                [template.file_path, template.thumb_path]
            )
        else:
            file_service = FileService(current_app.config['UPLOAD_FOLDER'])
            file_service.delete_user_template(template_id)

        # Delete template record
        db.session.delete(template)
        db.session.commit()

        return success_response(message="Template deleted successfully")

    except Exception as e:
        db.session.rollback()
        return error_response('SERVER_ERROR', str(e), 500)


# ========== User Style Template Endpoints ==========

@user_style_template_bp.route('', methods=['POST'])
def create_user_style_template():
    try:
        data = request.get_json()
        if not data:
            return bad_request("Request body is required")

        name = data.get('name', '').strip()
        description = data.get('description', '').strip()
        if not name or not description:
            return bad_request("Name and description are required")

        import uuid
        teacher = get_current_teacher()
        template = UserStyleTemplate(
            id=str(uuid.uuid4()),
            teacher_id=teacher.id if teacher else None,
            name=name,
            description=description,
            color=data.get('color'),
        )
        db.session.add(template)
        db.session.commit()
        return success_response(template.to_dict())
    except Exception as e:
        db.session.rollback()
        return error_response('SERVER_ERROR', str(e), 500)


@user_style_template_bp.route('', methods=['GET'])
def list_user_style_templates():
    try:
        teacher = get_current_teacher()
        query = UserStyleTemplate.query
        if teacher:
            query = query.filter(UserStyleTemplate.teacher_id == teacher.id)
        elif is_auth_enforced() and not get_current_admin():
            query = query.filter(UserStyleTemplate.id == '__none__')
        templates = query.order_by(UserStyleTemplate.created_at.desc()).all()
        return success_response({
            'templates': [t.to_dict() for t in templates]
        })
    except Exception as e:
        return error_response('SERVER_ERROR', str(e), 500)


@user_style_template_bp.route('/<template_id>', methods=['DELETE'])
def delete_user_style_template(template_id):
    try:
        template = UserStyleTemplate.query.get(template_id)
        if not template:
            return not_found('UserStyleTemplate')
        teacher = get_current_teacher()
        if teacher and template.teacher_id != teacher.id:
            return not_found('UserStyleTemplate')
        db.session.delete(template)
        db.session.commit()
        return success_response(message="Style template deleted successfully")
    except Exception as e:
        db.session.rollback()
        return error_response('SERVER_ERROR', str(e), 500)

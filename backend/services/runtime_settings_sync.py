"""SQL hot-reload synchronization for Settings across requests and multi-worker processes."""
import logging
from threading import RLock
from typing import Optional

from flask import current_app, has_app_context
from sqlalchemy.exc import SQLAlchemyError

logger = logging.getLogger(__name__)

_sync_lock = RLock()
_last_synced_updated_at: Optional[str] = None


def mark_settings_synced(updated_at) -> None:
    """Record the latest Settings.updated_at loaded into this worker process."""
    global _last_synced_updated_at
    with _sync_lock:
        _last_synced_updated_at = updated_at.isoformat() if updated_at else None


def ensure_settings_fresh(app=None) -> bool:
    """Reload SQL Settings into app.config & reset AI provider caches if modified in DB."""
    global _last_synced_updated_at
    target_app = app or (current_app._get_current_object() if has_app_context() else None)
    if target_app is None:
        return False

    try:
        from models import db, Settings

        row = db.session.query(Settings.updated_at).filter(Settings.id == 1).first()
        if not row:
            return False
        current_stamp = row[0].isoformat() if row[0] else None
        if current_stamp == _last_synced_updated_at:
            return False

        with _sync_lock:
            if current_stamp == _last_synced_updated_at:
                return False
            from app import _load_settings_to_config
            from services.ai_service_manager import clear_ai_service_cache

            _load_settings_to_config(target_app)
            clear_ai_service_cache()
            _last_synced_updated_at = current_stamp
            logger.info("Hot-reloaded SQL Settings into runtime config (stamp=%s)", current_stamp)
            return True
    except SQLAlchemyError:
        return False
    except Exception as exc:
        logger.debug("Settings freshness check skipped: %s", exc)
        return False

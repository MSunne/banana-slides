"""Unified object storage service (Qiniu Cloud direct upload/CDN + Local fallback).

Key design points:
- Zero heavy SDK dependency: standard-library HMAC-SHA1 signing + requests.
- Cloud object references are stored in SQL as ``qiniu://<object_key>`` so custom
  domains, HTTPS flags, and public/private bucket modes can be hot-switched without
  migrating existing rows.
- Per-object 14-day lifecycle via Qiniu PutPolicy ``deleteAfterDays`` guarantees
  complete isolation from other prefixes (e.g. ``xinghuo/``) sharing the same bucket.
- Server-side processing (AI image generation, MinerU parsing, PPTX/PDF/MP4 export)
  uses ``materialize_local()`` to pull files into a short-lived temp directory and
  uploads finished outputs straight to Qiniu before deleting temp files.
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import logging
import mimetypes
import os
import re
import secrets
import shutil
import tempfile
import time
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Iterable, Iterator, Optional
from urllib.parse import quote, urlencode

import requests
from flask import current_app, has_app_context
from werkzeug.utils import secure_filename

logger = logging.getLogger(__name__)

QINIU_REF_PREFIX = "qiniu://"
DEFAULT_RETENTION_DAYS = 14
DEFAULT_QINIU_ENDPOINT = "https://s3.cn-south-1.qiniucs.com"
DEFAULT_QINIU_DOMAIN = "https://edoss.sunne.xyz"
DEFAULT_QINIU_BUCKET = "udk"
DEFAULT_QINIU_PREFIX = "lxx-ppt"

# Region -> Qiniu browser/client upload host mapping
QINIU_REGION_UPLOAD_HOSTS = {
    "cn-east-1": "https://upload.qiniup.com",
    "z0": "https://upload.qiniup.com",
    "cn-north-1": "https://upload-z1.qiniup.com",
    "z1": "https://upload-z1.qiniup.com",
    "cn-south-1": "https://upload-z2.qiniup.com",
    "z2": "https://upload-z2.qiniup.com",
    "cn-east-2": "https://upload-cn-east-2.qiniup.com",
    "cn-northwest-1": "https://upload-cn-northwest-1.qiniup.com",
    "us-north-1": "https://upload-na0.qiniup.com",
    "na0": "https://upload-na0.qiniup.com",
    "ap-southeast-1": "https://upload-as0.qiniup.com",
    "as0": "https://upload-as0.qiniup.com",
}

QINIU_RS_HOST = "https://rs.qiniuapi.com"


def _urlsafe_b64(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).decode("ascii")


def _clean_prefix(raw: Optional[str]) -> str:
    cleaned = (raw or "").strip().strip("/")
    cleaned = re.sub(r"[^a-zA-Z0-9._/-]", "", cleaned)
    cleaned = re.sub(r"/+", "/", cleaned)
    return cleaned.strip("/")


def _normalize_domain(domain: Optional[str], use_https: bool = True) -> str:
    raw = (domain or "").strip().rstrip("/")
    if not raw:
        return ""
    if raw.startswith("http://") or raw.startswith("https://"):
        if use_https and raw.startswith("http://"):
            return "https://" + raw[len("http://"):]
        if not use_https and raw.startswith("https://"):
            return "http://" + raw[len("https://"):]
        return raw
    scheme = "https" if use_https else "http"
    return f"{scheme}://{raw}"


def infer_qiniu_upload_url(endpoint: Optional[str], explicit_upload_url: Optional[str] = None) -> str:
    """Resolve the Qiniu direct upload URL from explicit override or S3 endpoint."""
    explicit = (explicit_upload_url or "").strip().rstrip("/")
    if explicit:
        if not explicit.startswith(("http://", "https://")):
            explicit = f"https://{explicit}"
        return explicit

    ep = (endpoint or DEFAULT_QINIU_ENDPOINT).strip().lower()
    for region, upload_url in QINIU_REGION_UPLOAD_HOSTS.items():
        if region in ep:
            return upload_url
    return "https://upload-z2.qiniup.com"


def is_qiniu_ref(value: Optional[str]) -> bool:
    return isinstance(value, str) and value.startswith(QINIU_REF_PREFIX)


def is_http_url(value: Optional[str]) -> bool:
    return isinstance(value, str) and (value.startswith("http://") or value.startswith("https://"))


def to_qiniu_ref(key: str) -> str:
    normalized = key.lstrip("/")
    if normalized.startswith(QINIU_REF_PREFIX):
        return normalized
    return f"{QINIU_REF_PREFIX}{normalized}"


def extract_qiniu_key(value: Optional[str]) -> Optional[str]:
    if not value:
        return None
    if is_qiniu_ref(value):
        return value[len(QINIU_REF_PREFIX):].lstrip("/")
    return None


@dataclass(frozen=True)
class StorageConfig:
    provider: str  # "qiniu" | "local"
    endpoint: str
    upload_url: str
    public_domain: str
    use_https: bool
    access_key: str
    secret_key: str
    bucket: str
    prefix: str
    bucket_access: str  # "public" | "private"
    retention_days: int

    @property
    def qiniu_ready(self) -> bool:
        return (
            self.provider == "qiniu"
            and bool(self.access_key)
            and bool(self.secret_key)
            and bool(self.bucket)
            and bool(self.public_domain)
        )


def get_storage_config() -> StorageConfig:
    """Load effective storage configuration from SQL PlatformSettings with env fallback."""
    env_provider = (os.getenv("STORAGE_PROVIDER") or "qiniu").strip().lower()
    env_endpoint = (os.getenv("QINIU_ENDPOINT") or DEFAULT_QINIU_ENDPOINT).strip()
    env_upload_url = (os.getenv("QINIU_UPLOAD_URL") or "").strip()
    env_domain = (os.getenv("QINIU_PUBLIC_DOMAIN") or DEFAULT_QINIU_DOMAIN).strip()
    env_https = (os.getenv("QINIU_USE_HTTPS") or "true").strip().lower() not in ("0", "false", "no")
    env_ak = (os.getenv("QINIU_ACCESS_KEY") or "").strip()
    env_sk = (os.getenv("QINIU_SECRET_KEY") or "").strip()
    env_bucket = (os.getenv("QINIU_BUCKET") or DEFAULT_QINIU_BUCKET).strip()
    env_prefix = _clean_prefix(os.getenv("QINIU_PREFIX") or DEFAULT_QINIU_PREFIX)
    env_access = (os.getenv("QINIU_BUCKET_ACCESS") or "public").strip().lower()
    try:
        env_retention = max(1, int(os.getenv("FILE_RETENTION_DAYS") or DEFAULT_RETENTION_DAYS))
    except ValueError:
        env_retention = DEFAULT_RETENTION_DAYS

    if has_app_context():
        # In unit tests, default to local storage unless explicitly enabled for Qiniu tests
        if current_app.config.get("TESTING") and not current_app.config.get("ENABLE_QINIU_IN_TESTS"):
            try:
                from models import PlatformSettings
                ps = PlatformSettings.get_settings()
                retention = max(1, int(ps.file_retention_days or DEFAULT_RETENTION_DAYS))
            except Exception:
                retention = env_retention
            return StorageConfig(
                provider="local",
                endpoint=env_endpoint,
                upload_url=infer_qiniu_upload_url(env_endpoint, env_upload_url),
                public_domain=_normalize_domain(env_domain, env_https),
                use_https=env_https,
                access_key="",
                secret_key="",
                bucket=env_bucket,
                prefix=env_prefix or DEFAULT_QINIU_PREFIX,
                bucket_access=env_access if env_access in ("public", "private") else "public",
                retention_days=retention,
            )

        try:
            from models import PlatformSettings
            ps = PlatformSettings.get_settings()
            provider = (ps.storage_provider or env_provider or "qiniu").strip().lower()
            endpoint = (ps.qiniu_endpoint or env_endpoint or DEFAULT_QINIU_ENDPOINT).strip()
            upload_url = infer_qiniu_upload_url(endpoint, ps.qiniu_upload_url or env_upload_url)
            use_https = True if ps.qiniu_use_https is None else bool(ps.qiniu_use_https)
            domain = _normalize_domain(ps.qiniu_public_domain or env_domain, use_https)
            ak = (ps.qiniu_access_key or env_ak or "").strip()
            sk = (ps.qiniu_secret_key or env_sk or "").strip()
            bucket = (ps.qiniu_bucket or env_bucket or DEFAULT_QINIU_BUCKET).strip()
            prefix = _clean_prefix(ps.qiniu_prefix if ps.qiniu_prefix is not None else env_prefix)
            bucket_access = (ps.qiniu_bucket_access or env_access or "public").strip().lower()
            if bucket_access not in ("public", "private"):
                bucket_access = "public"
            retention = max(1, int(ps.file_retention_days or env_retention or DEFAULT_RETENTION_DAYS))
            return StorageConfig(
                provider=provider if provider in ("qiniu", "local") else "qiniu",
                endpoint=endpoint,
                upload_url=upload_url,
                public_domain=domain,
                use_https=use_https,
                access_key=ak,
                secret_key=sk,
                bucket=bucket,
                prefix=prefix,
                bucket_access=bucket_access,
                retention_days=retention,
            )
        except Exception as exc:
            logger.debug("Falling back to env storage config: %s", exc)

    return StorageConfig(
        provider=env_provider if env_provider in ("qiniu", "local") else "qiniu",
        endpoint=env_endpoint,
        upload_url=infer_qiniu_upload_url(env_endpoint, env_upload_url),
        public_domain=_normalize_domain(env_domain, env_https),
        use_https=env_https,
        access_key=env_ak,
        secret_key=env_sk,
        bucket=env_bucket,
        prefix=env_prefix or DEFAULT_QINIU_PREFIX,
        bucket_access=env_access if env_access in ("public", "private") else "public",
        retention_days=env_retention,
    )


class StorageService:
    """High-level storage operations supporting Qiniu Cloud direct upload/CDN and local fallback."""

    def __init__(self, config: Optional[StorageConfig] = None, upload_folder: Optional[str] = None):
        self.config = config or get_storage_config()
        if upload_folder:
            self.upload_folder = Path(upload_folder)
        elif has_app_context() and current_app.config.get("UPLOAD_FOLDER"):
            self.upload_folder = Path(current_app.config["UPLOAD_FOLDER"])
        else:
            self.upload_folder = Path(__file__).resolve().parents[2] / "uploads"

    @property
    def is_qiniu_enabled(self) -> bool:
        return self.config.qiniu_ready

    @property
    def retention_days(self) -> int:
        return self.config.retention_days

    def sanitize_filename(self, filename: str, default_ext: str = "bin") -> str:
        raw = (filename or "").strip()
        ext = ""
        if "." in raw:
            ext = raw.rsplit(".", 1)[-1].lower()
            ext = re.sub(r"[^a-z0-9]", "", ext)[:12]
        safe = secure_filename(raw)
        if not safe:
            return f"file_{secrets.token_hex(4)}.{ext or default_ext}"
        if ext and not safe.lower().endswith(f".{ext}"):
            safe = f"{safe}.{ext}"
        return safe[:140]

    def build_key(self, *segments: str) -> str:
        """Build a clean object key prefixed by the configured Qiniu prefix."""
        parts = []
        if self.config.prefix:
            parts.append(self.config.prefix.strip("/"))
        for seg in segments:
            s = str(seg or "").strip().strip("/")
            if s:
                parts.append(s)
        key = "/".join(parts)
        if ".." in key.split("/"):
            raise ValueError(f"Invalid storage key: {key}")
        return key

    def build_project_key(self, project_id: str, category: str, filename: str) -> str:
        """Generate an unguessable per-project key under ``{prefix}/projects/{project_id}/...``."""
        rand = secrets.token_hex(6)
        safe_name = self.sanitize_filename(filename)
        return self.build_key("projects", project_id, category, f"{rand}_{safe_name}")

    def validate_key_prefix(self, key: str, expected_subprefix: Optional[str] = None) -> str:
        """Validate a client-supplied storage key belongs to this app's Qiniu prefix."""
        raw = extract_qiniu_key(key) or (key or "").strip().lstrip("/")
        if not raw or ".." in raw.split("/") or "\\" in raw:
            raise ValueError("非法的存储对象路径")
        expected_root = self.config.prefix.strip("/")
        if expected_root and not raw.startswith(f"{expected_root}/"):
            raise ValueError("存储对象路径不在当前平台前缀范围内")
        if expected_subprefix:
            full_sub = self.build_key(expected_subprefix)
            if not raw.startswith(f"{full_sub}/"):
                raise ValueError("存储对象路径与业务分类不匹配")
        return raw

    # ------------------------------------------------------------------
    # Qiniu Signing Helpers
    # ------------------------------------------------------------------
    def create_upload_token(
        self,
        key: str,
        *,
        expires_seconds: int = 900,
        delete_after_days: Optional[int] = None,
        max_size_bytes: Optional[int] = None,
        mime_limit: Optional[str] = None,
    ) -> str:
        """Create a Qiniu UploadToken bound strictly to ``bucket:key``."""
        if not self.is_qiniu_enabled:
            raise RuntimeError("七牛云对象存储尚未配置完整")
        policy: dict = {
            "scope": f"{self.config.bucket}:{key}",
            "deadline": int(time.time()) + max(60, int(expires_seconds)),
        }
        if delete_after_days is not None and int(delete_after_days) > 0:
            policy["deleteAfterDays"] = int(delete_after_days)
        if max_size_bytes is not None and int(max_size_bytes) > 0:
            policy["fsizeLimit"] = int(max_size_bytes)
        if mime_limit:
            policy["mimeLimit"] = mime_limit

        encoded_policy = _urlsafe_b64(
            json.dumps(policy, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
        )
        digest = hmac.new(
            self.config.secret_key.encode("utf-8"),
            encoded_policy.encode("ascii"),
            hashlib.sha1,
        ).digest()
        encoded_sign = _urlsafe_b64(digest)
        return f"{self.config.access_key}:{encoded_sign}:{encoded_policy}"

    def _qbox_auth_header(self, path_and_query: str, body: str = "") -> str:
        signing = f"{path_and_query}\n{body}"
        digest = hmac.new(
            self.config.secret_key.encode("utf-8"),
            signing.encode("utf-8"),
            hashlib.sha1,
        ).digest()
        return f"QBox {self.config.access_key}:{_urlsafe_b64(digest)}"

    def build_public_url(
        self,
        key_or_ref: str,
        *,
        thumbnail_width: Optional[int] = None,
        thumbnail_height: Optional[int] = None,
        thumbnail_mode: int = 2,
        quality: int = 85,
        image_format: Optional[str] = None,
        attachment_filename: Optional[str] = None,
        private_expires_seconds: int = 3600,
    ) -> str:
        """Build a CDN URL (with optional Qiniu imageView2 / attname / private signature)."""
        if is_http_url(key_or_ref):
            return key_or_ref
        key = extract_qiniu_key(key_or_ref) or key_or_ref.lstrip("/")
        encoded_key = quote(key, safe="/-_.~")
        base_url = f"{self.config.public_domain.rstrip('/')}/{encoded_key}"

        query_parts = []
        if thumbnail_width or thumbnail_height:
            spec = f"imageView2/{thumbnail_mode}"
            if thumbnail_width:
                spec += f"/w/{int(thumbnail_width)}"
            if thumbnail_height:
                spec += f"/h/{int(thumbnail_height)}"
            if image_format:
                spec += f"/format/{image_format}"
            if quality:
                spec += f"/q/{int(quality)}"
            query_parts.append(spec)
        if attachment_filename:
            query_parts.append(f"attname={quote(attachment_filename, safe='')}")

        url = f"{base_url}?{'&'.join(query_parts)}" if query_parts else base_url

        if self.config.bucket_access == "private" and self.config.access_key and self.config.secret_key:
            deadline = int(time.time()) + max(60, int(private_expires_seconds))
            sep = "&" if "?" in url else "?"
            url_with_e = f"{url}{sep}e={deadline}"
            digest = hmac.new(
                self.config.secret_key.encode("utf-8"),
                url_with_e.encode("utf-8"),
                hashlib.sha1,
            ).digest()
            token = f"{self.config.access_key}:{_urlsafe_b64(digest)}"
            url = f"{url_with_e}&token={token}"

        return url

    def resolve_url(
        self,
        stored_ref: Optional[str],
        *,
        fallback_local_url: Optional[str] = None,
        thumbnail_width: Optional[int] = None,
        thumbnail_height: Optional[int] = None,
        thumbnail_mode: int = 2,
        quality: int = 85,
        image_format: Optional[str] = None,
        attachment_filename: Optional[str] = None,
    ) -> Optional[str]:
        """Resolve any stored path/ref to a browser-usable URL."""
        if not stored_ref:
            return None
        if is_http_url(stored_ref):
            return stored_ref
        if is_qiniu_ref(stored_ref):
            return self.build_public_url(
                stored_ref,
                thumbnail_width=thumbnail_width,
                thumbnail_height=thumbnail_height,
                thumbnail_mode=thumbnail_mode,
                quality=quality,
                image_format=image_format,
                attachment_filename=attachment_filename,
            )
        return fallback_local_url

    def create_direct_upload_ticket(
        self,
        *,
        key: str,
        filename: str,
        content_type: Optional[str] = None,
        max_size_bytes: int = 200 * 1024 * 1024,
        delete_after_days: Optional[int] = None,
        expires_seconds: int = 900,
        preview_thumbnail: Optional[dict] = None,
    ) -> dict:
        """Issue a client-side direct upload ticket for Qiniu Cloud."""
        if not self.is_qiniu_enabled:
            return {"direct_upload": False, "provider": "local"}

        token = self.create_upload_token(
            key,
            expires_seconds=expires_seconds,
            delete_after_days=delete_after_days,
            max_size_bytes=max_size_bytes,
        )
        public_url = self.build_public_url(key, **(preview_thumbnail or {}))
        expires_at = None
        if delete_after_days and int(delete_after_days) > 0:
            expires_at = (
                datetime.now(timezone.utc) + timedelta(days=int(delete_after_days))
            ).strftime("%Y-%m-%dT%H:%M:%SZ")

        return {
            "direct_upload": True,
            "provider": "qiniu",
            "upload_url": self.config.upload_url,
            "token": token,
            "key": key,
            "storage_ref": to_qiniu_ref(key),
            "public_url": public_url,
            "content_type": content_type or mimetypes.guess_type(filename)[0] or "application/octet-stream",
            "delete_after_days": int(delete_after_days) if delete_after_days else 0,
            "expires_at": expires_at,
        }

    # ------------------------------------------------------------------
    # Server-Side Upload / Delete / Download Helpers
    # ------------------------------------------------------------------
    def upload_bytes(
        self,
        key: str,
        data: bytes,
        *,
        filename: Optional[str] = None,
        content_type: Optional[str] = None,
        delete_after_days: Optional[int] = None,
        timeout: int = 120,
    ) -> str:
        """Upload raw bytes straight to Qiniu Cloud and return ``qiniu://<key>``."""
        if not self.is_qiniu_enabled:
            raise RuntimeError("七牛云对象存储未启用或配置不完整")

        ttl = self.retention_days if delete_after_days is None else delete_after_days
        token = self.create_upload_token(
            key,
            expires_seconds=1800,
            delete_after_days=ttl if ttl and ttl > 0 else None,
        )
        upload_name = filename or Path(key).name
        mime = content_type or mimetypes.guess_type(upload_name)[0] or "application/octet-stream"

        resp = requests.post(
            self.config.upload_url,
            data={"token": token, "key": key},
            files={"file": (upload_name, data, mime)},
            timeout=timeout,
        )
        if resp.status_code >= 400:
            raise RuntimeError(f"七牛云上传失败 (HTTP {resp.status_code}): {resp.text[:300]}")
        return to_qiniu_ref(key)

    def upload_file(
        self,
        key: str,
        local_path: str | os.PathLike,
        *,
        filename: Optional[str] = None,
        content_type: Optional[str] = None,
        delete_after_days: Optional[int] = None,
        timeout: int = 300,
    ) -> str:
        """Stream a local file straight to Qiniu Cloud and return ``qiniu://<key>``."""
        if not self.is_qiniu_enabled:
            raise RuntimeError("七牛云对象存储未启用或配置不完整")

        path = Path(local_path)
        ttl = self.retention_days if delete_after_days is None else delete_after_days
        token = self.create_upload_token(
            key,
            expires_seconds=3600,
            delete_after_days=ttl if ttl and ttl > 0 else None,
        )
        upload_name = filename or path.name
        mime = content_type or mimetypes.guess_type(upload_name)[0] or "application/octet-stream"

        with open(path, "rb") as fh:
            resp = requests.post(
                self.config.upload_url,
                data={"token": token, "key": key},
                files={"file": (upload_name, fh, mime)},
                timeout=timeout,
            )
        if resp.status_code >= 400:
            raise RuntimeError(f"七牛云文件上传失败 (HTTP {resp.status_code}): {resp.text[:300]}")
        return to_qiniu_ref(key)

    def delete_ref(self, ref_or_key: Optional[str]) -> bool:
        """Delete a single object from Qiniu Cloud (no-op if not a Qiniu key)."""
        if not ref_or_key:
            return False
        key = extract_qiniu_key(ref_or_key)
        if not key:
            return False
        if not self.is_qiniu_enabled:
            return False
        return self.delete_keys([key]) > 0

    def delete_keys(self, refs_or_keys: Iterable[Optional[str]]) -> int:
        """Batch-delete Qiniu objects (up to 1000 per batch request). Ignores missing keys."""
        if not self.is_qiniu_enabled:
            return 0
        keys = []
        seen = set()
        for item in refs_or_keys:
            if not item:
                continue
            key = extract_qiniu_key(item) or (item.lstrip("/") if not item.startswith("/files/") else None)
            if not key or key in seen:
                continue
            # Safety guard: never delete keys outside this platform's prefix
            if self.config.prefix and not key.startswith(f"{self.config.prefix}/"):
                logger.warning("Refused to delete Qiniu key outside prefix '%s': %s", self.config.prefix, key)
                continue
            seen.add(key)
            keys.append(key)

        if not keys:
            return 0

        deleted = 0
        for i in range(0, len(keys), 500):
            chunk = keys[i : i + 500]
            ops = [
                ("op", f"/delete/{_urlsafe_b64(f'{self.config.bucket}:{k}'.encode('utf-8'))}")
                for k in chunk
            ]
            body = urlencode(ops)
            path = "/batch"
            headers = {
                "Authorization": self._qbox_auth_header(path, body),
                "Content-Type": "application/x-www-form-urlencoded",
            }
            try:
                resp = requests.post(f"{QINIU_RS_HOST}{path}", data=body, headers=headers, timeout=30)
                if resp.status_code in (200, 298):
                    try:
                        items = resp.json()
                        for entry in items:
                            if entry.get("code") in (200, 612):  # 612 = no such file or directory
                                deleted += 1
                    except Exception:
                        deleted += len(chunk)
                else:
                    logger.warning("Qiniu batch delete failed (HTTP %s): %s", resp.status_code, resp.text[:200])
            except Exception as exc:
                logger.warning("Qiniu batch delete request failed: %s", exc)
        return deleted

    def download_to_path(self, ref_or_url: str, dest_path: str | os.PathLike, timeout: int = 120) -> Path:
        """Stream a Qiniu ref or HTTP URL directly to ``dest_path``."""
        url = self.build_public_url(ref_or_url) if is_qiniu_ref(ref_or_url) else ref_or_url
        dest = Path(dest_path)
        dest.parent.mkdir(parents=True, exist_ok=True)
        with requests.get(url, stream=True, timeout=timeout) as resp:
            resp.raise_for_status()
            with open(dest, "wb") as fh:
                for chunk in resp.iter_content(chunk_size=1024 * 64):
                    if chunk:
                        fh.write(chunk)
        return dest

    def download_bytes(self, ref_or_url: str, timeout: int = 60) -> bytes:
        url = self.build_public_url(ref_or_url) if is_qiniu_ref(ref_or_url) else ref_or_url
        resp = requests.get(url, timeout=timeout)
        resp.raise_for_status()
        return resp.content

    @contextmanager
    def materialize_local(
        self,
        ref_or_path: str,
        *,
        suffix: Optional[str] = None,
        scratch_dir: Optional[Path] = None,
    ) -> Iterator[str]:
        """Yield a local filesystem path for a Qiniu ref, HTTP URL, or local upload path.

        If downloaded from Qiniu/HTTP into a temporary directory, the temp file is
        removed automatically when exiting the context manager.
        """
        if is_qiniu_ref(ref_or_path) or is_http_url(ref_or_path):
            key = extract_qiniu_key(ref_or_path) or ref_or_path.split("?")[0]
            ext = suffix or Path(key).suffix or ".bin"
            if scratch_dir is not None:
                scratch_dir.mkdir(parents=True, exist_ok=True)
                dest = scratch_dir / f"{secrets.token_hex(8)}{ext}"
                self.download_to_path(ref_or_path, dest)
                yield str(dest)
                return

            tmp_dir = Path(tempfile.mkdtemp(prefix="lxx_qiniu_"))
            try:
                dest = tmp_dir / f"asset{ext}"
                self.download_to_path(ref_or_path, dest)
                yield str(dest)
            finally:
                shutil.rmtree(tmp_dir, ignore_errors=True)
            return

        # Local path (either absolute or relative to upload_folder)
        p = Path(ref_or_path)
        if p.is_absolute() and p.exists():
            yield str(p)
            return
        candidate = (self.upload_folder / ref_or_path.replace("\\", "/")).resolve()
        if not str(candidate).startswith(str(self.upload_folder.resolve())):
            raise ValueError(f"Path traversal detected: {ref_or_path}")
        yield str(candidate)

    def test_connection(self) -> dict:
        """End-to-end health check: upload probe -> fetch via CDN -> delete probe."""
        if not self.is_qiniu_enabled:
            return {
                "ok": False,
                "message": "七牛云配置不完整，请先填写 AccessKey、SecretKey、桶名称和自定义域名",
            }
        probe_key = self.build_key("_healthcheck", f"probe_{secrets.token_hex(6)}.txt")
        probe_body = f"lxx-qiniu-ok-{int(time.time())}".encode("utf-8")
        started = time.monotonic()
        try:
            self.upload_bytes(
                probe_key,
                probe_body,
                filename="probe.txt",
                content_type="text/plain; charset=utf-8",
                delete_after_days=1,
                timeout=20,
            )
            cdn_url = self.build_public_url(probe_key)
            read_resp = requests.get(cdn_url, timeout=20)
            read_ok = read_resp.status_code == 200 and read_resp.content == probe_body
            deleted_count = self.delete_keys([probe_key])
            elapsed_ms = int((time.monotonic() - started) * 1000)
            if not read_ok:
                return {
                    "ok": False,
                    "probe_key": probe_key,
                    "cdn_url": cdn_url,
                    "read_status": read_resp.status_code,
                    "elapsed_ms": elapsed_ms,
                    "message": f"上传成功，但通过自定义域名读取失败 (HTTP {read_resp.status_code})，请检查自定义域名绑定与桶权限配置",
                }
            return {
                "ok": True,
                "probe_key": probe_key,
                "cdn_url": cdn_url,
                "upload_url": self.config.upload_url,
                "prefix": self.config.prefix,
                "retention_days": self.config.retention_days,
                "cleaned": deleted_count > 0,
                "elapsed_ms": elapsed_ms,
                "message": f"七牛云连通性测试通过（直传 + CDN 读取 + 自动清理，耗时 {elapsed_ms} ms）",
            }
        except Exception as exc:
            try:
                self.delete_keys([probe_key])
            except Exception:
                pass
            return {
                "ok": False,
                "probe_key": probe_key,
                "message": f"七牛云测试失败：{exc}",
            }


def get_storage_service(upload_folder: Optional[str] = None) -> StorageService:
    """Convenience factory using the active SQL/env storage configuration."""
    return StorageService(get_storage_config(), upload_folder=upload_folder)


def compute_project_expiry(created_at: Optional[datetime], retention_days: Optional[int] = None) -> Optional[str]:
    if not created_at:
        return None
    days = retention_days if retention_days is not None else get_storage_config().retention_days
    base = created_at.replace(tzinfo=None) if created_at.tzinfo else created_at
    expires = base + timedelta(days=max(1, int(days)))
    return expires.isoformat() + "Z"

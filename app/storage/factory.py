import os
from pathlib import Path
from typing import Optional

from app.db.config import get_data_dir
from app.storage.base import ObjectStorageService, StorageConfigurationError
from app.storage.local_storage import LocalObjectStorageService
from app.storage.r2_storage import CloudflareR2StorageService
from app.storage.supabase_storage import SupabaseStorageService

_storage_instance: Optional[ObjectStorageService] = None
_storage_cache_key: Optional[tuple] = None


def _get_local_upload_dir() -> Path:
    override = os.getenv("UPLOAD_DIR", "").strip()
    if override:
        return Path(override)
    return get_data_dir() / "uploads"


def get_object_storage() -> ObjectStorageService:
    global _storage_instance, _storage_cache_key

    provider = os.getenv("STORAGE_PROVIDER", "").strip().lower()

    supabase_url = os.getenv("SUPABASE_URL", "").strip()
    supabase_key = os.getenv("SUPABASE_SECRET_KEY", "").strip()
    supabase_bucket = os.getenv("SUPABASE_STORAGE_BUCKET", "").strip()

    bucket = os.getenv("R2_BUCKET_NAME", "").strip()
    access_key = os.getenv("R2_ACCESS_KEY_ID", "").strip()
    secret_key = os.getenv("R2_SECRET_ACCESS_KEY", "").strip()
    account_id = os.getenv("R2_ACCOUNT_ID", "").strip()
    endpoint_url = os.getenv("R2_ENDPOINT_URL", "").strip()

    use_supabase = provider == "supabase" or (
        not provider and bool(supabase_url and supabase_key and supabase_bucket)
    )
    if use_supabase:
        cache_key = ("supabase", supabase_url, supabase_key, supabase_bucket)
        if _storage_instance is None or _storage_cache_key != cache_key:
            _storage_instance = SupabaseStorageService(
                supabase_url=supabase_url,
                secret_key=supabase_key,
                bucket_name=supabase_bucket,
            )
            _storage_cache_key = cache_key
        return _storage_instance

    use_r2 = provider == "r2" or (
        not provider and bool(bucket and access_key and secret_key and (account_id or endpoint_url))
    )
    if use_r2:
        cache_key = ("r2", bucket, access_key, account_id, endpoint_url)
        if _storage_instance is None or _storage_cache_key != cache_key:
            _storage_instance = CloudflareR2StorageService(
                bucket_name=bucket,
                access_key_id=access_key,
                secret_access_key=secret_key,
                endpoint_url=endpoint_url,
                account_id=account_id,
            )
            _storage_cache_key = cache_key
        return _storage_instance

    if provider and provider != "local":
        raise StorageConfigurationError(f"Unsupported STORAGE_PROVIDER: {provider}")

    upload_dir = _get_local_upload_dir()
    cache_key = ("local", str(upload_dir.resolve()))
    if _storage_instance is None or _storage_cache_key != cache_key:
        _storage_instance = LocalObjectStorageService(upload_dir)
        _storage_cache_key = cache_key
    return _storage_instance


def reset_object_storage_cache() -> None:
    global _storage_instance, _storage_cache_key
    _storage_instance = None
    _storage_cache_key = None

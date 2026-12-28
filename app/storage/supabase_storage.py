import hashlib
import posixpath
from typing import Any, Optional

from app.storage.base import ObjectStorageService, StorageConfigurationError, StoredObject


class SupabaseStorageService(ObjectStorageService):
    """Supabase Storage private-bucket implementation (files only; Neon remains primary DB)."""

    provider_name = "supabase"

    def __init__(
        self,
        supabase_url: str,
        secret_key: str,
        bucket_name: str,
        client: Optional[Any] = None,
    ):
        clean_url = (supabase_url or "").strip().rstrip("/")
        clean_key = (secret_key or "").strip()
        clean_bucket = (bucket_name or "").strip()

        if not clean_url or not clean_key or not clean_bucket:
            raise StorageConfigurationError(
                "Supabase Storage requires SUPABASE_URL, SUPABASE_SECRET_KEY, "
                "and SUPABASE_STORAGE_BUCKET."
            )
        if not clean_url.startswith("http"):
            raise StorageConfigurationError("SUPABASE_URL must be a valid HTTP(S) URL.")

        self.supabase_url = clean_url
        self.bucket_name = clean_bucket

        if client is not None:
            self._client = client
        else:
            from supabase import create_client

            self._client = create_client(clean_url, clean_key)

    def _bucket(self):
        return self._client.storage.from_(self.bucket_name)

    def _validate_key(self, key: str) -> str:
        normalized = posixpath.normpath((key or "").strip().lstrip("/"))
        if not normalized or normalized == "." or normalized.startswith("..") or "/../" in normalized:
            raise ValueError("Invalid storage object path.")
        return normalized

    def upload_bytes(self, key: str, content: bytes, content_type: str) -> StoredObject:
        safe_key = self._validate_key(key)
        checksum = hashlib.sha256(content).hexdigest()
        self._bucket().upload(
            path=safe_key,
            file=content,
            file_options={
                "content-type": content_type,
                "upsert": "false",
            },
        )
        return StoredObject(
            provider=self.provider_name,
            key=safe_key,
            size_bytes=len(content),
            sha256=checksum,
            content_type=content_type,
        )

    def download_bytes(self, key: str) -> bytes:
        safe_key = self._validate_key(key)
        data = self._bucket().download(safe_key)
        if not isinstance(data, (bytes, bytearray)):
            raise RuntimeError("Unexpected response type from Supabase Storage download.")
        return bytes(data)

    def generate_signed_url(self, key: str, expires_in: int = 300) -> Optional[str]:
        safe_key = self._validate_key(key)
        ttl = max(60, min(3600, int(expires_in)))
        resp = self._bucket().create_signed_url(safe_key, ttl)
        if isinstance(resp, dict):
            return resp.get("signedURL") or resp.get("signedUrl")
        return getattr(resp, "signed_url", None) or getattr(resp, "signedURL", None)

    def delete_object(self, key: str) -> None:
        safe_key = self._validate_key(key)
        self._bucket().remove([safe_key])

    def exists(self, key: str) -> bool:
        safe_key = self._validate_key(key)
        folder, filename = posixpath.split(safe_key)
        try:
            items = self._bucket().list(
                path=folder or None,
                options={"search": filename, "limit": 20},
            )
            return any(item.get("name") == filename for item in (items or []))
        except Exception:
            return False

    def health_check(self) -> bool:
        try:
            bucket = self._client.storage.get_bucket(self.bucket_name)
            return bucket is not None
        except Exception:
            return False

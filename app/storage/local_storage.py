import hashlib
from pathlib import Path
from typing import Optional

from app.storage.base import ObjectStorageService, StoredObject


class LocalObjectStorageService(ObjectStorageService):
    """Local filesystem storage adapter for offline dev and isolated unit tests."""

    provider_name = "local"

    def __init__(self, base_dir: Path):
        self.base_dir = Path(base_dir).resolve()
        self.base_dir.mkdir(parents=True, exist_ok=True)

    def _resolve_key(self, key: str) -> Path:
        clean_rel = Path(*[part for part in Path(key).parts if part not in {"", ".", ".."}])
        target = (self.base_dir / clean_rel).resolve()
        if target != self.base_dir and self.base_dir not in target.parents:
            raise ValueError("Invalid storage key path.")
        return target

    def upload_bytes(self, key: str, content: bytes, content_type: str) -> StoredObject:
        target = self._resolve_key(key)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(content)
        checksum = hashlib.sha256(content).hexdigest()
        return StoredObject(
            provider=self.provider_name,
            key=key,
            size_bytes=len(content),
            sha256=checksum,
            content_type=content_type,
        )

    def download_bytes(self, key: str) -> bytes:
        target = self._resolve_key(key)
        if not target.exists() or not target.is_file():
            raise FileNotFoundError(f"Stored object not found: {key}")
        return target.read_bytes()

    def generate_signed_url(self, key: str, expires_in: int = 300) -> Optional[str]:
        return None

    def delete_object(self, key: str) -> None:
        target = self._resolve_key(key)
        if target.exists() and target.is_file():
            target.unlink()

    def exists(self, key: str) -> bool:
        target = self._resolve_key(key)
        return target.exists() and target.is_file()

    def health_check(self) -> bool:
        return self.base_dir.exists() and self.base_dir.is_dir()

from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Optional


class StorageConfigurationError(RuntimeError):
    """Raised when managed object storage is selected without required credentials."""


@dataclass(frozen=True)
class StoredObject:
    provider: str
    key: str
    size_bytes: int
    sha256: str
    content_type: str


class ObjectStorageService(ABC):
    provider_name: str = "base"

    @abstractmethod
    def upload_bytes(self, key: str, content: bytes, content_type: str) -> StoredObject:
        """Store object bytes under a private key and return integrity metadata."""

    @abstractmethod
    def download_bytes(self, key: str) -> bytes:
        """Retrieve object bytes by storage key."""

    @abstractmethod
    def generate_signed_url(self, key: str, expires_in: int = 300) -> Optional[str]:
        """Generate a short-lived signed URL for private download, if supported."""

    @abstractmethod
    def delete_object(self, key: str) -> None:
        """Delete an object by storage key."""

    @abstractmethod
    def exists(self, key: str) -> bool:
        """Check whether an object exists in storage."""

    @abstractmethod
    def health_check(self) -> bool:
        """Verify storage backend connectivity."""

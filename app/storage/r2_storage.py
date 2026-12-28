import hashlib
from typing import Any, Optional

import boto3
from botocore.config import Config
from botocore.exceptions import ClientError

from app.storage.base import ObjectStorageService, StorageConfigurationError, StoredObject


class CloudflareR2StorageService(ObjectStorageService):
    """Cloudflare R2 S3-compatible private object storage implementation."""

    provider_name = "r2"

    def __init__(
        self,
        bucket_name: str,
        access_key_id: str,
        secret_access_key: str,
        endpoint_url: Optional[str] = None,
        account_id: Optional[str] = None,
        client: Optional[Any] = None,
    ):
        resolved_endpoint = (endpoint_url or "").strip()
        if not resolved_endpoint and account_id:
            resolved_endpoint = f"https://{account_id.strip()}.r2.cloudflarestorage.com"

        if not bucket_name or not access_key_id or not secret_access_key or not resolved_endpoint:
            raise StorageConfigurationError(
                "Cloudflare R2 requires R2_BUCKET_NAME, R2_ACCESS_KEY_ID, "
                "R2_SECRET_ACCESS_KEY, and R2_ACCOUNT_ID (or R2_ENDPOINT_URL)."
            )

        self.bucket_name = bucket_name.strip()
        self.endpoint_url = resolved_endpoint
        self._client = client or boto3.client(
            "s3",
            endpoint_url=self.endpoint_url,
            aws_access_key_id=access_key_id.strip(),
            aws_secret_access_key=secret_access_key.strip(),
            region_name="auto",
            config=Config(
                signature_version="s3v4",
                connect_timeout=10,
                read_timeout=30,
                retries={"max_attempts": 3, "mode": "standard"},
            ),
        )

    def upload_bytes(self, key: str, content: bytes, content_type: str) -> StoredObject:
        checksum = hashlib.sha256(content).hexdigest()
        self._client.put_object(
            Bucket=self.bucket_name,
            Key=key,
            Body=content,
            ContentType=content_type,
            Metadata={"sha256": checksum},
        )
        return StoredObject(
            provider=self.provider_name,
            key=key,
            size_bytes=len(content),
            sha256=checksum,
            content_type=content_type,
        )

    def download_bytes(self, key: str) -> bytes:
        response = self._client.get_object(Bucket=self.bucket_name, Key=key)
        return response["Body"].read()

    def generate_signed_url(self, key: str, expires_in: int = 300) -> Optional[str]:
        return self._client.generate_presigned_url(
            "get_object",
            Params={"Bucket": self.bucket_name, "Key": key},
            ExpiresIn=max(60, min(3600, int(expires_in))),
        )

    def delete_object(self, key: str) -> None:
        self._client.delete_object(Bucket=self.bucket_name, Key=key)

    def exists(self, key: str) -> bool:
        try:
            self._client.head_object(Bucket=self.bucket_name, Key=key)
            return True
        except ClientError:
            return False

    def health_check(self) -> bool:
        try:
            self._client.head_bucket(Bucket=self.bucket_name)
            return True
        except Exception:
            return False

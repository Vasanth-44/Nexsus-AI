import hashlib
import re
import uuid
from pathlib import Path
from typing import Dict, List, Optional

from app.db.session import get_db_session
from app.repositories.document_repository import DocumentRepository
from app.storage.base import StoredObject
from app.storage.factory import get_object_storage


def _sanitize_segment(value: str, fallback: str = "default") -> str:
    cleaned = re.sub(r"[^A-Za-z0-9._-]", "_", value).strip("._")
    return cleaned or fallback


def build_storage_key(user_id: str, doc_id: str, filename: str) -> str:
    safe_name = Path(filename).name
    if not safe_name:
        raise ValueError("Invalid filename.")
    safe_user = _sanitize_segment(user_id, "default_user")
    return f"{safe_user}/{doc_id}/{safe_name}"


def save_document_object(
    filename: str,
    content: bytes,
    user_id: str,
    doc_id: str,
    content_type: str = "application/octet-stream",
) -> StoredObject:
    key = build_storage_key(user_id=user_id, doc_id=doc_id, filename=filename)
    storage = get_object_storage()
    return storage.upload_bytes(key=key, content=content, content_type=content_type)


def save_document(
    filename: str,
    content: bytes,
    user_id: str = "default_user",
    doc_id: Optional[str] = None,
) -> str:
    """Compatibility helper that stores document bytes via configured ObjectStorageService."""
    did = doc_id or uuid.uuid4().hex
    stored = save_document_object(filename=filename, content=content, user_id=user_id, doc_id=did)
    return stored.key


def delete_stored_object(storage_key: str) -> None:
    if not storage_key:
        return
    get_object_storage().delete_object(storage_key)


def delete_document_file(file_path: str) -> None:
    delete_stored_object(file_path)


def download_document_bytes(storage_key: str) -> bytes:
    return get_object_storage().download_bytes(storage_key)


def get_document_signed_url(storage_key: str, expires_in: int = 300) -> Optional[str]:
    return get_object_storage().generate_signed_url(storage_key, expires_in=expires_in)


def create_document_record(
    doc_id: str,
    user_id: str,
    filename: str,
    file_path: str,
    size_bytes: int,
    chunks: int,
    storage_provider: str = "local",
    mime_type: str = "application/octet-stream",
    sha256: str = "",
    status: str = "completed",
) -> Dict[str, object]:
    with get_db_session() as session:
        return DocumentRepository(session).create(
            doc_id=doc_id,
            user_id=user_id,
            filename=filename,
            storage_provider=storage_provider,
            storage_key=file_path,
            mime_type=mime_type,
            size_bytes=size_bytes,
            sha256=sha256,
            chunks=chunks,
            status=status,
        )


def mark_document_completed(user_id: str, doc_id: str, chunks: int) -> Optional[Dict[str, object]]:
    with get_db_session() as session:
        return DocumentRepository(session).mark_completed(
            user_id=user_id, doc_id=doc_id, chunks=chunks
        )


def list_documents_for_user(
    user_id: str, limit: int = 50, offset: int = 0
) -> List[Dict[str, object]]:
    with get_db_session() as session:
        return DocumentRepository(session).list_for_user(
            user_id=user_id, limit=limit, offset=offset
        )


def get_document_record(user_id: str, doc_id: str) -> Optional[Dict[str, object]]:
    with get_db_session() as session:
        return DocumentRepository(session).get_for_user(user_id=user_id, doc_id=doc_id)


def compute_sha256(content: bytes) -> str:
    return hashlib.sha256(content).hexdigest()


def find_duplicate_document(user_id: str, sha256: str) -> Optional[Dict[str, object]]:
    with get_db_session() as session:
        return DocumentRepository(session).find_by_sha256(user_id=user_id, sha256=sha256)


def delete_document_record(user_id: str, doc_id: str) -> bool:
    with get_db_session() as session:
        return DocumentRepository(session).delete_for_user(user_id=user_id, doc_id=doc_id)

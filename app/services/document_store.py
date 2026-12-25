import os
import re
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, List, Optional

from app.services.database import get_connection, get_data_dir


def get_upload_dir() -> Path:
    override = os.getenv("UPLOAD_DIR")
    upload_dir = Path(override) if override else (get_data_dir() / "uploads")
    upload_dir.mkdir(parents=True, exist_ok=True)
    return upload_dir


def _sanitize_segment(value: str, fallback: str = "default") -> str:
    cleaned = re.sub(r"[^A-Za-z0-9._-]", "_", value).strip("._")
    return cleaned or fallback


def save_document(
    filename: str,
    content: bytes,
    user_id: str = "default_user",
    doc_id: Optional[str] = None,
) -> str:
    safe_name = Path(filename).name
    if not safe_name:
        raise ValueError("Invalid filename.")

    safe_user = _sanitize_segment(user_id, "default_user")
    prefix = doc_id or uuid.uuid4().hex[:12]
    user_dir = get_upload_dir() / safe_user
    user_dir.mkdir(parents=True, exist_ok=True)

    file_path = user_dir / f"{prefix}_{safe_name}"
    file_path.write_bytes(content)

    return str(file_path)


def delete_document_file(file_path: str) -> None:
    if not file_path:
        return
    path = Path(file_path)
    if path.exists() and path.is_file():
        path.unlink()


def create_document_record(
    doc_id: str,
    user_id: str,
    filename: str,
    file_path: str,
    size_bytes: int,
    chunks: int,
) -> Dict[str, object]:
    uploaded_at = datetime.now(timezone.utc).isoformat()
    conn = get_connection()
    try:
        cursor = conn.cursor()
        cursor.execute(
            """
            INSERT INTO documents (id, user_id, filename, file_path, size_bytes, chunks, uploaded_at)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (doc_id, user_id, filename, file_path, size_bytes, chunks, uploaded_at),
        )
        conn.commit()
    finally:
        conn.close()

    return {
        "id": doc_id,
        "user_id": user_id,
        "filename": filename,
        "size": size_bytes,
        "chunks": chunks,
        "uploaded_at": uploaded_at,
    }


def list_documents_for_user(user_id: str) -> List[Dict[str, object]]:
    conn = get_connection()
    try:
        cursor = conn.cursor()
        cursor.execute(
            """
            SELECT id, user_id, filename, size_bytes, chunks, uploaded_at
            FROM documents
            WHERE user_id = ?
            ORDER BY uploaded_at DESC
            """,
            (user_id,),
        )
        rows = cursor.fetchall()
    finally:
        conn.close()

    return [
        {
            "id": row[0],
            "user_id": row[1],
            "filename": row[2],
            "size": row[3],
            "chunks": row[4],
            "uploaded_at": row[5],
        }
        for row in rows
    ]


def get_document_record(user_id: str, doc_id: str) -> Optional[Dict[str, object]]:
    conn = get_connection()
    try:
        cursor = conn.cursor()
        cursor.execute(
            """
            SELECT id, user_id, filename, file_path, size_bytes, chunks, uploaded_at
            FROM documents
            WHERE id = ? AND user_id = ?
            """,
            (doc_id, user_id),
        )
        row = cursor.fetchone()
    finally:
        conn.close()

    if not row:
        return None

    return {
        "id": row[0],
        "user_id": row[1],
        "filename": row[2],
        "file_path": row[3],
        "size": row[4],
        "chunks": row[5],
        "uploaded_at": row[6],
    }


def delete_document_record(user_id: str, doc_id: str) -> bool:
    conn = get_connection()
    try:
        cursor = conn.cursor()
        cursor.execute(
            "DELETE FROM documents WHERE id = ? AND user_id = ?",
            (doc_id, user_id),
        )
        deleted = cursor.rowcount > 0
        conn.commit()
        return deleted
    finally:
        conn.close()
import uuid
from typing import Dict, List, Optional

from sqlalchemy import delete, desc, select
from sqlalchemy.orm import Session

from app.db.models import DocumentModel, DocumentProcessingJobModel, utc_now_iso


class DocumentRepository:
    def __init__(self, session: Session):
        self.session = session

    def create(
        self,
        doc_id: str,
        user_id: str,
        filename: str,
        storage_provider: str,
        storage_key: str,
        mime_type: str,
        size_bytes: int,
        sha256: str,
        chunks: int,
        status: str = "completed",
        uploaded_at: Optional[str] = None,
    ) -> Dict[str, object]:
        now = uploaded_at or utc_now_iso()
        model = DocumentModel(
            id=doc_id,
            user_id=user_id,
            filename=filename,
            storage_provider=storage_provider,
            storage_key=storage_key,
            mime_type=mime_type,
            size_bytes=size_bytes,
            sha256=sha256,
            chunks=chunks,
            status=status,
            uploaded_at=now,
            updated_at=now,
        )
        self.session.add(model)

        job = DocumentProcessingJobModel(
            id=f"job_{uuid.uuid4().hex[:16]}",
            document_id=doc_id,
            user_id=user_id,
            status=status,
            attempts=1,
            created_at=now,
            updated_at=now,
        )
        self.session.add(job)
        self.session.flush()

        return {
            "id": model.id,
            "user_id": model.user_id,
            "filename": model.filename,
            "storage_provider": model.storage_provider,
            "size": model.size_bytes,
            "sha256": model.sha256,
            "chunks": model.chunks,
            "status": model.status,
            "uploaded_at": model.uploaded_at,
        }

    def mark_completed(self, user_id: str, doc_id: str, chunks: int) -> Optional[Dict[str, object]]:
        now = utc_now_iso()
        model = self.session.scalar(
            select(DocumentModel).where(
                DocumentModel.id == doc_id,
                DocumentModel.user_id == user_id,
            )
        )
        if not model:
            return None
        model.chunks = chunks
        model.status = "completed"
        model.updated_at = now

        job = self.session.scalar(
            select(DocumentProcessingJobModel).where(
                DocumentProcessingJobModel.document_id == doc_id,
                DocumentProcessingJobModel.user_id == user_id,
            )
        )
        if job is not None:
            job.status = "completed"
            job.updated_at = now

        self.session.flush()
        return {
            "id": model.id,
            "user_id": model.user_id,
            "filename": model.filename,
            "storage_provider": model.storage_provider,
            "size": model.size_bytes,
            "sha256": model.sha256,
            "chunks": model.chunks,
            "status": model.status,
            "uploaded_at": model.uploaded_at,
        }

    def list_for_user(
        self,
        user_id: str,
        limit: int = 50,
        offset: int = 0,
    ) -> List[Dict[str, object]]:
        stmt = (
            select(DocumentModel)
            .where(DocumentModel.user_id == user_id)
            .order_by(desc(DocumentModel.uploaded_at))
            .offset(max(0, offset))
            .limit(max(1, min(100, limit)))
        )
        rows = list(self.session.scalars(stmt).all())
        return [
            {
                "id": row.id,
                "user_id": row.user_id,
                "filename": row.filename,
                "storage_provider": row.storage_provider,
                "size": row.size_bytes,
                "sha256": row.sha256,
                "chunks": row.chunks,
                "status": row.status,
                "uploaded_at": row.uploaded_at,
            }
            for row in rows
        ]

    def get_for_user(self, user_id: str, doc_id: str) -> Optional[Dict[str, object]]:
        row = self.session.scalar(
            select(DocumentModel).where(
                DocumentModel.id == doc_id,
                DocumentModel.user_id == user_id,
            )
        )
        if not row:
            return None
        return {
            "id": row.id,
            "user_id": row.user_id,
            "filename": row.filename,
            "storage_provider": row.storage_provider,
            "storage_key": row.storage_key,
            "file_path": row.storage_key,
            "mime_type": row.mime_type,
            "size": row.size_bytes,
            "sha256": row.sha256,
            "chunks": row.chunks,
            "status": row.status,
            "uploaded_at": row.uploaded_at,
        }

    def delete_for_user(self, user_id: str, doc_id: str) -> bool:
        deleted = self.session.execute(
            delete(DocumentModel).where(
                DocumentModel.id == doc_id,
                DocumentModel.user_id == user_id,
            )
        ).rowcount
        self.session.flush()
        return bool(deleted and deleted > 0)

    def find_by_sha256(self, user_id: str, sha256: str) -> Optional[Dict[str, object]]:
        if not sha256:
            return None
        row = self.session.scalar(
            select(DocumentModel).where(
                DocumentModel.user_id == user_id,
                DocumentModel.sha256 == sha256,
                DocumentModel.status == "completed",
            )
        )
        if not row:
            return None
        return {
            "id": row.id,
            "user_id": row.user_id,
            "filename": row.filename,
            "storage_provider": row.storage_provider,
            "size": row.size_bytes,
            "sha256": row.sha256,
            "chunks": row.chunks,
            "status": row.status,
            "uploaded_at": row.uploaded_at,
        }

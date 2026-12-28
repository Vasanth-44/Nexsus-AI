import json
import math
from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Any, Dict, List, Optional

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.db.models import EMBEDDING_DIMENSIONS, DocumentChunkModel, utc_now_iso


@dataclass(frozen=True)
class DocumentChunkInput:
    chunk_id: str
    chunk_index: int
    content: str
    metadata: Dict[str, Any]
    embedding: List[float]


@dataclass(frozen=True)
class RetrievedChunk:
    chunk_id: str
    document_id: str
    user_id: str
    content: str
    metadata: Dict[str, Any]
    score: float


def _cosine_similarity(a: List[float], b: List[float]) -> float:
    if len(a) != len(b):
        raise ValueError(f"Embedding dimension mismatch: expected {len(a)}, got {len(b)}.")
    dot = sum(x * y for x, y in zip(a, b))
    norm_a = math.sqrt(sum(x * x for x in a))
    norm_b = math.sqrt(sum(y * y for y in b))
    if norm_a == 0.0 or norm_b == 0.0:
        return 0.0
    return dot / (norm_a * norm_b)


class VectorRepository(ABC):
    @abstractmethod
    def add_chunks(
        self,
        user_id: str,
        document_id: str,
        chunks: List[DocumentChunkInput],
    ) -> int:
        """Insert embedded document chunks for a user and document."""

    @abstractmethod
    def similarity_search(
        self,
        user_id: str,
        query_embedding: List[float],
        k: int = 4,
        document_id: Optional[str] = None,
    ) -> List[RetrievedChunk]:
        """Return top-k most similar chunks scoped strictly to user_id."""

    @abstractmethod
    def delete_by_document(self, user_id: str, document_id: str) -> int:
        """Remove all chunks belonging to (user_id, document_id)."""


class PgVectorRepository(VectorRepository):
    """PostgreSQL pgvector repository with transparent SQLite fallback for offline tests."""

    def __init__(self, session: Session, dimensions: int = EMBEDDING_DIMENSIONS):
        self.session = session
        self.dimensions = dimensions

    def _validate_embedding(self, embedding: List[float]) -> None:
        if len(embedding) != self.dimensions:
            raise ValueError(
                f"Embedding dimension mismatch: expected {self.dimensions}, got {len(embedding)}."
            )

    def add_chunks(
        self,
        user_id: str,
        document_id: str,
        chunks: List[DocumentChunkInput],
    ) -> int:
        now = utc_now_iso()
        for chunk in chunks:
            self._validate_embedding(chunk.embedding)
            metadata = {**chunk.metadata, "user_id": user_id, "doc_id": document_id}
            self.session.add(
                DocumentChunkModel(
                    id=chunk.chunk_id,
                    document_id=document_id,
                    user_id=user_id,
                    chunk_index=chunk.chunk_index,
                    content=chunk.content,
                    metadata_json=json.dumps(metadata),
                    embedding=[float(v) for v in chunk.embedding],
                    created_at=now,
                )
            )
        self.session.flush()
        return len(chunks)

    def similarity_search(
        self,
        user_id: str,
        query_embedding: List[float],
        k: int = 4,
        document_id: Optional[str] = None,
    ) -> List[RetrievedChunk]:
        self._validate_embedding(query_embedding)
        top_k = max(1, min(50, int(k)))
        dialect_name = self.session.bind.dialect.name if self.session.bind else "sqlite"

        if dialect_name == "postgresql":
            distance_expr = DocumentChunkModel.embedding.cosine_distance(query_embedding)
            stmt = select(DocumentChunkModel, distance_expr.label("distance")).where(
                DocumentChunkModel.user_id == user_id
            )
            if document_id:
                stmt = stmt.where(DocumentChunkModel.document_id == document_id)
            stmt = stmt.order_by(distance_expr).limit(top_k)
            rows = self.session.execute(stmt).all()
            return [
                RetrievedChunk(
                    chunk_id=row[0].id,
                    document_id=row[0].document_id,
                    user_id=row[0].user_id,
                    content=row[0].content,
                    metadata=json.loads(row[0].metadata_json or "{}"),
                    score=max(0.0, 1.0 - float(row[1])),
                )
                for row in rows
            ]

        stmt = select(DocumentChunkModel).where(DocumentChunkModel.user_id == user_id)
        if document_id:
            stmt = stmt.where(DocumentChunkModel.document_id == document_id)
        candidates = list(self.session.scalars(stmt).all())

        scored: List[RetrievedChunk] = []
        for row in candidates:
            score = _cosine_similarity(query_embedding, list(row.embedding))
            scored.append(
                RetrievedChunk(
                    chunk_id=row.id,
                    document_id=row.document_id,
                    user_id=row.user_id,
                    content=row.content,
                    metadata=json.loads(row.metadata_json or "{}"),
                    score=score,
                )
            )
        scored.sort(key=lambda item: item.score, reverse=True)
        return scored[:top_k]

    def delete_by_document(self, user_id: str, document_id: str) -> int:
        deleted = self.session.execute(
            delete(DocumentChunkModel).where(
                DocumentChunkModel.user_id == user_id,
                DocumentChunkModel.document_id == document_id,
            )
        ).rowcount
        self.session.flush()
        return int(deleted or 0)

import json
from datetime import datetime, timezone
from typing import Any, List, Optional

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship
from sqlalchemy.types import TypeDecorator

EMBEDDING_DIMENSIONS = 384


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


class EmbeddingVector(TypeDecorator):
    """Stores 384-dim vectors as native pgvector on PostgreSQL and JSON text on SQLite."""

    impl = Text
    cache_ok = True

    def __init__(self, dimensions: int = EMBEDDING_DIMENSIONS):
        super().__init__()
        self.dimensions = dimensions

    def load_dialect_impl(self, dialect):
        if dialect.name == "postgresql":
            from pgvector.sqlalchemy import Vector

            return dialect.type_descriptor(Vector(self.dimensions))
        return dialect.type_descriptor(Text())

    def process_bind_param(self, value: Optional[List[float]], dialect) -> Any:
        if value is None:
            return None
        if len(value) != self.dimensions:
            raise ValueError(
                f"Embedding dimension mismatch: expected {self.dimensions}, got {len(value)}."
            )
        if dialect.name == "postgresql":
            return [float(x) for x in value]
        return json.dumps([float(x) for x in value])

    def process_result_value(self, value: Any, dialect) -> Optional[List[float]]:
        if value is None:
            return None
        if isinstance(value, str):
            return [float(x) for x in json.loads(value)]
        return [float(x) for x in value]


class Base(DeclarativeBase):
    pass


class UserModel(Base):
    __tablename__ = "users"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    email: Mapped[str] = mapped_column(String(254), unique=True, nullable=False)
    full_name: Mapped[str] = mapped_column(String(120), default="", nullable=False)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    created_at: Mapped[str] = mapped_column(String(64), default=utc_now_iso, nullable=False)
    updated_at: Mapped[str] = mapped_column(String(64), default=utc_now_iso, nullable=False)

    threads: Mapped[List["ConversationThreadModel"]] = relationship(
        back_populates="user", cascade="all, delete-orphan"
    )
    roadmaps: Mapped[List["RoadmapModel"]] = relationship(
        back_populates="user", cascade="all, delete-orphan"
    )
    progress_items: Mapped[List["UserProgressModel"]] = relationship(
        back_populates="user", cascade="all, delete-orphan"
    )
    documents: Mapped[List["DocumentModel"]] = relationship(
        back_populates="user", cascade="all, delete-orphan"
    )

    __table_args__ = (Index("idx_users_email", "email"),)


class ConversationThreadModel(Base):
    __tablename__ = "conversation_threads"

    user_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    thread_id: Mapped[str] = mapped_column(String(128), primary_key=True)
    title: Mapped[str] = mapped_column(String(200), nullable=False, default="New Conversation")
    is_pinned: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    is_archived: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    created_at: Mapped[str] = mapped_column(String(64), default=utc_now_iso, nullable=False)
    updated_at: Mapped[str] = mapped_column(String(64), default=utc_now_iso, nullable=False)

    user: Mapped["UserModel"] = relationship(back_populates="threads")
    messages: Mapped[List["ConversationMessageModel"]] = relationship(
        back_populates="thread",
        cascade="all, delete-orphan",
        order_by="ConversationMessageModel.id",
    )

    __table_args__ = (Index("idx_threads_user_updated", "user_id", "updated_at"),)


class ConversationMessageModel(Base):
    __tablename__ = "conversation_messages"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[str] = mapped_column(String(64), nullable=False)
    thread_id: Mapped[str] = mapped_column(String(128), nullable=False)
    role: Mapped[str] = mapped_column(String(32), nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    agent_type: Mapped[str] = mapped_column(String(64), default="", nullable=False)
    feedback: Mapped[Optional[str]] = mapped_column(String(16), nullable=True)
    created_at: Mapped[str] = mapped_column(String(64), default=utc_now_iso, nullable=False)

    thread: Mapped["ConversationThreadModel"] = relationship(back_populates="messages")

    __table_args__ = (
        ForeignKeyConstraint(
            ["user_id", "thread_id"],
            ["conversation_threads.user_id", "conversation_threads.thread_id"],
            ondelete="CASCADE",
        ),
        Index("idx_conversation_user_thread", "user_id", "thread_id", "id"),
    )


class RoadmapModel(Base):
    __tablename__ = "roadmaps"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    user_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    goal: Mapped[str] = mapped_column(Text, nullable=False)
    current_level: Mapped[str] = mapped_column(String(120), nullable=False)
    skill_gaps_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    roadmap_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    phases_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    projects_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    next_steps_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    created_at: Mapped[str] = mapped_column(String(64), default=utc_now_iso, nullable=False)
    updated_at: Mapped[str] = mapped_column(String(64), default=utc_now_iso, nullable=False)

    user: Mapped["UserModel"] = relationship(back_populates="roadmaps")
    milestones: Mapped[List["RoadmapMilestoneModel"]] = relationship(
        back_populates="roadmap",
        cascade="all, delete-orphan",
        order_by="RoadmapMilestoneModel.sort_order",
    )

    __table_args__ = (Index("idx_roadmaps_user_updated", "user_id", "updated_at"),)


class RoadmapMilestoneModel(Base):
    __tablename__ = "roadmap_milestones"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    roadmap_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("roadmaps.id", ondelete="CASCADE"), nullable=False
    )
    user_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    milestone_id: Mapped[str] = mapped_column(String(128), nullable=False)
    phase_id: Mapped[str] = mapped_column(String(128), nullable=False)
    phase_title: Mapped[str] = mapped_column(String(255), nullable=False, default="")
    title: Mapped[str] = mapped_column(Text, nullable=False)
    completed: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    skill_name: Mapped[Optional[str]] = mapped_column(String(160), nullable=True)
    sort_order: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    created_at: Mapped[str] = mapped_column(String(64), default=utc_now_iso, nullable=False)
    updated_at: Mapped[str] = mapped_column(String(64), default=utc_now_iso, nullable=False)

    roadmap: Mapped["RoadmapModel"] = relationship(back_populates="milestones")

    __table_args__ = (
        UniqueConstraint("roadmap_id", "milestone_id", name="uq_roadmap_milestone"),
        Index("idx_milestones_user_roadmap", "user_id", "roadmap_id"),
    )


class UserProgressModel(Base):
    __tablename__ = "user_progress"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    item_type: Mapped[str] = mapped_column(String(32), nullable=False)
    item_name: Mapped[str] = mapped_column(String(200), nullable=False)
    progress: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="not_started")
    created_at: Mapped[str] = mapped_column(String(64), default=utc_now_iso, nullable=False)
    updated_at: Mapped[str] = mapped_column(String(64), default=utc_now_iso, nullable=False)

    user: Mapped["UserModel"] = relationship(back_populates="progress_items")

    __table_args__ = (
        UniqueConstraint("user_id", "item_type", "item_name", name="uq_user_progress_item"),
        CheckConstraint("progress >= 0 AND progress <= 100", name="ck_progress_range"),
        Index("idx_user_progress_user_type", "user_id", "item_type"),
    )


class DocumentModel(Base):
    __tablename__ = "documents"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    user_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    filename: Mapped[str] = mapped_column(String(255), nullable=False)
    storage_provider: Mapped[str] = mapped_column(String(32), nullable=False, default="local")
    storage_key: Mapped[str] = mapped_column(Text, nullable=False)
    mime_type: Mapped[str] = mapped_column(String(120), nullable=False, default="application/octet-stream")
    size_bytes: Mapped[int] = mapped_column(Integer, nullable=False)
    sha256: Mapped[str] = mapped_column(String(64), nullable=False, default="")
    chunks: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="completed")
    uploaded_at: Mapped[str] = mapped_column(String(64), default=utc_now_iso, nullable=False)
    updated_at: Mapped[str] = mapped_column(String(64), default=utc_now_iso, nullable=False)

    user: Mapped["UserModel"] = relationship(back_populates="documents")
    chunk_rows: Mapped[List["DocumentChunkModel"]] = relationship(
        back_populates="document", cascade="all, delete-orphan"
    )
    jobs: Mapped[List["DocumentProcessingJobModel"]] = relationship(
        back_populates="document", cascade="all, delete-orphan"
    )

    __table_args__ = (Index("idx_documents_user", "user_id", "uploaded_at"),)


class DocumentChunkModel(Base):
    __tablename__ = "document_chunks"

    id: Mapped[str] = mapped_column(String(96), primary_key=True)
    document_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("documents.id", ondelete="CASCADE"), nullable=False
    )
    user_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    chunk_index: Mapped[int] = mapped_column(Integer, nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    metadata_json: Mapped[str] = mapped_column(Text, nullable=False, default="{}")
    embedding: Mapped[List[float]] = mapped_column(
        EmbeddingVector(EMBEDDING_DIMENSIONS), nullable=False
    )
    created_at: Mapped[str] = mapped_column(String(64), default=utc_now_iso, nullable=False)

    document: Mapped["DocumentModel"] = relationship(back_populates="chunk_rows")

    __table_args__ = (
        Index("idx_chunks_user_doc", "user_id", "document_id", "chunk_index"),
    )


class DocumentProcessingJobModel(Base):
    __tablename__ = "document_processing_jobs"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    document_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("documents.id", ondelete="CASCADE"), nullable=False
    )
    user_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="completed")
    attempts: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    error_message: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    created_at: Mapped[str] = mapped_column(String(64), default=utc_now_iso, nullable=False)
    updated_at: Mapped[str] = mapped_column(String(64), default=utc_now_iso, nullable=False)

    document: Mapped["DocumentModel"] = relationship(back_populates="jobs")

    __table_args__ = (Index("idx_doc_jobs_user_status", "user_id", "status"),)


class AuditLogModel(Base):
    __tablename__ = "audit_logs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    action: Mapped[str] = mapped_column(String(100), nullable=False)
    resource_type: Mapped[str] = mapped_column(String(64), nullable=False)
    resource_id: Mapped[str] = mapped_column(String(128), nullable=False, default="")
    correlation_id: Mapped[str] = mapped_column(String(64), nullable=False, default="")
    ip_address: Mapped[str] = mapped_column(String(64), nullable=False, default="")
    metadata_json: Mapped[str] = mapped_column(Text, nullable=False, default="{}")
    created_at: Mapped[str] = mapped_column(String(64), default=utc_now_iso, nullable=False)

    __table_args__ = (Index("idx_audit_user_created", "user_id", "created_at"),)

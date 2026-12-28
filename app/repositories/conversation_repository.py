import uuid
from typing import Dict, List, Optional

from sqlalchemy import delete, desc, func, select
from sqlalchemy.orm import Session

from app.db.models import ConversationMessageModel, ConversationThreadModel, utc_now_iso


def _default_title_from_text(text: str) -> str:
    clean = " ".join(text.strip().split())
    if not clean:
        return "New Conversation"
    if len(clean) <= 48:
        return clean
    return f"{clean[:45].rstrip()}..."


class ConversationRepository:
    def __init__(self, session: Session):
        self.session = session

    def create_thread(
        self,
        user_id: str,
        title: Optional[str] = None,
        thread_id: Optional[str] = None,
    ) -> Dict[str, object]:
        now = utc_now_iso()
        tid = (thread_id or "").strip() or f"nexus-thread-{uuid.uuid4().hex[:12]}"
        clean_title = (title or "").strip() or "New Conversation"

        existing = self.session.get(ConversationThreadModel, (user_id, tid))
        if existing is None:
            existing = ConversationThreadModel(
                user_id=user_id,
                thread_id=tid,
                title=clean_title,
                is_pinned=False,
                is_archived=False,
                created_at=now,
                updated_at=now,
            )
            self.session.add(existing)
            self.session.flush()

        return {
            "thread_id": existing.thread_id,
            "user_id": existing.user_id,
            "title": existing.title,
            "is_pinned": existing.is_pinned,
            "is_archived": existing.is_archived,
            "created_at": existing.created_at,
            "updated_at": existing.updated_at,
            "message_count": 0,
            "last_message": "",
        }

    def ensure_thread(
        self,
        user_id: str,
        thread_id: str,
        first_message_text: str = "",
    ) -> ConversationThreadModel:
        now = utc_now_iso()
        title = _default_title_from_text(first_message_text)
        thread = self.session.get(ConversationThreadModel, (user_id, thread_id))
        if thread is None:
            thread = ConversationThreadModel(
                user_id=user_id,
                thread_id=thread_id,
                title=title,
                is_pinned=False,
                is_archived=False,
                created_at=now,
                updated_at=now,
            )
            self.session.add(thread)
        else:
            if thread.title == "New Conversation" and first_message_text.strip():
                thread.title = title
            thread.updated_at = now
        self.session.flush()
        return thread

    def list_threads(
        self,
        user_id: str,
        query: Optional[str] = None,
        include_archived: bool = False,
        limit: int = 50,
        offset: int = 0,
    ) -> List[Dict[str, object]]:
        stmt = (
            select(ConversationThreadModel)
            .where(ConversationThreadModel.user_id == user_id)
            .order_by(
                desc(ConversationThreadModel.is_pinned),
                desc(ConversationThreadModel.updated_at),
            )
        )
        if not include_archived:
            stmt = stmt.where(ConversationThreadModel.is_archived.is_(False))
        if query and query.strip():
            pattern = f"%{query.strip()}%"
            stmt = stmt.where(ConversationThreadModel.title.ilike(pattern))

        stmt = stmt.offset(max(0, offset)).limit(max(1, min(100, limit)))
        threads = list(self.session.scalars(stmt).all())

        results: List[Dict[str, object]] = []
        for thread in threads:
            count = self.session.scalar(
                select(func.count(ConversationMessageModel.id)).where(
                    ConversationMessageModel.user_id == user_id,
                    ConversationMessageModel.thread_id == thread.thread_id,
                )
            ) or 0
            last_msg = self.session.scalar(
                select(ConversationMessageModel.content)
                .where(
                    ConversationMessageModel.user_id == user_id,
                    ConversationMessageModel.thread_id == thread.thread_id,
                )
                .order_by(desc(ConversationMessageModel.id))
                .limit(1)
            )
            results.append(
                {
                    "thread_id": thread.thread_id,
                    "user_id": thread.user_id,
                    "title": thread.title,
                    "is_pinned": thread.is_pinned,
                    "is_archived": thread.is_archived,
                    "created_at": thread.created_at,
                    "updated_at": thread.updated_at,
                    "message_count": int(count),
                    "last_message": (last_msg or "")[:120],
                }
            )
        return results

    def update_thread(
        self,
        user_id: str,
        thread_id: str,
        title: Optional[str] = None,
        is_pinned: Optional[bool] = None,
        is_archived: Optional[bool] = None,
    ) -> Optional[Dict[str, object]]:
        thread = self.session.get(ConversationThreadModel, (user_id, thread_id))
        if thread is None:
            return None

        if title is not None:
            clean_title = title.strip()
            if not clean_title:
                raise ValueError("Conversation title cannot be empty.")
            thread.title = clean_title
        if is_pinned is not None:
            thread.is_pinned = is_pinned
        if is_archived is not None:
            thread.is_archived = is_archived

        thread.updated_at = utc_now_iso()
        self.session.flush()
        items = self.list_threads(user_id, include_archived=True, limit=100)
        return next((item for item in items if item["thread_id"] == thread_id), None)

    def append_message(
        self,
        user_id: str,
        thread_id: str,
        role: str,
        content: str,
        agent_type: str = "",
    ) -> Dict[str, str]:
        now = utc_now_iso()
        if role == "user":
            self.ensure_thread(user_id, thread_id, first_message_text=content)
        else:
            self.ensure_thread(user_id, thread_id)

        msg = ConversationMessageModel(
            user_id=user_id,
            thread_id=thread_id,
            role=role,
            content=content,
            agent_type=agent_type,
            created_at=now,
        )
        self.session.add(msg)
        self.session.flush()

        return {
            "id": f"msg-{msg.id}",
            "role": msg.role,
            "content": msg.content,
            "agent_type": msg.agent_type or "",
            "createdAt": msg.created_at,
        }

    def get_messages(
        self,
        user_id: str,
        thread_id: str,
        limit: int = 200,
        offset: int = 0,
    ) -> List[Dict[str, str]]:
        stmt = (
            select(ConversationMessageModel)
            .where(
                ConversationMessageModel.user_id == user_id,
                ConversationMessageModel.thread_id == thread_id,
            )
            .order_by(ConversationMessageModel.id.asc())
            .offset(max(0, offset))
            .limit(max(1, min(500, limit)))
        )
        rows = list(self.session.scalars(stmt).all())
        return [
            {
                "id": f"msg-{row.id}",
                "role": row.role,
                "content": row.content,
                "agent_type": row.agent_type or "",
                "createdAt": row.created_at,
            }
            for row in rows
        ]

    def delete_thread(self, user_id: str, thread_id: str) -> int:
        deleted_msgs = self.session.execute(
            delete(ConversationMessageModel).where(
                ConversationMessageModel.user_id == user_id,
                ConversationMessageModel.thread_id == thread_id,
            )
        ).rowcount or 0
        self.session.execute(
            delete(ConversationThreadModel).where(
                ConversationThreadModel.user_id == user_id,
                ConversationThreadModel.thread_id == thread_id,
            )
        )
        self.session.flush()
        return int(deleted_msgs)

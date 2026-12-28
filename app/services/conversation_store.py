from typing import Dict, List, Optional

from app.db.session import get_db_session
from app.repositories.conversation_repository import ConversationRepository


def create_thread(
    user_id: str,
    title: Optional[str] = None,
    thread_id: Optional[str] = None,
) -> Dict[str, object]:
    with get_db_session() as session:
        return ConversationRepository(session).create_thread(
            user_id=user_id, title=title, thread_id=thread_id
        )


def ensure_thread(
    user_id: str,
    thread_id: str,
    first_message_text: str = "",
) -> None:
    with get_db_session() as session:
        ConversationRepository(session).ensure_thread(
            user_id=user_id, thread_id=thread_id, first_message_text=first_message_text
        )


def list_threads(
    user_id: str,
    query: Optional[str] = None,
    include_archived: bool = False,
    limit: int = 50,
    offset: int = 0,
) -> List[Dict[str, object]]:
    with get_db_session() as session:
        return ConversationRepository(session).list_threads(
            user_id=user_id,
            query=query,
            include_archived=include_archived,
            limit=limit,
            offset=offset,
        )


def rename_thread(user_id: str, thread_id: str, title: str) -> Optional[Dict[str, object]]:
    with get_db_session() as session:
        return ConversationRepository(session).update_thread(
            user_id=user_id, thread_id=thread_id, title=title
        )


def update_thread(
    user_id: str,
    thread_id: str,
    title: Optional[str] = None,
    is_pinned: Optional[bool] = None,
    is_archived: Optional[bool] = None,
) -> Optional[Dict[str, object]]:
    with get_db_session() as session:
        return ConversationRepository(session).update_thread(
            user_id=user_id,
            thread_id=thread_id,
            title=title,
            is_pinned=is_pinned,
            is_archived=is_archived,
        )


def append_message(
    user_id: str,
    thread_id: str,
    role: str,
    content: str,
    agent_type: str = "",
) -> Dict[str, str]:
    with get_db_session() as session:
        return ConversationRepository(session).append_message(
            user_id=user_id,
            thread_id=thread_id,
            role=role,
            content=content,
            agent_type=agent_type,
        )


def get_thread_messages(
    user_id: str,
    thread_id: str,
    limit: int = 200,
    offset: int = 0,
) -> List[Dict[str, str]]:
    with get_db_session() as session:
        return ConversationRepository(session).get_messages(
            user_id=user_id,
            thread_id=thread_id,
            limit=limit,
            offset=offset,
        )


def clear_thread_messages(user_id: str, thread_id: str) -> int:
    with get_db_session() as session:
        return ConversationRepository(session).delete_thread(user_id=user_id, thread_id=thread_id)

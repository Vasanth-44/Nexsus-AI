import uuid
from datetime import datetime, timezone
from typing import Dict, List, Optional

from app.services.database import get_connection


def _default_title_from_text(text: str) -> str:
    clean = " ".join(text.strip().split())
    if not clean:
        return "New Conversation"
    if len(clean) <= 48:
        return clean
    return f"{clean[:45].rstrip()}..."


def create_thread(
    user_id: str,
    title: Optional[str] = None,
    thread_id: Optional[str] = None,
) -> Dict[str, object]:
    now = datetime.now(timezone.utc).isoformat()
    tid = (thread_id or "").strip() or f"nexus-thread-{uuid.uuid4().hex[:12]}"
    clean_title = (title or "").strip() or "New Conversation"

    conn = get_connection()
    try:
        cursor = conn.cursor()
        cursor.execute(
            """
            INSERT INTO conversation_threads (user_id, thread_id, title, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?)
            ON CONFLICT(user_id, thread_id) DO NOTHING
            """,
            (user_id, tid, clean_title, now, now),
        )
        conn.commit()
    finally:
        conn.close()

    return {
        "thread_id": tid,
        "user_id": user_id,
        "title": clean_title,
        "created_at": now,
        "updated_at": now,
        "message_count": 0,
        "last_message": "",
    }


def ensure_thread(
    user_id: str,
    thread_id: str,
    first_message_text: str = "",
) -> None:
    now = datetime.now(timezone.utc).isoformat()
    title = _default_title_from_text(first_message_text)

    conn = get_connection()
    try:
        cursor = conn.cursor()
        cursor.execute(
            """
            SELECT title FROM conversation_threads
            WHERE user_id = ? AND thread_id = ?
            """,
            (user_id, thread_id),
        )
        row = cursor.fetchone()
        if row is None:
            cursor.execute(
                """
                INSERT INTO conversation_threads (user_id, thread_id, title, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?)
                """,
                (user_id, thread_id, title, now, now),
            )
        else:
            existing_title = row[0]
            next_title = (
                title
                if existing_title == "New Conversation" and first_message_text.strip()
                else existing_title
            )
            cursor.execute(
                """
                UPDATE conversation_threads
                SET title = ?, updated_at = ?
                WHERE user_id = ? AND thread_id = ?
                """,
                (next_title, now, user_id, thread_id),
            )
        conn.commit()
    finally:
        conn.close()


def list_threads(user_id: str) -> List[Dict[str, object]]:
    conn = get_connection()
    try:
        cursor = conn.cursor()
        # Backfill any legacy threads from conversation_messages that lack metadata
        cursor.execute(
            """
            SELECT m.thread_id, MIN(m.created_at), MAX(m.created_at), MIN(m.id)
            FROM conversation_messages m
            LEFT JOIN conversation_threads t
              ON t.user_id = m.user_id AND t.thread_id = m.thread_id
            WHERE m.user_id = ? AND t.thread_id IS NULL
            GROUP BY m.thread_id
            """,
            (user_id,),
        )
        missing_rows = cursor.fetchall()
        for tid, min_ts, max_ts, min_id in missing_rows:
            cursor.execute(
                "SELECT content FROM conversation_messages WHERE id = ?",
                (min_id,),
            )
            first_row = cursor.fetchone()
            title = _default_title_from_text(first_row[0] if first_row else "")
            cursor.execute(
                """
                INSERT OR IGNORE INTO conversation_threads (user_id, thread_id, title, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?)
                """,
                (user_id, tid, title, min_ts, max_ts),
            )
        if missing_rows:
            conn.commit()

        cursor.execute(
            """
            SELECT
                t.thread_id,
                t.user_id,
                t.title,
                t.created_at,
                t.updated_at,
                COUNT(m.id) AS message_count,
                COALESCE(
                    (
                        SELECT content
                        FROM conversation_messages m2
                        WHERE m2.user_id = t.user_id AND m2.thread_id = t.thread_id
                        ORDER BY m2.id DESC
                        LIMIT 1
                    ),
                    ''
                ) AS last_message
            FROM conversation_threads t
            LEFT JOIN conversation_messages m
              ON m.user_id = t.user_id AND m.thread_id = t.thread_id
            WHERE t.user_id = ?
            GROUP BY t.user_id, t.thread_id, t.title, t.created_at, t.updated_at
            ORDER BY t.updated_at DESC
            """,
            (user_id,),
        )
        rows = cursor.fetchall()
    finally:
        conn.close()

    return [
        {
            "thread_id": row[0],
            "user_id": row[1],
            "title": row[2],
            "created_at": row[3],
            "updated_at": row[4],
            "message_count": row[5],
            "last_message": row[6][:120] if row[6] else "",
        }
        for row in rows
    ]


def rename_thread(user_id: str, thread_id: str, title: str) -> Optional[Dict[str, object]]:
    clean_title = title.strip()
    if not clean_title:
        raise ValueError("Conversation title cannot be empty.")

    now = datetime.now(timezone.utc).isoformat()
    conn = get_connection()
    try:
        cursor = conn.cursor()
        cursor.execute(
            """
            UPDATE conversation_threads
            SET title = ?, updated_at = ?
            WHERE user_id = ? AND thread_id = ?
            """,
            (clean_title, now, user_id, thread_id),
        )
        updated = cursor.rowcount > 0
        conn.commit()
    finally:
        conn.close()

    if not updated:
        return None

    threads = list_threads(user_id)
    return next((t for t in threads if t["thread_id"] == thread_id), None)


def append_message(
    user_id: str,
    thread_id: str,
    role: str,
    content: str,
    agent_type: str = "",
) -> Dict[str, str]:
    created_at = datetime.now(timezone.utc).isoformat()
    if role == "user":
        ensure_thread(user_id, thread_id, first_message_text=content)
    else:
        ensure_thread(user_id, thread_id)

    conn = get_connection()
    try:
        cursor = conn.cursor()
        cursor.execute(
            """
            INSERT INTO conversation_messages (user_id, thread_id, role, content, agent_type, created_at)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (user_id, thread_id, role, content, agent_type, created_at),
        )
        msg_id = cursor.lastrowid
        cursor.execute(
            """
            UPDATE conversation_threads
            SET updated_at = ?
            WHERE user_id = ? AND thread_id = ?
            """,
            (created_at, user_id, thread_id),
        )
        conn.commit()
    finally:
        conn.close()

    return {
        "id": str(msg_id),
        "role": role,
        "content": content,
        "agent_type": agent_type,
        "createdAt": created_at,
    }


def get_thread_messages(user_id: str, thread_id: str) -> List[Dict[str, str]]:
    conn = get_connection()
    try:
        cursor = conn.cursor()
        cursor.execute(
            """
            SELECT id, role, content, agent_type, created_at
            FROM conversation_messages
            WHERE user_id = ? AND thread_id = ?
            ORDER BY id ASC
            """,
            (user_id, thread_id),
        )
        rows = cursor.fetchall()
    finally:
        conn.close()

    return [
        {
            "id": f"msg-{row[0]}",
            "role": row[1],
            "content": row[2],
            "agent_type": row[3] or "",
            "createdAt": row[4],
        }
        for row in rows
    ]


def clear_thread_messages(user_id: str, thread_id: str) -> int:
    conn = get_connection()
    try:
        cursor = conn.cursor()
        cursor.execute(
            "DELETE FROM conversation_messages WHERE user_id = ? AND thread_id = ?",
            (user_id, thread_id),
        )
        deleted = cursor.rowcount
        cursor.execute(
            "DELETE FROM conversation_threads WHERE user_id = ? AND thread_id = ?",
            (user_id, thread_id),
        )
        conn.commit()
        return deleted
    finally:
        conn.close()

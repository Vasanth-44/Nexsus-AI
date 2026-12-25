import os
import sqlite3
from pathlib import Path


def get_data_dir() -> Path:
    data_dir = Path(os.getenv("NEXUS_DATA_DIR", "."))
    data_dir.mkdir(parents=True, exist_ok=True)
    return data_dir


def get_db_path() -> str:
    override = os.getenv("NEXUS_DB_PATH")
    if override:
        db_path = Path(override)
        db_path.parent.mkdir(parents=True, exist_ok=True)
        return str(db_path)
    return str(get_data_dir() / "nexus.db")


DB_NAME = get_db_path()


def get_connection():
    return sqlite3.connect(get_db_path())


def check_db_health() -> bool:
    conn = get_connection()
    try:
        conn.execute("SELECT 1")
        return True
    finally:
        conn.close()


def init_db():
    conn = get_connection()
    cursor = conn.cursor()

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS users (
            id TEXT PRIMARY KEY,
            email TEXT UNIQUE NOT NULL,
            full_name TEXT DEFAULT '',
            password_hash TEXT NOT NULL,
            created_at TEXT NOT NULL
        )
    """)

    cursor.execute("""
        CREATE INDEX IF NOT EXISTS idx_users_email
        ON users (email)
    """)

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS skills (
            user_id TEXT,
            skill TEXT,
            progress INTEGER,
            status TEXT,
            PRIMARY KEY (user_id, skill)
        )
    """)

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS projects (
            user_id TEXT,
            project TEXT,
            progress INTEGER,
            status TEXT,
            PRIMARY KEY (user_id, project)
        )
    """)

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS documents (
            id TEXT PRIMARY KEY,
            user_id TEXT NOT NULL,
            filename TEXT NOT NULL,
            file_path TEXT NOT NULL,
            size_bytes INTEGER NOT NULL,
            chunks INTEGER NOT NULL,
            uploaded_at TEXT NOT NULL
        )
    """)

    cursor.execute("""
        CREATE INDEX IF NOT EXISTS idx_documents_user
        ON documents (user_id, uploaded_at DESC)
    """)

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS conversation_threads (
            user_id TEXT NOT NULL,
            thread_id TEXT NOT NULL,
            title TEXT NOT NULL,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL,
            PRIMARY KEY (user_id, thread_id)
        )
    """)

    cursor.execute("""
        CREATE INDEX IF NOT EXISTS idx_threads_user_updated
        ON conversation_threads (user_id, updated_at DESC)
    """)

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS conversation_messages (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id TEXT NOT NULL,
            thread_id TEXT NOT NULL,
            role TEXT NOT NULL,
            content TEXT NOT NULL,
            agent_type TEXT DEFAULT '',
            created_at TEXT NOT NULL
        )
    """)

    cursor.execute("""
        CREATE INDEX IF NOT EXISTS idx_conversation_user_thread
        ON conversation_messages (user_id, thread_id, id)
    """)

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS roadmaps (
            id TEXT PRIMARY KEY,
            user_id TEXT NOT NULL,
            goal TEXT NOT NULL,
            current_level TEXT NOT NULL,
            skill_gaps_json TEXT NOT NULL,
            roadmap_json TEXT NOT NULL,
            phases_json TEXT NOT NULL,
            projects_json TEXT NOT NULL,
            next_steps_json TEXT NOT NULL,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        )
    """)

    cursor.execute("""
        CREATE INDEX IF NOT EXISTS idx_roadmaps_user_updated
        ON roadmaps (user_id, updated_at DESC)
    """)

    conn.commit()
    conn.close()

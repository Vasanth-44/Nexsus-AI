import os
from pathlib import Path

from app.db.config import get_data_dir, get_database_url, is_postgres_url
from app.db.session import check_database_health, ensure_schema_initialized, reset_engine


def get_db_path() -> str:
    override = os.getenv("NEXUS_DB_PATH", "").strip()
    if override:
        db_path = Path(override)
        db_path.parent.mkdir(parents=True, exist_ok=True)
        return str(db_path)
    return str(get_data_dir() / "nexus.db")


DB_NAME = get_db_path()


def check_db_health() -> bool:
    return check_database_health()


def init_db() -> None:
    reset_engine()
    ensure_schema_initialized()


__all__ = [
    "DB_NAME",
    "check_db_health",
    "get_data_dir",
    "get_database_url",
    "get_db_path",
    "init_db",
    "is_postgres_url",
]

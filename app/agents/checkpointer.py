import os
from typing import Any, Optional

from langgraph.checkpoint.memory import InMemorySaver

from app.db.config import get_direct_database_url, get_psycopg_conninfo, is_postgres_url

_pool: Optional[Any] = None
_checkpointer: Optional[Any] = None
_checkpointer_url: Optional[str] = None


def get_checkpointer() -> Any:
    """Return a durable PostgresSaver when PostgreSQL is configured, else InMemorySaver."""
    global _pool, _checkpointer, _checkpointer_url

    db_url = get_direct_database_url()
    if not is_postgres_url(db_url):
        if _checkpointer is None or _checkpointer_url != db_url:
            _checkpointer = InMemorySaver()
            _checkpointer_url = db_url
        return _checkpointer

    if _checkpointer is not None and _checkpointer_url == db_url:
        return _checkpointer

    reset_checkpointer()

    from langgraph.checkpoint.postgres import PostgresSaver
    from psycopg_pool import ConnectionPool

    conninfo = get_psycopg_conninfo(db_url)
    max_size = int(os.getenv("CHECKPOINTER_POOL_MAX_SIZE", "5"))
    _pool = ConnectionPool(
        conninfo=conninfo,
        min_size=1,
        max_size=max_size,
        kwargs={"autocommit": True, "prepare_threshold": None},
    )
    saver = PostgresSaver(_pool)
    saver.setup()
    _checkpointer = saver
    _checkpointer_url = db_url
    return _checkpointer


def delete_thread_checkpoints(scoped_thread_id: str) -> None:
    saver = get_checkpointer()
    delete_fn = getattr(saver, "delete_thread", None)
    if callable(delete_fn):
        try:
            delete_fn(scoped_thread_id)
        except Exception:
            pass


def reset_checkpointer() -> None:
    global _pool, _checkpointer, _checkpointer_url
    if _pool is not None:
        try:
            _pool.close()
        except Exception:
            pass
    _pool = None
    _checkpointer = None
    _checkpointer_url = None

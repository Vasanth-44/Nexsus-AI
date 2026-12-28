import os
from contextlib import contextmanager
from typing import Generator, Optional

from sqlalchemy import Engine, create_engine, event, text
from sqlalchemy.orm import Session, sessionmaker

from app.db.config import get_database_url, is_pooled_postgres_url, is_postgres_url

_engine: Optional[Engine] = None
_engine_url: Optional[str] = None
_SessionLocal: Optional[sessionmaker] = None


def _configure_sqlite_pragmas(dbapi_connection, connection_record):
    cursor = dbapi_connection.cursor()
    cursor.execute("PRAGMA foreign_keys=ON")
    cursor.close()


def build_postgres_connect_args(url: str) -> dict:
    connect_timeout = int(os.getenv("DB_CONNECT_TIMEOUT", "10"))
    args: dict = {"connect_timeout": connect_timeout}
    if is_pooled_postgres_url(url):
        # Disable psycopg3 server-side prepared statements when using Neon PgBouncer pooling
        args["prepare_threshold"] = None
    return args


def get_engine() -> Engine:
    global _engine, _engine_url, _SessionLocal

    url = get_database_url()
    if _engine is not None and _engine_url == url:
        return _engine

    if _engine is not None:
        _engine.dispose()

    if is_postgres_url(url):
        pool_size = int(os.getenv("DB_POOL_SIZE", "5"))
        max_overflow = int(os.getenv("DB_MAX_OVERFLOW", "5"))
        pool_recycle = int(os.getenv("DB_POOL_RECYCLE", "300"))
        _engine = create_engine(
            url,
            pool_pre_ping=True,
            pool_size=pool_size,
            max_overflow=max_overflow,
            pool_recycle=pool_recycle,
            connect_args=build_postgres_connect_args(url),
            future=True,
        )
    else:
        _engine = create_engine(
            url,
            connect_args={"check_same_thread": False},
            pool_pre_ping=True,
            future=True,
        )
        event.listen(_engine, "connect", _configure_sqlite_pragmas)

    _engine_url = url
    _SessionLocal = sessionmaker(bind=_engine, autoflush=False, autocommit=False, expire_on_commit=False)
    return _engine


def reset_engine() -> None:
    global _engine, _engine_url, _SessionLocal
    if _engine is not None:
        _engine.dispose()
    _engine = None
    _engine_url = None
    _SessionLocal = None


def get_session_factory() -> sessionmaker:
    get_engine()
    assert _SessionLocal is not None
    return _SessionLocal


@contextmanager
def get_db_session() -> Generator[Session, None, None]:
    factory = get_session_factory()
    session: Session = factory()
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


def get_db() -> Generator[Session, None, None]:
    factory = get_session_factory()
    session: Session = factory()
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


def check_database_health() -> bool:
    try:
        engine = get_engine()
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
        return True
    except Exception:
        return False


def ensure_schema_initialized() -> None:
    """Initialize SQLite schema for local dev/tests; PostgreSQL relies on Alembic migrations."""
    from app.db.models import Base

    engine = get_engine()
    if engine.dialect.name == "sqlite":
        Base.metadata.create_all(bind=engine, checkfirst=True)
        return

    # On PostgreSQL, Alembic is the single source of truth; allow opt-in create_all only for isolated dev
    allow_auto = os.getenv("ALLOW_AUTO_CREATE_SCHEMA", "false").strip().lower() in {
        "1",
        "true",
        "yes",
    }
    if allow_auto:
        with engine.begin() as conn:
            conn.execute(text("CREATE EXTENSION IF NOT EXISTS vector"))
        Base.metadata.create_all(bind=engine, checkfirst=True)
        with engine.begin() as conn:
            conn.execute(
                text(
                    "CREATE INDEX IF NOT EXISTS ix_document_chunks_embedding_hnsw "
                    "ON document_chunks USING hnsw (embedding vector_cosine_ops)"
                )
            )

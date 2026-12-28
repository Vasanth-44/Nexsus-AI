"""Safe database & pgvector verification command (never prints credentials or URLs)."""

from __future__ import annotations

import json
import sys
from typing import Any, Dict, List

from sqlalchemy import inspect, text

from app.db.config import (
    get_database_url,
    is_postgres_url,
    validate_neon_configuration,
)
from app.db.session import check_database_health, get_engine

REQUIRED_DOMAIN_TABLES = [
    "users",
    "conversation_threads",
    "conversation_messages",
    "roadmaps",
    "roadmap_milestones",
    "user_progress",
    "documents",
    "document_chunks",
    "document_processing_jobs",
    "audit_logs",
]

LANGGRAPH_CHECKPOINT_TABLES = [
    "checkpoints",
    "checkpoint_blobs",
    "checkpoint_writes",
    "checkpoint_migrations",
]


def verify_database(require_alembic: bool = False) -> Dict[str, Any]:
    url = get_database_url()
    is_pg = is_postgres_url(url)
    config_info = validate_neon_configuration()
    errors: List[str] = []

    healthy = check_database_health()
    if not healthy:
        return {
            "ok": False,
            "connected": False,
            "backend": "postgresql" if is_pg else "sqlite",
            "connection_type": config_info["runtime_connection_type"],
            "direct_connection_type": config_info["direct_connection_type"],
            "direct_url_configured": config_info["direct_url_configured"],
            "server_version": None,
            "database_name": None,
            "pgvector_available": False,
            "pgvector_version": None,
            "missing_tables": list(REQUIRED_DOMAIN_TABLES),
            "alembic_revision": None,
            "langgraph_tables_present": False,
            "warnings": config_info["warnings"],
            "errors": ["Database connectivity check (SELECT 1) failed."],
        }

    engine = get_engine()
    server_version = None
    database_name = None
    pgvector_available = False
    pgvector_version = None
    alembic_revision = None

    with engine.connect() as conn:
        if is_pg:
            server_version = conn.execute(text("SELECT version()")).scalar()
            database_name = conn.execute(text("SELECT current_database()")).scalar()
            ext_row = conn.execute(
                text("SELECT extname, extversion FROM pg_extension WHERE extname = 'vector'")
            ).fetchone()
            if ext_row:
                pgvector_available = True
                pgvector_version = ext_row[1]
            else:
                errors.append("pgvector extension ('vector') is not installed.")
        else:
            server_version = f"SQLite {conn.execute(text('SELECT sqlite_version()')).scalar()}"
            db_row = conn.execute(text("PRAGMA database_list")).fetchone()
            database_name = db_row[2] if db_row and len(db_row) > 2 else "sqlite"

        inspector = inspect(conn)
        existing_tables = set(inspector.get_table_names())

        if "alembic_version" in existing_tables:
            alembic_revision = conn.execute(
                text("SELECT version_num FROM alembic_version LIMIT 1")
            ).scalar()
        elif require_alembic or is_pg:
            errors.append("alembic_version table is missing (run: python -m alembic upgrade head).")

    missing_tables = [t for t in REQUIRED_DOMAIN_TABLES if t not in existing_tables]
    if missing_tables:
        errors.append(f"Missing required tables: {', '.join(missing_tables)}")

    langgraph_tables_present = all(t in existing_tables for t in LANGGRAPH_CHECKPOINT_TABLES)

    return {
        "ok": len(errors) == 0,
        "connected": True,
        "backend": "postgresql" if is_pg else "sqlite",
        "connection_type": config_info["runtime_connection_type"],
        "direct_connection_type": config_info["direct_connection_type"],
        "direct_url_configured": config_info["direct_url_configured"],
        "server_version": server_version,
        "database_name": database_name if is_pg else "local-sqlite",
        "pgvector_available": pgvector_available,
        "pgvector_version": pgvector_version,
        "required_tables_present": len(missing_tables) == 0,
        "missing_tables": missing_tables,
        "alembic_revision": alembic_revision,
        "langgraph_tables_present": langgraph_tables_present,
        "warnings": config_info["warnings"],
        "errors": errors,
    }


def main() -> int:
    report = verify_database()
    print(json.dumps(report, indent=2))
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())

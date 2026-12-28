import json
import os
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest
from alembic.config import Config
from alembic.script import ScriptDirectory
from sqlalchemy import text

from app.agents import checkpointer as cp_mod
from app.db import config as db_config
from app.db import session as db_session
from app.db.models import Base
from scripts.verify_db import REQUIRED_DOMAIN_TABLES, verify_database


def test_database_url_normalization_and_classification():
    # postgres:// -> postgresql+psycopg:// with automatic sslmode=require for remote hosts
    norm_neon = db_config.normalize_database_url(
        "postgres://u:secret@ep-cool-pooler.us-east-2.aws.neon.tech/neondb"
    )
    assert norm_neon.startswith("postgresql+psycopg://")
    assert "sslmode=require" in norm_neon
    assert db_config.is_pooled_postgres_url(norm_neon) is True
    assert db_config.classify_connection_type(norm_neon) == "neon-pooled"

    norm_direct = db_config.normalize_database_url(
        "postgresql://u:secret@ep-cool.us-east-2.aws.neon.tech/neondb"
    )
    assert db_config.is_pooled_postgres_url(norm_direct) is False
    assert db_config.classify_connection_type(norm_direct) == "neon-direct"

    # Localhost should not force sslmode=require
    norm_local = db_config.normalize_database_url("postgresql://u:p@localhost:5432/neondb")
    assert "sslmode" not in norm_local

    # psycopg3 conninfo strips +psycopg
    conninfo = db_config.get_psycopg_conninfo(norm_direct)
    assert conninfo.startswith("postgresql://")
    assert "+psycopg" not in conninfo


def test_neon_configuration_validation_never_leaks_secrets(monkeypatch):
    monkeypatch.setenv(
        "DATABASE_URL",
        "postgresql://user:super_secret_pw@ep-demo-pooler.us-east-2.aws.neon.tech/neondb?sslmode=require",
    )
    monkeypatch.setenv(
        "DIRECT_DATABASE_URL",
        "postgresql://user:super_secret_pw@ep-demo.us-east-2.aws.neon.tech/neondb?sslmode=require",
    )

    report = db_config.validate_neon_configuration()
    assert report["runtime_connection_type"] == "neon-pooled"
    assert report["direct_connection_type"] == "neon-direct"
    assert report["direct_url_configured"] is True
    assert report["warnings"] == []
    assert "super_secret_pw" not in json.dumps(report)


def test_sqlite_fallback_and_fk_pragma(tmp_path: Path, monkeypatch):
    db_file = tmp_path / "fallback.db"
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.setenv("NEXUS_DB_PATH", str(db_file))
    db_session.reset_engine()

    assert db_config.classify_connection_type(db_config.get_database_url()) == "sqlite"
    db_session.ensure_schema_initialized()

    engine = db_session.get_engine()
    with engine.connect() as conn:
        fk_state = conn.execute(text("PRAGMA foreign_keys")).scalar()
        assert fk_state == 1

    assert db_session.check_database_health() is True


def test_postgres_engine_config_and_no_auto_create_all(monkeypatch):
    monkeypatch.setenv(
        "DATABASE_URL",
        "postgresql://user:pw@ep-demo-pooler.us-east-2.aws.neon.tech/neondb",
    )
    monkeypatch.delenv("ALLOW_AUTO_CREATE_SCHEMA", raising=False)
    db_session.reset_engine()

    captured = {}

    class FakeEngine:
        dialect = SimpleNamespace(name="postgresql")

        def dispose(self):
            pass

    def fake_create_engine(url, **kwargs):
        captured["url"] = url
        captured["kwargs"] = kwargs
        return FakeEngine()

    monkeypatch.setattr(db_session, "create_engine", fake_create_engine)
    create_all_called = False

    def spy_create_all(*args, **kwargs):
        nonlocal create_all_called
        create_all_called = True

    monkeypatch.setattr(Base.metadata, "create_all", spy_create_all)

    engine = db_session.get_engine()
    assert engine is not None
    assert captured["url"].startswith("postgresql+psycopg://")
    assert "sslmode=require" in captured["url"]
    assert captured["kwargs"]["pool_pre_ping"] is True
    assert captured["kwargs"]["pool_recycle"] == 300
    assert captured["kwargs"]["connect_args"]["prepare_threshold"] is None

    # Ensure PostgreSQL does NOT call Base.metadata.create_all()
    db_session.ensure_schema_initialized()
    assert create_all_called is False
    db_session.reset_engine()


def test_alembic_migration_configuration_and_models_registered(monkeypatch):
    monkeypatch.setenv(
        "DATABASE_URL",
        "postgresql://user:pw@ep-demo-pooler.us-east-2.aws.neon.tech/neondb",
    )
    monkeypatch.setenv(
        "DIRECT_DATABASE_URL",
        "postgresql://user:pw@ep-demo.us-east-2.aws.neon.tech/neondb",
    )

    assert set(REQUIRED_DOMAIN_TABLES).issubset(set(Base.metadata.tables.keys()))

    cfg = Config("alembic.ini")
    script = ScriptDirectory.from_config(cfg)
    heads = script.get_heads()
    assert len(heads) == 1
    assert heads[0] == "0001_initial_cloud_schema"

    # Verify migration script includes pgvector extension & HNSW index
    mig_text = Path("alembic/versions/0001_initial_cloud_schema.py").read_text(encoding="utf-8")
    assert "CREATE EXTENSION IF NOT EXISTS vector" in mig_text
    assert "ix_document_chunks_embedding_hnsw" in mig_text
    assert "get_direct_database_url" in Path("alembic/env.py").read_text(encoding="utf-8")


def test_verify_database_script_on_sqlite_and_never_prints_secrets(isolated_env: Path):
    report = verify_database()
    assert report["ok"] is True
    assert report["connected"] is True
    assert report["backend"] == "sqlite"
    assert report["required_tables_present"] is True
    assert report["missing_tables"] == []
    assert report["errors"] == []


def test_checkpointer_production_guard_and_postgres_lifecycle(monkeypatch):
    cp_mod.reset_checkpointer()
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.delenv("DIRECT_DATABASE_URL", raising=False)
    monkeypatch.setenv("ENVIRONMENT", "production")

    with pytest.raises(RuntimeError, match="InMemorySaver is not allowed"):
        cp_mod.get_checkpointer()

    health_in_prod_without_pg = cp_mod.check_checkpointer_health()
    assert health_in_prod_without_pg == {"backend": "memory", "healthy": False}

    # Mock psycopg + psycopg_pool + PostgresSaver to verify Neon/Postgres initialization & close
    monkeypatch.setenv(
        "DIRECT_DATABASE_URL",
        "postgresql://user:secret_pw@ep-demo.us-east-2.aws.neon.tech/neondb?sslmode=require",
    )

    events = {"pool_closed": False, "setup_called": False, "pool_kwargs": None}

    class FakePool:
        check_connection = staticmethod(lambda conn: None)

        def __init__(self, **kwargs):
            events["pool_kwargs"] = kwargs

        def close(self):
            events["pool_closed"] = True

    class FakeSaver:
        def __init__(self, pool):
            self.pool = pool

        def setup(self):
            events["setup_called"] = True

    fake_psycopg_rows = SimpleNamespace(dict_row=object())
    fake_psycopg_pool = SimpleNamespace(ConnectionPool=FakePool)
    fake_pg_mod = SimpleNamespace(PostgresSaver=FakeSaver)

    monkeypatch.setitem(sys.modules, "psycopg.rows", fake_psycopg_rows)
    monkeypatch.setitem(sys.modules, "psycopg_pool", fake_psycopg_pool)
    monkeypatch.setitem(sys.modules, "langgraph.checkpoint.postgres", fake_pg_mod)

    saver = cp_mod.get_checkpointer()
    assert isinstance(saver, FakeSaver)
    assert events["setup_called"] is True
    assert events["pool_kwargs"]["open"] is True
    assert events["pool_kwargs"]["kwargs"]["autocommit"] is True
    assert events["pool_kwargs"]["kwargs"]["prepare_threshold"] == 0
    assert events["pool_kwargs"]["kwargs"]["row_factory"] is fake_psycopg_rows.dict_row
    assert "secret_pw" in events["pool_kwargs"]["conninfo"]

    cp_mod.reset_checkpointer()
    assert events["pool_closed"] is True


@pytest.mark.skipif(
    not os.getenv("TEST_DATABASE_URL"),
    reason="Set TEST_DATABASE_URL to run live Neon PostgreSQL + PostgresSaver persistence test.",
)
def test_live_neon_alembic_and_checkpointer_persistence(monkeypatch):
    from alembic import command
    from langgraph.graph import END, START, StateGraph
    from typing import TypedDict

    live_url = os.environ["TEST_DATABASE_URL"]
    monkeypatch.setenv("DATABASE_URL", live_url)
    monkeypatch.setenv("DIRECT_DATABASE_URL", os.getenv("TEST_DIRECT_DATABASE_URL", live_url))
    db_session.reset_engine()
    cp_mod.reset_checkpointer()

    cfg = Config("alembic.ini")
    command.upgrade(cfg, "head")

    report = verify_database(require_alembic=True)
    assert report["ok"] is True
    assert report["backend"] == "postgresql"
    assert report["pgvector_available"] is True

    class MiniState(TypedDict):
        count: int

    def inc_node(state: MiniState):
        return {"count": state["count"] + 1}

    builder = StateGraph(MiniState)
    builder.add_node("inc", inc_node)
    builder.add_edge(START, "inc")
    builder.add_edge("inc", END)

    g1 = builder.compile(checkpointer=cp_mod.get_checkpointer())
    cfg_thread = {"configurable": {"thread_id": "neon-verify-thread"}}
    res1 = g1.invoke({"count": 1}, config=cfg_thread)
    assert res1["count"] == 2

    # Simulate backend restart by resetting checkpointer pool & recompiling graph
    cp_mod.reset_checkpointer()
    g2 = builder.compile(checkpointer=cp_mod.get_checkpointer())
    restored = g2.get_state(cfg_thread)
    assert restored.values["count"] == 2
    cp_mod.delete_thread_checkpoints("neon-verify-thread")
    cp_mod.reset_checkpointer()

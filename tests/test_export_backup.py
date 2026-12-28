import json
import sqlite3
from pathlib import Path

import chromadb

from app.db.models import EMBEDDING_DIMENSIONS
from app.db.session import reset_engine
from app.storage.factory import reset_object_storage_cache
from scripts.export_data import export_all, sha256_file
from scripts.import_data import import_bundle
from scripts.verify_migration import verify_migration


def _create_legacy_sqlite_and_chroma(src_dir: Path):
    db_path = src_dir / "legacy.db"
    chroma_dir = src_dir / "legacy_chroma"
    uploads_dir = src_dir / "legacy_uploads"
    uploads_dir.mkdir(parents=True, exist_ok=True)

    user_file = uploads_dir / "usr_mig" / "doc1_cv.txt"
    user_file.parent.mkdir(parents=True, exist_ok=True)
    user_file.write_text("Python FastAPI PostgreSQL pgvector", encoding="utf-8")

    conn = sqlite3.connect(db_path)
    conn.executescript(
        """
        CREATE TABLE users (id TEXT PRIMARY KEY, email TEXT UNIQUE, full_name TEXT, password_hash TEXT, created_at TEXT);
        CREATE TABLE skills (user_id TEXT, skill TEXT, progress INTEGER, status TEXT, PRIMARY KEY (user_id, skill));
        CREATE TABLE projects (user_id TEXT, project TEXT, progress INTEGER, status TEXT, PRIMARY KEY (user_id, project));
        CREATE TABLE conversation_threads (user_id TEXT, thread_id TEXT, title TEXT, created_at TEXT, updated_at TEXT, PRIMARY KEY (user_id, thread_id));
        CREATE TABLE conversation_messages (id INTEGER PRIMARY KEY AUTOINCREMENT, user_id TEXT, thread_id TEXT, role TEXT, content TEXT, agent_type TEXT, created_at TEXT);
        CREATE TABLE roadmaps (id TEXT PRIMARY KEY, user_id TEXT, goal TEXT, current_level TEXT, skill_gaps_json TEXT, roadmap_json TEXT, phases_json TEXT, projects_json TEXT, next_steps_json TEXT, created_at TEXT, updated_at TEXT);
        CREATE TABLE documents (id TEXT PRIMARY KEY, user_id TEXT, filename TEXT, file_path TEXT, size_bytes INTEGER, chunks INTEGER, uploaded_at TEXT);
        """
    )
    conn.execute(
        "INSERT INTO users VALUES (?, ?, ?, ?, ?)",
        ("usr_mig", "mig@example.com", "Migrator", "hashed_pw", "2026-01-01T00:00:00Z"),
    )
    conn.execute("INSERT INTO skills VALUES (?, ?, ?, ?)", ("usr_mig", "PostgreSQL", 70, "in_progress"))
    conn.execute("INSERT INTO projects VALUES (?, ?, ?, ?)", ("usr_mig", "NEXUS Cloud", 50, "in_progress"))
    conn.execute(
        "INSERT INTO conversation_threads VALUES (?, ?, ?, ?, ?)",
        ("usr_mig", "t1", "Migration Thread", "2026-01-01T00:00:00Z", "2026-01-01T00:01:00Z"),
    )
    conn.execute(
        "INSERT INTO conversation_messages (user_id, thread_id, role, content, agent_type, created_at) VALUES (?, ?, ?, ?, ?, ?)",
        ("usr_mig", "t1", "user", "Explain pgvector", "", "2026-01-01T00:00:00Z"),
    )
    conn.execute(
        "INSERT INTO roadmaps VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (
            "rm_1",
            "usr_mig",
            "Staff Engineer",
            "Intermediate",
            json.dumps(["pgvector"]),
            json.dumps(["Phase 1"]),
            json.dumps([{"id": "p1", "title": "Postgres", "duration": "1w", "description": "", "resources": [], "milestones": [{"id": "m1", "title": "HNSW", "completed": True, "skill_name": "pgvector"}]}]),
            json.dumps(["NEXUS Cloud"]),
            json.dumps(["Run Alembic"]),
            "2026-01-01T00:00:00Z",
            "2026-01-01T00:00:00Z",
        ),
    )
    conn.execute(
        "INSERT INTO documents VALUES (?, ?, ?, ?, ?, ?, ?)",
        ("doc1", "usr_mig", "cv.txt", str(user_file), user_file.stat().st_size, 1, "2026-01-01T00:00:00Z"),
    )
    conn.commit()
    conn.close()

    chroma_client = chromadb.PersistentClient(path=str(chroma_dir))
    col = chroma_client.get_or_create_collection("nexus_documents")
    vec = [1.0, 2.0, 0.5] + [0.0] * (EMBEDDING_DIMENSIONS - 3)
    col.add(
        ids=["doc1:0"],
        documents=["Python FastAPI PostgreSQL pgvector"],
        metadatas=[{"user_id": "usr_mig", "doc_id": "doc1", "source": "cv.txt"}],
        embeddings=[vec],
    )
    return db_path, chroma_dir, uploads_dir


def test_full_export_import_idempotency_and_verification(tmp_path: Path, monkeypatch):
    src_dir = tmp_path / "source"
    src_dir.mkdir(parents=True, exist_ok=True)
    db_path, chroma_dir, uploads_dir = _create_legacy_sqlite_and_chroma(src_dir)

    backup_dir = tmp_path / "backup"
    manifest = export_all(
        sqlite_path=db_path,
        chroma_dir=chroma_dir,
        uploads_dir=uploads_dir,
        output_dir=backup_dir,
    )

    assert manifest["schema_version"] == "1.0"
    assert manifest["counts"]["users"] == 1
    assert manifest["counts"]["chroma_chunks"] == 1
    assert manifest["embedding_dimensions"] == [EMBEDDING_DIMENSIONS]
    file_entry = manifest["files_manifest"][0]
    assert sha256_file(backup_dir / file_entry["bundle_rel_path"]) == file_entry["sha256"]

    # Point target environment to a clean destination DB and Object Storage
    dest_dir = tmp_path / "destination"
    dest_dir.mkdir(parents=True, exist_ok=True)
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.setenv("NEXUS_DATA_DIR", str(dest_dir))
    monkeypatch.setenv("NEXUS_DB_PATH", str(dest_dir / "dest.db"))
    monkeypatch.setenv("UPLOAD_DIR", str(dest_dir / "dest_uploads"))
    reset_engine()
    reset_object_storage_cache()

    dry = import_bundle(backup_dir, dry_run=True)
    assert dry["dry_run"] is True

    first_import = import_bundle(backup_dir, dry_run=False)
    assert first_import["stats"]["users"]["imported"] == 1
    assert first_import["stats"]["progress"]["imported"] == 2
    assert first_import["stats"]["roadmaps"]["imported"] == 1
    assert first_import["stats"]["documents"]["imported"] == 1
    assert first_import["stats"]["document_chunks"]["imported"] == 1

    # Second import must be idempotent (all skipped, zero duplicates)
    second_import = import_bundle(backup_dir, dry_run=False)
    assert second_import["stats"]["users"]["imported"] == 0
    assert second_import["stats"]["users"]["skipped"] == 1
    assert second_import["stats"]["documents"]["skipped"] == 1
    assert second_import["stats"]["document_chunks"]["skipped"] == 1

    verification = verify_migration(backup_dir)
    assert verification["verified"] is True
    assert verification["vector_retrieval_verified"] is True
    assert verification["mismatches"] == []

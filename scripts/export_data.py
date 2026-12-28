"""Safe, read-only backup exporter for NEXUS AI SQLite, ChromaDB, and local uploads.

Creates a versioned, SHA-256 verified backup directory without modifying or
deleting any source data, and without logging sensitive secrets or hashes.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

SCHEMA_VERSION = "1.0"


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            digest.update(chunk)
    return digest.hexdigest()


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _table_exists(conn: sqlite3.Connection, table_name: str) -> bool:
    row = conn.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?",
        (table_name,),
    ).fetchone()
    return row is not None


def _table_columns(conn: sqlite3.Connection, table_name: str) -> set[str]:
    rows = conn.execute(f"PRAGMA table_info({table_name})").fetchall()
    return {row[1] for row in rows}


def _export_sqlite(sqlite_path: Path) -> Dict[str, List[Dict[str, Any]]]:
    data: Dict[str, List[Dict[str, Any]]] = {
        "users": [],
        "skills": [],
        "projects": [],
        "conversation_threads": [],
        "conversation_messages": [],
        "roadmaps": [],
        "documents": [],
    }
    if not sqlite_path.exists():
        return data

    uri = f"file:{sqlite_path.resolve()}?mode=ro"
    conn = sqlite3.connect(uri, uri=True)
    conn.row_factory = sqlite3.Row
    try:
        if _table_exists(conn, "users"):
            data["users"] = [
                dict(r)
                for r in conn.execute(
                    "SELECT id, email, full_name, password_hash, created_at FROM users ORDER BY created_at"
                ).fetchall()
            ]
        if _table_exists(conn, "skills"):
            data["skills"] = [
                dict(r)
                for r in conn.execute(
                    "SELECT user_id, skill, progress, status FROM skills ORDER BY user_id, skill"
                ).fetchall()
            ]
        if _table_exists(conn, "projects"):
            data["projects"] = [
                dict(r)
                for r in conn.execute(
                    "SELECT user_id, project, progress, status FROM projects ORDER BY user_id, project"
                ).fetchall()
            ]
        if _table_exists(conn, "user_progress"):
            for r in conn.execute(
                "SELECT user_id, item_type, item_name, progress, status FROM user_progress ORDER BY id"
            ).fetchall():
                if r["item_type"] == "skill":
                    data["skills"].append(
                        {"user_id": r["user_id"], "skill": r["item_name"], "progress": r["progress"], "status": r["status"]}
                    )
                elif r["item_type"] == "project":
                    data["projects"].append(
                        {"user_id": r["user_id"], "project": r["item_name"], "progress": r["progress"], "status": r["status"]}
                    )
        if _table_exists(conn, "conversation_threads"):
            data["conversation_threads"] = [
                dict(r)
                for r in conn.execute(
                    "SELECT user_id, thread_id, title, created_at, updated_at FROM conversation_threads ORDER BY created_at"
                ).fetchall()
            ]
        if _table_exists(conn, "conversation_messages"):
            data["conversation_messages"] = [
                dict(r)
                for r in conn.execute(
                    "SELECT id, user_id, thread_id, role, content, agent_type, created_at FROM conversation_messages ORDER BY id"
                ).fetchall()
            ]
        if _table_exists(conn, "roadmaps"):
            for r in conn.execute(
                """
                SELECT id, user_id, goal, current_level, skill_gaps_json,
                       roadmap_json, phases_json, projects_json, next_steps_json,
                       created_at, updated_at
                FROM roadmaps ORDER BY created_at
                """
            ).fetchall():
                data["roadmaps"].append(
                    {
                        "id": r["id"],
                        "user_id": r["user_id"],
                        "goal": r["goal"],
                        "current_level": r["current_level"],
                        "skill_gaps": json.loads(r["skill_gaps_json"] or "[]"),
                        "roadmap": json.loads(r["roadmap_json"] or "[]"),
                        "phases": json.loads(r["phases_json"] or "[]"),
                        "projects": json.loads(r["projects_json"] or "[]"),
                        "next_steps": json.loads(r["next_steps_json"] or "[]"),
                        "created_at": r["created_at"],
                        "updated_at": r["updated_at"],
                    }
                )
        if _table_exists(conn, "documents"):
            cols = _table_columns(conn, "documents")
            path_col = "storage_key AS file_path" if "storage_key" in cols else "file_path"
            data["documents"] = [
                dict(r)
                for r in conn.execute(
                    f"SELECT id, user_id, filename, {path_col}, size_bytes, chunks, uploaded_at FROM documents ORDER BY uploaded_at"
                ).fetchall()
            ]
    finally:
        conn.close()

    return data


def _export_chroma(chroma_dir: Path, collection_name: str = "nexus_documents") -> List[Dict[str, Any]]:
    if not chroma_dir.exists():
        return []

    sqlite_file = chroma_dir / "chroma.sqlite3"
    if not sqlite_file.exists():
        return []

    import chromadb

    client = chromadb.PersistentClient(path=str(chroma_dir))
    names = [col.name for col in client.list_collections()]
    if collection_name not in names:
        return []

    collection = client.get_collection(name=collection_name)
    raw = collection.get(include=["documents", "metadatas", "embeddings"])
    ids = raw.get("ids") or []
    docs = raw.get("documents") or []
    metas = raw.get("metadatas") or []
    embeds = raw.get("embeddings")
    if embeds is None:
        embeds = []

    chunks: List[Dict[str, Any]] = []
    for idx, chunk_id in enumerate(ids):
        embedding_val = embeds[idx] if idx < len(embeds) else []
        if hasattr(embedding_val, "tolist"):
            embedding_val = embedding_val.tolist()
        chunks.append(
            {
                "id": str(chunk_id),
                "document": docs[idx] if idx < len(docs) else "",
                "metadata": metas[idx] if idx < len(metas) and metas[idx] else {},
                "embedding": list(embedding_val),
            }
        )
    return chunks


def export_all(
    sqlite_path: Path,
    chroma_dir: Path,
    uploads_dir: Path,
    output_dir: Path,
) -> Dict[str, Any]:
    output_dir.mkdir(parents=True, exist_ok=True)
    files_out_dir = output_dir / "files"
    files_out_dir.mkdir(parents=True, exist_ok=True)

    relational = _export_sqlite(sqlite_path)
    chroma_chunks = _export_chroma(chroma_dir)

    files_manifest: List[Dict[str, Any]] = []
    copied_sources: set[Path] = set()

    for doc in relational["documents"]:
        src = Path(str(doc.get("file_path", "")))
        if src.exists() and src.is_file():
            resolved = src.resolve()
            copied_sources.add(resolved)
            rel_path = Path("files") / str(doc["user_id"]) / f"{doc['id']}_{Path(doc['filename']).name}"
            dest = output_dir / rel_path
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(resolved, dest)
            checksum = sha256_file(dest)
            doc["sha256"] = checksum
            files_manifest.append(
                {
                    "doc_id": doc["id"],
                    "user_id": doc["user_id"],
                    "filename": doc["filename"],
                    "original_path": str(src),
                    "bundle_rel_path": rel_path.as_posix(),
                    "size_bytes": dest.stat().st_size,
                    "sha256": checksum,
                }
            )
        else:
            doc["sha256"] = None

    # Also capture any unindexed files remaining in uploads_dir
    if uploads_dir.exists():
        for candidate in sorted(uploads_dir.rglob("*")):
            if candidate.is_file() and candidate.resolve() not in copied_sources:
                rel_inside = candidate.relative_to(uploads_dir)
                rel_path = Path("files") / "_unindexed" / rel_inside
                dest = output_dir / rel_path
                dest.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(candidate, dest)
                files_manifest.append(
                    {
                        "doc_id": None,
                        "user_id": None,
                        "filename": candidate.name,
                        "original_path": str(candidate),
                        "bundle_rel_path": rel_path.as_posix(),
                        "size_bytes": dest.stat().st_size,
                        "sha256": sha256_file(dest),
                    }
                )

    bundle_payload = {
        **relational,
        "chroma_chunks": chroma_chunks,
    }
    data_bytes = json.dumps(bundle_payload, indent=2, ensure_ascii=False).encode("utf-8")
    data_path = output_dir / "data.json"
    data_path.write_bytes(data_bytes)

    embedding_dims = sorted(
        {len(c["embedding"]) for c in chroma_chunks if c.get("embedding")}
    )

    manifest = {
        "schema_version": SCHEMA_VERSION,
        "exported_at": datetime.now(timezone.utc).isoformat(),
        "source": {
            "sqlite_path": str(sqlite_path),
            "chroma_dir": str(chroma_dir),
            "uploads_dir": str(uploads_dir),
        },
        "counts": {
            "users": len(relational["users"]),
            "skills": len(relational["skills"]),
            "projects": len(relational["projects"]),
            "conversation_threads": len(relational["conversation_threads"]),
            "conversation_messages": len(relational["conversation_messages"]),
            "roadmaps": len(relational["roadmaps"]),
            "documents": len(relational["documents"]),
            "chroma_chunks": len(chroma_chunks),
            "uploaded_files": len(files_manifest),
        },
        "embedding_dimensions": embedding_dims,
        "data_sha256": sha256_bytes(data_bytes),
        "files_manifest": files_manifest,
    }
    (output_dir / "manifest.json").write_text(
        json.dumps(manifest, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )
    return manifest


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Export NEXUS AI SQLite, ChromaDB, and uploads.")
    parser.add_argument("--sqlite-path", default="nexus.db", help="Path to source SQLite DB.")
    parser.add_argument("--chroma-dir", default="chroma_db", help="Path to source ChromaDB dir.")
    parser.add_argument("--uploads-dir", default="uploads", help="Path to source uploads dir.")
    parser.add_argument(
        "--output-dir",
        default=f"backups/export_{datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')}",
        help="Destination backup directory.",
    )
    args = parser.parse_args(argv)

    manifest = export_all(
        sqlite_path=Path(args.sqlite_path),
        chroma_dir=Path(args.chroma_dir),
        uploads_dir=Path(args.uploads_dir),
        output_dir=Path(args.output_dir),
    )
    print(json.dumps({"output_dir": args.output_dir, "counts": manifest["counts"], "data_sha256": manifest["data_sha256"]}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

"""Safe, idempotent importer for NEXUS AI backup bundles into PostgreSQL + pgvector + Object Storage."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any, Dict, List, Optional

from sqlalchemy import select

from app.db.models import (
    ConversationMessageModel,
    ConversationThreadModel,
    DocumentChunkModel,
    DocumentModel,
    DocumentProcessingJobModel,
    RoadmapModel,
    UserModel,
    UserProgressModel,
)
from app.db.session import ensure_schema_initialized, get_db_session
from app.repositories.roadmap_repository import RoadmapRepository
from app.services.document_store import build_storage_key
from app.storage.factory import get_object_storage
from scripts.export_data import SCHEMA_VERSION, sha256_bytes, sha256_file


def validate_bundle(bundle_dir: Path) -> Dict[str, Any]:
    manifest_path = bundle_dir / "manifest.json"
    data_path = bundle_dir / "data.json"

    if not manifest_path.exists() or not data_path.exists():
        raise FileNotFoundError("Backup bundle is missing manifest.json or data.json.")

    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    if manifest.get("schema_version") != SCHEMA_VERSION:
        raise ValueError(
            f"Unsupported backup schema_version: {manifest.get('schema_version')}"
        )

    data_bytes = data_path.read_bytes()
    actual_sha = sha256_bytes(data_bytes)
    if actual_sha != manifest.get("data_sha256"):
        raise ValueError("data.json SHA-256 checksum mismatch.")

    for entry in manifest.get("files_manifest", []):
        file_path = bundle_dir / entry["bundle_rel_path"]
        if not file_path.exists():
            raise FileNotFoundError(f"Missing backup file: {entry['bundle_rel_path']}")
        if sha256_file(file_path) != entry["sha256"]:
            raise ValueError(f"Checksum mismatch for backup file: {entry['bundle_rel_path']}")

    return {
        "manifest": manifest,
        "data": json.loads(data_bytes.decode("utf-8")),
    }


def import_bundle(bundle_dir: Path, dry_run: bool = False) -> Dict[str, Any]:
    validated = validate_bundle(bundle_dir)
    manifest = validated["manifest"]
    data = validated["data"]

    stats: Dict[str, Dict[str, int]] = {
        key: {"imported": 0, "skipped": 0, "failed": 0}
        for key in (
            "users",
            "progress",
            "conversation_threads",
            "conversation_messages",
            "roadmaps",
            "documents",
            "document_chunks",
        )
    }

    if dry_run:
        return {
            "dry_run": True,
            "manifest_counts": manifest["counts"],
            "stats": stats,
        }

    ensure_schema_initialized()
    storage = get_object_storage()
    file_index = {
        entry["doc_id"]: entry
        for entry in manifest.get("files_manifest", [])
        if entry.get("doc_id")
    }

    with get_db_session() as session:
        for u in data.get("users", []):
            existing = session.get(UserModel, u["id"]) or session.scalar(
                select(UserModel).where(UserModel.email == u["email"].strip().lower())
            )
            if existing:
                stats["users"]["skipped"] += 1
                continue
            session.add(
                UserModel(
                    id=u["id"],
                    email=u["email"].strip().lower(),
                    full_name=u.get("full_name", ""),
                    password_hash=u["password_hash"],
                    created_at=u["created_at"],
                    updated_at=u["created_at"],
                )
            )
            stats["users"]["imported"] += 1
        session.flush()

        for item_type, rows in (("skill", data.get("skills", [])), ("project", data.get("projects", []))):
            name_key = "skill" if item_type == "skill" else "project"
            for row in rows:
                existing = session.scalar(
                    select(UserProgressModel).where(
                        UserProgressModel.user_id == row["user_id"],
                        UserProgressModel.item_type == item_type,
                        UserProgressModel.item_name == row[name_key],
                    )
                )
                if existing:
                    stats["progress"]["skipped"] += 1
                    continue
                session.add(
                    UserProgressModel(
                        user_id=row["user_id"],
                        item_type=item_type,
                        item_name=row[name_key],
                        progress=int(row["progress"]),
                        status=row["status"],
                    )
                )
                stats["progress"]["imported"] += 1

        for t in data.get("conversation_threads", []):
            existing = session.get(ConversationThreadModel, (t["user_id"], t["thread_id"]))
            if existing:
                stats["conversation_threads"]["skipped"] += 1
                continue
            session.add(
                ConversationThreadModel(
                    user_id=t["user_id"],
                    thread_id=t["thread_id"],
                    title=t["title"],
                    created_at=t["created_at"],
                    updated_at=t["updated_at"],
                )
            )
            stats["conversation_threads"]["imported"] += 1
        session.flush()

        for m in data.get("conversation_messages", []):
            existing = session.scalar(
                select(ConversationMessageModel).where(
                    ConversationMessageModel.user_id == m["user_id"],
                    ConversationMessageModel.thread_id == m["thread_id"],
                    ConversationMessageModel.role == m["role"],
                    ConversationMessageModel.content == m["content"],
                    ConversationMessageModel.created_at == m["created_at"],
                )
            )
            if existing:
                stats["conversation_messages"]["skipped"] += 1
                continue
            session.add(
                ConversationMessageModel(
                    user_id=m["user_id"],
                    thread_id=m["thread_id"],
                    role=m["role"],
                    content=m["content"],
                    agent_type=m.get("agent_type", ""),
                    created_at=m["created_at"],
                )
            )
            stats["conversation_messages"]["imported"] += 1

        roadmap_repo = RoadmapRepository(session)
        for rm in data.get("roadmaps", []):
            if session.get(RoadmapModel, rm["id"]):
                stats["roadmaps"]["skipped"] += 1
                continue
            roadmap_repo.save(
                user_id=rm["user_id"],
                goal=rm["goal"],
                current_level=rm["current_level"],
                skill_gaps=rm.get("skill_gaps", []),
                roadmap=rm.get("roadmap", []),
                phases=rm.get("phases", []),
                projects=rm.get("projects", []),
                next_steps=rm.get("next_steps", []),
                roadmap_id=rm["id"],
                created_at=rm.get("created_at"),
                updated_at=rm.get("updated_at"),
            )
            stats["roadmaps"]["imported"] += 1

        for doc in data.get("documents", []):
            doc_id = doc["id"]
            if session.get(DocumentModel, doc_id):
                stats["documents"]["skipped"] += 1
                continue

            file_entry = file_index.get(doc_id)
            storage_key = build_storage_key(doc["user_id"], doc_id, doc["filename"])
            provider = storage.provider_name
            checksum = doc.get("sha256") or ""

            if file_entry:
                file_bytes = (bundle_dir / file_entry["bundle_rel_path"]).read_bytes()
                ext = Path(doc["filename"]).suffix.lower()
                mime = "application/pdf" if ext == ".pdf" else "text/plain"
                stored = storage.upload_bytes(storage_key, file_bytes, mime)
                provider = stored.provider
                checksum = stored.sha256
            else:
                mime = "application/octet-stream"

            session.add(
                DocumentModel(
                    id=doc_id,
                    user_id=doc["user_id"],
                    filename=doc["filename"],
                    storage_provider=provider,
                    storage_key=storage_key,
                    mime_type=mime,
                    size_bytes=int(doc["size_bytes"]),
                    sha256=checksum,
                    chunks=int(doc["chunks"]),
                    status="completed",
                    uploaded_at=doc["uploaded_at"],
                    updated_at=doc["uploaded_at"],
                )
            )
            session.add(
                DocumentProcessingJobModel(
                    id=f"mig_{doc_id}",
                    document_id=doc_id,
                    user_id=doc["user_id"],
                    status="completed",
                    attempts=1,
                    created_at=doc["uploaded_at"],
                    updated_at=doc["uploaded_at"],
                )
            )
            stats["documents"]["imported"] += 1
        session.flush()

        for idx, chunk in enumerate(data.get("chroma_chunks", [])):
            chunk_id = str(chunk["id"])
            if session.get(DocumentChunkModel, chunk_id):
                stats["document_chunks"]["skipped"] += 1
                continue

            meta = dict(chunk.get("metadata") or {})
            doc_id = meta.get("doc_id")
            user_id = meta.get("user_id")
            embedding = chunk.get("embedding") or []
            if not doc_id or not user_id or not embedding or not session.get(DocumentModel, doc_id):
                stats["document_chunks"]["failed"] += 1
                continue

            session.add(
                DocumentChunkModel(
                    id=chunk_id,
                    document_id=str(doc_id),
                    user_id=str(user_id),
                    chunk_index=idx,
                    content=chunk.get("document", ""),
                    metadata_json=json.dumps(meta),
                    embedding=[float(v) for v in embedding],
                )
            )
            stats["document_chunks"]["imported"] += 1

    return {
        "dry_run": False,
        "manifest_counts": manifest["counts"],
        "stats": stats,
    }


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Import NEXUS AI backup bundle.")
    parser.add_argument("--bundle-dir", required=True, help="Path to backup directory.")
    parser.add_argument("--dry-run", action="store_true", help="Validate without importing.")
    args = parser.parse_args(argv)

    result = import_bundle(Path(args.bundle_dir), dry_run=args.dry_run)
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

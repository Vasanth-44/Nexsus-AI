"""Verify backup bundle integrity and post-import database, object storage, and vector parity."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
from typing import Any, Dict, List, Optional

from sqlalchemy import func, select

from app.db.models import (
    ConversationMessageModel,
    ConversationThreadModel,
    DocumentChunkModel,
    DocumentModel,
    RoadmapModel,
    UserModel,
    UserProgressModel,
)
from app.db.session import get_db_session
from app.repositories.vector_repository import PgVectorRepository
from app.storage.factory import get_object_storage
from scripts.import_data import validate_bundle


def verify_migration(bundle_dir: Path) -> Dict[str, Any]:
    validated = validate_bundle(bundle_dir)
    manifest = validated["manifest"]
    data = validated["data"]
    expected = manifest["counts"]

    storage = get_object_storage()
    mismatches: List[str] = []
    file_checks: List[Dict[str, Any]] = []
    vector_verified = False

    with get_db_session() as session:
        actual = {
            "users": int(session.scalar(select(func.count(UserModel.id))) or 0),
            "progress": int(session.scalar(select(func.count(UserProgressModel.id))) or 0),
            "conversation_threads": int(
                session.scalar(select(func.count(ConversationThreadModel.thread_id))) or 0
            ),
            "conversation_messages": int(
                session.scalar(select(func.count(ConversationMessageModel.id))) or 0
            ),
            "roadmaps": int(session.scalar(select(func.count(RoadmapModel.id))) or 0),
            "documents": int(session.scalar(select(func.count(DocumentModel.id))) or 0),
            "document_chunks": int(
                session.scalar(select(func.count(DocumentChunkModel.id))) or 0
            ),
        }

        expected_progress = expected["skills"] + expected["projects"]
        checks = {
            "users": (expected["users"], actual["users"]),
            "progress": (expected_progress, actual["progress"]),
            "conversation_threads": (
                expected["conversation_threads"],
                actual["conversation_threads"],
            ),
            "conversation_messages": (
                expected["conversation_messages"],
                actual["conversation_messages"],
            ),
            "roadmaps": (expected["roadmaps"], actual["roadmaps"]),
            "documents": (expected["documents"], actual["documents"]),
            "document_chunks": (expected["chroma_chunks"], actual["document_chunks"]),
        }
        for label, (exp_count, act_count) in checks.items():
            if act_count < exp_count:
                mismatches.append(f"{label}: expected >= {exp_count}, found {act_count}")

        # Verify stored document files & SHA-256 checksums
        for doc in data.get("documents", []):
            row = session.get(DocumentModel, doc["id"])
            if not row:
                mismatches.append(f"Missing DocumentModel row: {doc['id']}")
                continue
            exists = storage.exists(row.storage_key)
            sha_ok = False
            if exists and row.sha256:
                downloaded = storage.download_bytes(row.storage_key)
                sha_ok = hashlib.sha256(downloaded).hexdigest() == row.sha256
            elif exists:
                sha_ok = True
            file_checks.append(
                {
                    "doc_id": doc["id"],
                    "exists": exists,
                    "checksum_ok": sha_ok,
                }
            )
            if not exists or not sha_ok:
                mismatches.append(f"Storage verification failed for document {doc['id']}")

        # Verify vector similarity retrieval using first exported chunk embedding
        first_chunk = next(
            (c for c in data.get("chroma_chunks", []) if c.get("embedding")), None
        )
        if first_chunk:
            meta = first_chunk.get("metadata") or {}
            uid = meta.get("user_id")
            if uid:
                hits = PgVectorRepository(session).similarity_search(
                    user_id=str(uid),
                    query_embedding=[float(x) for x in first_chunk["embedding"]],
                    k=1,
                )
                vector_verified = len(hits) >= 1 and hits[0].user_id == str(uid)
                if not vector_verified:
                    mismatches.append("Vector retrieval check returned no matching chunk.")
        else:
            vector_verified = True

    return {
        "verified": len(mismatches) == 0,
        "expected_counts": expected,
        "actual_counts": actual,
        "file_checks": file_checks,
        "vector_retrieval_verified": vector_verified,
        "mismatches": mismatches,
    }


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Verify migrated NEXUS AI PostgreSQL & storage data.")
    parser.add_argument("--bundle-dir", required=True, help="Path to backup directory.")
    args = parser.parse_args(argv)

    report = verify_migration(Path(args.bundle_dir))
    print(json.dumps(report, indent=2))
    return 0 if report["verified"] else 1


if __name__ == "__main__":
    raise SystemExit(main())

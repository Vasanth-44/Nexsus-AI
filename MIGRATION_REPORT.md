# NEXUS AI — Data Migration Report

**Report Date:** 2026-12-28  
**Migration Tooling Status:** Implemented & Tested Offline | **Production Cutover:** Pending Explicit Approval & Credentials

---

## 1. Source Data Assessment

| Environment | Observed Contents | Preservation Status |
|---|---|---|
| **Local SQLite (`nexus.db`)** | 8 tables initialized, **0 user rows** | Preserved untouched (`nexus.db` not deleted/modified) |
| **Local ChromaDB (`chroma_db/`)** | Segment binaries without `chroma.sqlite3` (`Collections: []`) | Preserved untouched |
| **Local Uploads (`uploads/`)** | `uploads/MAIN.pdf` (`142,595` bytes, tracked in git) | Preserved untouched |
| **Live Render (`https://nexsus-ai-7gcu.onrender.com`)** | Running commit `3450ad8` on ephemeral container filesystem (`database: connected`) | **Not yet exported** (no SSH/live export secret configured; Render not redeployed) |

---

## 2. Migration Tooling Verification (Automated Test)

Verified in `tests/test_export_backup.py::test_full_export_import_idempotency_and_verification`:
- **Export (`scripts/export_data.py`):** Exported synthetic legacy SQLite (`users`, `skills`, `projects`, `conversation_threads`, `conversation_messages`, `roadmaps`, `documents`), real ChromaDB `nexus_documents` vectors (`384` dims), and uploaded files with SHA-256 checksums.
- **Import (`scripts/import_data.py`):**
  - Validated `schema_version == "1.0"`, `data_sha256`, and per-file SHA-256 checksums.
  - Imported all records into the new 10-table SQLAlchemy schema (`user_progress`, `roadmaps` + `roadmap_milestones`, `documents` + `document_processing_jobs`, `document_chunks`) + `ObjectStorageService`.
  - Re-ran import to verify **100% idempotency** (`imported: 0`, `skipped: 1` for duplicate entities).
- **Verify (`scripts/verify_migration.py`):** Confirmed source-vs-destination record count parity, SHA-256 file integrity on downloaded bytes, and vector similarity retrieval (`"verified": true`, `"vector_retrieval_verified": true`).

---

## 3. Live PostgreSQL & Cloudflare R2 Status
- **Live Neon Cutover:** **NOT EXECUTED** (awaiting user's `DATABASE_URL` / `DIRECT_DATABASE_URL` and production data confirmation).
- **Live R2 Cutover:** **NOT EXECUTED** (awaiting user's Cloudflare R2 bucket & API credentials).
- **Live `test_live_postgresql_pgvector_integration`:** Skipped automatically during offline `pytest` until `TEST_DATABASE_URL` is supplied.

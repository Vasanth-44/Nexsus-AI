# 02 — Data & Storage Architecture

## 1. Entity Relationship Diagram

```mermaid
erDiagram
    users ||--o{ conversation_threads : owns
    users ||--o{ roadmaps : owns
    users ||--o{ roadmap_milestones : owns
    users ||--o{ user_progress : tracks
    users ||--o{ documents : uploads
    users ||--o{ document_chunks : owns
    users ||--o{ document_processing_jobs : owns

    conversation_threads ||--o{ conversation_messages : contains
    roadmaps ||--o{ roadmap_milestones : contains
    documents ||--o{ document_chunks : splits_into
    documents ||--o{ document_processing_jobs : tracks

    users {
        string id PK
        string email UK
        string full_name
        string password_hash
        string created_at
        string updated_at
    }

    conversation_threads {
        string user_id PK,FK
        string thread_id PK
        string title
        bool is_pinned
        bool is_archived
        string created_at
        string updated_at
    }

    conversation_messages {
        int id PK
        string user_id FK
        string thread_id FK
        string role
        text content
        string agent_type
        string feedback
        string created_at
    }

    roadmaps {
        string id PK
        string user_id FK
        text goal
        string current_level
        text skill_gaps_json
        text roadmap_json
        text phases_json
        text projects_json
        text next_steps_json
        int version
        string created_at
        string updated_at
    }

    roadmap_milestones {
        int id PK
        string roadmap_id FK
        string user_id FK
        string milestone_id
        string phase_id
        string phase_title
        text title
        bool completed
        string skill_name
        int sort_order
    }

    user_progress {
        int id PK
        string user_id FK
        string item_type
        string item_name
        int progress
        string status
    }

    documents {
        string id PK
        string user_id FK
        string filename
        string storage_provider
        text storage_key
        string mime_type
        int size_bytes
        string sha256
        int chunks
        string status
        string uploaded_at
    }

    document_chunks {
        string id PK
        string document_id FK
        string user_id FK
        int chunk_index
        text content
        text metadata_json
        vector_384 embedding
        string created_at
    }

    document_processing_jobs {
        string id PK
        string document_id FK
        string user_id FK
        string status
        int attempts
        text error_message
    }

    audit_logs {
        int id PK
        string user_id
        string action
        string resource_type
        string resource_id
        string correlation_id
        string ip_address
        text metadata_json
        string created_at
    }
```

---

## 2. Indexing Strategy

| Table | Index / Constraint | Purpose |
|---|---|---|
| `users` | `UNIQUE(email)`, `idx_users_email(email)` | O(1) login email lookup & uniqueness guarantee |
| `conversation_threads` | `PK(user_id, thread_id)`, `idx_threads_user_updated(user_id, updated_at)` | Tenant-isolated thread fetch sorted by recent activity |
| `conversation_messages` | `idx_conversation_user_thread(user_id, thread_id, id)` | Ordered message hydration without full table scan |
| `roadmaps` | `idx_roadmaps_user_updated(user_id, updated_at)` | Fast newest-first roadmap listing per user |
| `roadmap_milestones` | `UNIQUE(roadmap_id, milestone_id)`, `idx_milestones_user_roadmap(user_id, roadmap_id)` | Idempotent milestone updates & tenant ownership check |
| `user_progress` | `UNIQUE(user_id, item_type, item_name)`, `CHECK(progress BETWEEN 0 AND 100)` | Atomic skill/project upserts & invariant enforcement |
| `documents` | `idx_documents_user(user_id, uploaded_at)` | Paginated user document dashboard |
| `document_chunks` | `idx_chunks_user_doc(user_id, document_id, chunk_index)` | Filtered chunk lookup & cascade/manual deletion |
| `document_chunks` | `ix_document_chunks_embedding_hnsw USING hnsw (embedding vector_cosine_ops)` | Sub-linear approximate nearest neighbor cosine search (`<=>`) |
| `audit_logs` | `idx_audit_user_created(user_id, created_at)` | Security audit trail queries per user |

---

## 3. Vector Storage & pgvector Design

- **Embedding Model:** `sentence-transformers/all-MiniLM-L6-v2` (**384 dimensions**).
- **Distance Metric:** Cosine distance (`vector_cosine_ops` / `<=>`), normalized to similarity score `1 - distance`.
- **Why HNSW over IVFFlat:**
  - HNSW does not require a training step or `lists` recalibration as chunk counts grow from 0 to 50,000.
  - Works immediately after migration on an empty `document_chunks` table.
  - Fits comfortably within Neon Free's **1 GB** storage quota (~3–4 KB per chunk including HNSW graph overhead).
- **Tenant Isolation:** Every vector query executes `WHERE user_id = :authenticated_user_id` before ranking, preventing cross-tenant vector leakage.

---

## 4. Object Storage Design (Cloudflare R2)

- **Bucket Policy:** Private bucket only (no public ACLs, no public bucket domain).
- **Key Structure:** `<sanitized_user_id>/<doc_id>/<sanitized_filename>`.
- **Validation:** Extension allowlist (`.pdf`, `.txt`), max byte cap (`MAX_UPLOAD_BYTES`, default 10 MB), PDF `%PDF-` magic header verification, UTF-8 text validation.
- **Integrity:** SHA-256 computed on upload and persisted in `documents.sha256` and R2 object metadata.
- **Access:** Downloads generate time-limited S3v4 presigned URLs (default 300s) only after verifying JWT ownership (`user_id == current_user.id`).

---

## 5. Data Ownership, Retention & Backup Strategy

- **Ownership:** Every domain row carries `user_id` with `ON DELETE CASCADE` from `users.id`.
- **Retention:** User-triggered deletions (`DELETE /documents/...`, `DELETE /nexus/history/...`, `DELETE /roadmap/...`) cascade to chunks, milestones, messages, and R2 objects immediately.
- **Backups:**
  - Automated snapshots: Neon Free provides a **6-hour copy-on-write history window** and branching.
  - Portable backups: `pg_dump` (via `DIRECT_DATABASE_URL`) + `scripts/export_data.py` producing SHA-256 verified bundles (`manifest.json` + `data.json` + `files/`), verified with `scripts/verify_migration.py`.

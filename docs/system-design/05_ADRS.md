# 05 — Architectural Decision Records (ADRs)

## ADR-001: Migrate Relational Persistence from SQLite to Managed PostgreSQL (Neon)
- **Context:** Render Free has an ephemeral filesystem; local SQLite (`nexus.db`) loses all accounts, threads, roadmaps, and progress on container restart/redeploy and lacks concurrent multi-writer safety.
- **Decision:** Migrate to SQLAlchemy 2.x + Alembic targeting **Neon PostgreSQL Free** (`DATABASE_URL` pooled + `DIRECT_DATABASE_URL` direct).
- **Alternatives:** Render Paid Persistent Disk ($7+/mo), Supabase Free Postgres (500 MB, 7-day hard inactivity pause).
- **Trade-offs:** Neon scales compute to zero after 5 minutes of inactivity (causing ~1–2s cold wake-up latency) and caps free compute at 100 CU-hours/month, vs 1 GB free storage and no 7-day hard pause.
- **Consequences:** Full ACID transactions, foreign keys with `ON DELETE CASCADE`, normalized `roadmap_milestones`, and zero dependence on Render's local filesystem.

## ADR-002: Migrate Vector Storage from Local ChromaDB to `pgvector` (HNSW)
- **Context:** Local ChromaDB stored HNSW binaries and `chroma.sqlite3` on local disk, risking data loss and separating vector metadata from relational `documents`.
- **Decision:** Store 384-dim `all-MiniLM-L6-v2` embeddings in PostgreSQL `document_chunks` using `pgvector` `vector(384)` and an HNSW cosine index (`vector_cosine_ops`), behind `VectorRepository`.
- **Alternatives:** Pinecone Free, Qdrant Cloud Free, Chroma Cloud.
- **Trade-offs:** Shares Neon's 1 GB database quota (sufficient for ~50,000+ 384-dim chunks), avoids adding another external vendor/credential, and guarantees transactional consistency + cascade delete between `documents` and `document_chunks`.
- **Consequences:** Zero orphan vectors when deleting documents or users; SQL `WHERE user_id = ?` enforces strict tenant isolation.

## ADR-003: Migrate Local File Uploads to Private Cloudflare R2 Object Storage
- **Context:** Uploaded PDF/TXT documents were stored in `uploads/` on Render's ephemeral disk.
- **Decision:** Abstract file I/O behind `ObjectStorageService` with `CloudflareR2StorageService` (`boto3` S3v4) writing to a private R2 bucket (`<user_id>/<doc_id>/<filename>`), plus `LocalObjectStorageService` for offline tests.
- **Alternatives:** Supabase Storage (1 GB cap, 5 GB egress), AWS S3 (free tier expires after 12 months).
- **Trade-offs:** Adds Cloudflare R2 credentials (`R2_ACCOUNT_ID`, `R2_BUCKET_NAME`, `R2_ACCESS_KEY_ID`, `R2_SECRET_ACCESS_KEY`) alongside Neon, in exchange for **10 GB permanent free storage** and **$0 egress**.
- **Consequences:** Private documents are never publicly exposed; downloads use short-lived signed URLs after JWT ownership verification.

## ADR-004: Database Connection Pooling & Dual URL Strategy (Neon)
- **Context:** Serverless Postgres providers limit raw connections and break DDL/prepared statements over transaction poolers.
- **Decision:** Use SQLAlchemy `QueuePool` (`pool_pre_ping=True`, `pool_recycle=300`, `pool_size=5`, `max_overflow=5`) with `DATABASE_URL` (Neon pooler) for runtime API traffic, and `DIRECT_DATABASE_URL` for Alembic migrations and `PostgresSaver.setup()`.
- **Alternatives:** `NullPool` per request (adds TLS handshake latency on every request).
- **Consequences:** Fast connection reuse with automatic recovery from Neon idle-suspend resets.

## ADR-005: HS256 JWT Authentication with SHA-256 + bcrypt Password Hashing
- **Context:** Original app relied on a client-editable `user_id` in `localStorage`.
- **Decision:** Authenticate via `/auth/register` and `/auth/login`, hash passwords with SHA-256 pre-hash + `bcrypt`, issue HS256 JWTs, and derive `user_id` solely from the verified token (`403` on mismatch).
- **Alternatives:** Session cookies stored in DB, external Auth0/Clerk.
- **Trade-offs:** Stateless verification requires no extra DB session lookup beyond `users` existence check; relies on 24h expiration instead of a revocation blocklist.

## ADR-006: Durable LangGraph Checkpointing with `PostgresSaver`
- **Context:** `InMemorySaver()` lost internal graph checkpoint state whenever the Render process restarted.
- **Decision:** Use `langgraph-checkpoint-postgres` (`PostgresSaver` + `psycopg_pool.ConnectionPool`) when `DATABASE_URL` is PostgreSQL, falling back to `InMemorySaver` in offline SQLite unit tests, while keeping human-readable chat UI history in `conversation_threads` / `conversation_messages`.
- **Alternatives:** Only storing raw chat messages without graph checkpoints.
- **Consequences:** Clean separation between user-facing thread UI history and internal LangGraph state checkpoints, with joint cleanup on thread deletion.

## ADR-007: Free-Tier Infrastructure Selection (Option B: Neon + R2 + Render + Vercel)
- **Context:** Needed a $0/month production stack with zero credit-card requirement and no 7-day hard database pause.
- **Decision:** Vercel (Next.js) + Render Free (FastAPI) + Neon Free (Postgres + `pgvector`) + Cloudflare R2 Free (private object storage).
- **Alternatives:** Option A (Unified Supabase Free — simpler single vendor, but pauses after 7 days of inactivity and has 500 MB DB / 1 GB file caps).
- **Consequences:** Automatic compute wake-up on Neon, 1 GB DB + 10 GB zero-egress R2 storage, all wrapped behind provider-independent interfaces.

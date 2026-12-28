# 04 — Distributed Systems, Reliability & Operations Runbook

## 1. Distributed Systems Engineering Concepts in NEXUS AI

- **Stateless Application Servers:** FastAPI on Render holds zero authoritative state in memory or local disk. Sessions use stateless HS256 JWTs; conversations, roadmaps, progress, vector chunks, and LangGraph checkpoints all reside in Neon PostgreSQL, and binary files reside in Cloudflare R2.
- **Persistent Storage:** Split cleanly between transactional/vector state (Neon PostgreSQL + `pgvector`) and immutable/large binary objects (Cloudflare R2 private buckets).
- **Database Connection Pooling:** SQLAlchemy `QueuePool` (`pool_size=5`, `max_overflow=5`, `pool_pre_ping=True`, `pool_recycle=300`) connects to Neon's pooled endpoint (`DATABASE_URL`), while Alembic DDL and `PostgresSaver.setup()` use `DIRECT_DATABASE_URL`.
- **Multi-Tenancy & Tenant Isolation:** Every table scopes queries by `user_id` derived exclusively from the verified JWT `sub` claim (`403` on mismatched `user_id`). Vector queries enforce `WHERE user_id = ?`, and object keys are prefixed with `<user_id>/<doc_id>/`.
- **Transaction Management:** `get_db_session()` opens one SQLAlchemy session per operation, commits on success, rolls back on exception, and always closes cleanly.
- **Idempotency:** Progress upserts (`uq_user_progress_item`), thread creation (`ON CONFLICT DO NOTHING`), milestone toggles, and migration imports (`scripts/import_data.py` duplicate detection) are idempotent.
- **Retry Mechanisms:** `CloudflareR2StorageService` configures botocore `standard` retry mode (3 attempts); Google GenAI SDK applies internal exponential backoff; frontend `api.ts` implements `AbortController` timeouts.
- **Failure Isolation & Graceful Degradation:**
  - If `GOOGLE_API_KEY` is missing -> `LLMConfigurationError` returns HTTP `503` cleanly without leaking secrets.
  - If `router_node` hits a transient LLM error -> keyword routing fallback selects the specialist.
  - If Tavily fails -> `web_search` returns a safe unavailability message rather than crashing the graph.
  - If RAG fails -> specialist agents continue with progress + conversation context.
- **Timeouts:** `DB_CONNECT_TIMEOUT=10s`, R2 `connect_timeout=10s` / `read_timeout=30s`, frontend `fetch` timeouts (`10s` health, `45s` standard, `90s` AI/upload).
- **Rate Limiting:** Sliding-window per-IP/route-prefix limiter (`RATE_LIMIT_PER_MINUTE=120`, `AUTH_RATE_LIMIT_PER_MINUTE=30`) returning HTTP `429` with `Retry-After: 60`.
- **Caching Trade-offs:** In-process singleton caching is used only for read-only configuration/models (`get_embeddings()`, `get_llm()`, `get_object_storage()`, `get_engine()`). Redis was intentionally **not** added to avoid unnecessary free-tier vendor sprawl and mandatory infra coupling.
- **Horizontal Scaling:** Because servers are stateless and `PostgresSaver` stores LangGraph checkpoints in PostgreSQL, multiple FastAPI instances can run behind a load balancer without sticky sessions (rate limiting would move to Redis/edge if scaling beyond 1 instance).
- **Database & Vector Indexing:** Composite B-tree indexes cover all hot per-user queries; `pgvector` HNSW index (`vector_cosine_ops`) accelerates approximate nearest-neighbor retrieval.
- **Eventual Consistency:** Document upload creates the `documents` row (`status="processing"`) before chunk embedding, transitioning to `status="completed"` once all chunks are committed (`document_processing_jobs` tracks failures/attempts).
- **Data Integrity:** PostgreSQL `FOREIGN KEY ... ON DELETE CASCADE`, `CHECK (progress BETWEEN 0 AND 100)`, `UNIQUE` constraints, SHA-256 checksums on every uploaded document and backup bundle.
- **Backup & Recovery:** Neon 6-hour copy-on-write history + `pg_dump` + versioned SHA-256 backup bundles (`scripts/export_data.py` / `scripts/import_data.py` / `scripts/verify_migration.py`).

---

## 2. Observability & Operational Investigation Runbook

All logs emit structured JSON with `timestamp`, `level`, `correlation_id` (`X-Correlation-ID`), `method`, `path`, `status_code`, `duration_ms`, and `error_category`, with automatic redaction (`redact_sensitive`) for Bearer tokens, Postgres passwords, Gemini keys, and Tavily keys.

### Liveness vs Readiness
- **Liveness (`GET /health/live`):** Returns `200 {"status": "alive"}` whenever the FastAPI process is serving requests.
- **Readiness (`GET /health`, `GET /health/ready`):** Actively runs `SELECT 1` on PostgreSQL and `head_bucket` / health check on Object Storage, returning `503` if any critical persistence dependency is unreachable.

### Incident Investigation Guide
| Symptom | Where to Check | Likely Cause & Fix |
|---|---|---|
| `/health/ready` returns `503` (`database: error`) | Render logs (`correlation_id`), Neon Console | Invalid `DATABASE_URL`, missing `sslmode=require`, or Neon project suspended/quota hit. |
| `/health/ready` returns `503` (`storage: error`) | Render logs, Cloudflare R2 dashboard | Incorrect `R2_BUCKET_NAME`, `R2_ACCOUNT_ID`, or expired R2 API token. |
| `/nexus/ask` returns `503` | Render env vars | Missing `GOOGLE_API_KEY` / `GEMINI_API_KEY`. |
| Research answers say search unavailable | Render env vars, Tavily usage dashboard | Missing/invalid `TAVILY_API_KEY` or Tavily quota exceeded. |
| High latency on first request | Render + Neon metrics | Render Free cold start (~30–50s) + Neon 5-min scale-to-zero wakeup (~1–2s) + lazy loading `all-MiniLM-L6-v2` on first upload/search. |
| Upload fails with `400` | Application logs | Invalid PDF signature (`%PDF-`), non-UTF-8 TXT, empty file, or size > `MAX_UPLOAD_BYTES` (10 MB). |

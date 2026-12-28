# NEXUS AI — Architecture Audit

**Audit Date:** 2026-12-28  
**Repository:** `Vasanth-44/Nexsus-AI` (`main` @ `3450ad8`)  
**Live Backend Inspected:** `https://nexsus-ai-7gcu.onrender.com` (HTTP 200 on `/` and `/health`, OpenAPI verified)

---

## 1. Existing Architecture Overview

NEXUS AI is a two-tier full-stack AI web application:

- **Frontend:** Next.js 14 (App Router, React 18, TypeScript, Tailwind CSS, Framer Motion) in `frontend/`, communicating via `/api/backend/*` Next.js rewrite proxy (`frontend/next.config.mjs`) -> `NEXT_PUBLIC_API_URL` (default `http://127.0.0.1:8000`).
- **Backend:** Python 3.13 FastAPI application (`app/main.py`) with 6 mounted routers:
  - `/auth` (`app/routes/auth.py`)
  - `/nexus` (`app/routes/nexus.py`)
  - `/roadmap` (`app/routes/roadmap.py`)
  - `/career` (`app/routes/career.py`)
  - `/documents` (`app/routes/documents.py`)
  - `/progress` (`app/routes/progress.py`)
- **AI Orchestration:**
  - `app/agents/nexus_graph.py`: LangGraph `StateGraph` (`START -> memory -> progress -> rag -> router -> [research | roadmap | learning | career] -> END`) compiled with `InMemorySaver()`.
  - `app/agents/graph.py`: LangGraph `StateGraph` (`goal_analyzer -> skill_gap_analyzer -> roadmap_generator -> END`).
  - `app/agents/research_agent.py`: LangGraph `StateGraph` (`search [Tavily] -> analyze [Gemini] -> END`).
  - `app/agents/career_analyzer.py`: Structured Gemini output (`CareerAnalysis`).
  - `app/services/llm.py`: Lazy-initialized `ChatGoogleGenerativeAI` (`GEMINI_MODEL`, default `gemini-1.5-flash`).
- **Persistence (Currently Local Filesystem):**
  - Relational data: Local SQLite (`nexus.db` via `NEXUS_DATA_DIR` / `NEXUS_DB_PATH`).
  - Vector embeddings: Local ChromaDB (`chroma_db/` via `NEXUS_DATA_DIR` / `CHROMA_PERSIST_DIR`), collection `"nexus_documents"`, embedding model `sentence-transformers/all-MiniLM-L6-v2` (384 dimensions).
  - Uploaded files: Local filesystem (`uploads/<user_id>/<doc_id>_<filename>` via `NEXUS_DATA_DIR` / `UPLOAD_DIR`).
  - LangGraph checkpoints: Process RAM (`InMemorySaver()`), hydrated on cold start from SQLite `conversation_messages` in `app/routes/nexus.py`.

---

## 2. Current Data Flow

1. **Auth Flow:** `POST /auth/register` or `/auth/login` -> `bcrypt` (SHA-256 pre-hash) verified against SQLite `users` -> HS256 JWT returned (`JWT_SECRET_KEY`). Protected routes enforce `get_current_user` + `resolve_authorized_user_id`.
2. **Assistant Flow:** `POST /nexus/ask` -> checks `nexus_graph.get_state(config)`; if empty in RAM, hydrates prior turns from `conversation_messages` -> runs `memory_node` (SQLite `skills`/`projects`) -> `progress_node` (`is_progress_message` + optional LLM extraction) -> `rag_node` (ChromaDB similarity search filtered by `user_id`) -> `router_node` -> specialist node -> appends user & assistant messages + updates `conversation_threads` in SQLite.
3. **Roadmap Flow:** `POST /roadmap` -> runs `graph.invoke(...)` -> saves JSON blobs + phases/milestones into SQLite `roadmaps` -> `PATCH /roadmap/{id}/milestones/{m_id}` updates `phases_json` and syncs linked skill percentage into SQLite `skills`.
4. **Document RAG Flow:** `POST /documents/upload` -> saves bytes to `uploads/<user_id>/<doc_id>_<filename>` -> `pypdf` / UTF-8 text extraction + `RecursiveCharacterTextSplitter(1000, 200)` -> embeds with `all-MiniLM-L6-v2` into ChromaDB (`user_id`, `doc_id`, `source` metadata) -> records metadata in SQLite `documents`.

---

## 3. Existing Database Schema & Entity Relationships

Verified from `app/services/database.py` and inspected against local `nexus.db`:

| Table | Columns | Primary Key | Foreign Keys | Indexes |
|---|---|---|---|---|
| `users` | `id`, `email` (UNIQUE), `full_name`, `password_hash`, `created_at` | `id` | None | `idx_users_email(email)` |
| `skills` | `user_id`, `skill`, `progress`, `status` | `(user_id, skill)` | None | PK |
| `projects` | `user_id`, `project`, `progress`, `status` | `(user_id, project)` | None | PK |
| `documents` | `id`, `user_id`, `filename`, `file_path`, `size_bytes`, `chunks`, `uploaded_at` | `id` | None | `idx_documents_user(user_id, uploaded_at DESC)` |
| `conversation_threads` | `user_id`, `thread_id`, `title`, `created_at`, `updated_at` | `(user_id, thread_id)` | None | `idx_threads_user_updated(user_id, updated_at DESC)` |
| `conversation_messages` | `id` (AUTOINCREMENT), `user_id`, `thread_id`, `role`, `content`, `agent_type`, `created_at` | `id` | None | `idx_conversation_user_thread(user_id, thread_id, id)` |
| `roadmaps` | `id`, `user_id`, `goal`, `current_level`, `skill_gaps_json`, `roadmap_json`, `phases_json`, `projects_json`, `next_steps_json`, `created_at`, `updated_at` | `id` | None | `idx_roadmaps_user_updated(user_id, updated_at DESC)` |

### Structural Gaps Found
- **Zero Foreign Key Constraints:** `user_id` is stored logically across tables without `REFERENCES users(id) ON DELETE CASCADE`, and `conversation_messages` has no FK to `conversation_threads`.
- **JSON Blobs in `roadmaps`:** Milestones are embedded inside `phases_json` rather than normalized into `roadmap_milestones`, limiting relational queries and atomic milestone updates.
- **No `document_chunks` / `document_processing_jobs` / `audit_logs` Tables:** Chunk text and embeddings exist only inside ChromaDB (`chroma_db/`).
- **Local Artifact Snapshot Observed (2026-12-28):**
  - Local `nexus.db`: All 8 SQLite tables exist with `0` rows.
  - Local `uploads/`: Contains `uploads/MAIN.pdf` (142,595 bytes, tracked in git).
  - Local `chroma_db/`: Contains HNSW segment binaries under `de94641a-c7df-44c1-96ce-298223d09547/` (`167,600` bytes), but `chroma.sqlite3` is gitignored/absent so `chromadb.PersistentClient` reports `Collections: []`.
  - Live Render (`https://nexsus-ai-7gcu.onrender.com`): Responds HTTP 200 on `/` and `/health` (`database: "connected"`, `llm_configured: true`, `tavily_configured: true`) with all 18 routes present in `/openapi.json`.

---

## 4. Storage Dependency Map (Files to Abstract/Migrate)

| Concern | Current Files | Current Mechanism |
|---|---|---|
| DB Connection & DDL | `app/services/database.py` | Raw `sqlite3.connect(get_db_path())` per call; no pooling |
| Auth Persistence | `app/services/auth_service.py` | Direct SQLite queries in `register_user`, `get_user_by_email`, `get_user_by_id` |
| Conversation Persistence | `app/services/conversation_store.py` | Direct SQLite queries (`threads` + `messages`) |
| Roadmap Persistence | `app/services/roadmap_store.py` | Direct SQLite queries with JSON serialization |
| Progress Persistence | `app/services/progress_store.py` | Direct SQLite `ON CONFLICT` upserts |
| Document Metadata & Disk | `app/services/document_store.py` | SQLite `documents` + `Path.write_bytes()` on local disk |
| Vector Store | `app/services/vector_store.py`, `app/services/rag_service.py` | `langchain_chroma.Chroma` + `HuggingFaceEmbeddings("sentence-transformers/all-MiniLM-L6-v2")` |
| Text Extraction | `app/services/document_processor.py` | `pypdf.PdfReader` / `Path.read_text()` (expects local file path) |
| Graph Checkpointer | `app/agents/nexus_graph.py` | `InMemorySaver()` (RAM only; lost on restart) |

---

## 5. Existing API Contracts (Verified Live on Render OpenAPI)

- `GET /`, `GET /health`
- `POST /auth/register`, `POST /auth/login`, `GET /auth/me`
- `POST /nexus/ask`, `GET /nexus/threads`, `POST /nexus/threads`, `GET|PATCH|DELETE /nexus/history/{user_id}/{thread_id}`
- `POST /roadmap`, `GET /roadmap`, `GET /roadmap/{roadmap_id}`, `PATCH /roadmap/{roadmap_id}/milestones/{milestone_id}`, `DELETE /roadmap/{roadmap_id}`
- `POST /career/analyze`
- `GET /documents/{user_id}`, `POST /documents/upload`, `DELETE /documents/{user_id}/{doc_id}`
- `GET /progress/{user_id}`, `POST|DELETE /progress/{user_id}/skill`, `POST|DELETE /progress/{user_id}/project`

---

## 6. Deployment Dependencies & Current Limitations

- **Render Free (`render.yaml`):** Runs `uvicorn app.main:app --host 0.0.0.0 --port $PORT` on Python `3.13`. Render Free **does not support Persistent Disks**, and `NEXUS_DATA_DIR` is unset on the live service.
- **Data-Loss Risk (CRITICAL):** Any Render restart, spin-down recovery, or redeploy wipes the container's writable filesystem — destroying live SQLite accounts, threads, roadmaps, progress, ChromaDB collections, and uploaded PDFs/TXTs.
- **No Unauthenticated Export Access:** The live Render service currently has **no admin export endpoint** and no SSH/shell access from this environment, meaning any live data currently on Render's ephemeral disk cannot be read locally unless an administrator-authenticated export endpoint is either already present or carefully handled during transition (note: deploying a new endpoint on Render Free **triggers a fresh container**, which wipes ephemeral Render disk data!).
- **Memory & Cold Start Footprint on Render Free (512 MB RAM):** Loading `sentence-transformers/all-MiniLM-L6-v2` + `torch` + `chromadb` inside a single Render Free instance risks tight RAM usage during concurrent uploads.

---

## 7. Migration Risk Analysis

1. **Render Redeploy Wipe Risk:** Pushing/redeploying Render Free replaces the ephemeral container filesystem, losing any unexported runtime data on `nexsus-ai-7gcu.onrender.com`.
2. **Database Connection Exhaustion:** Unmanaged per-request connections or direct connections without pooling can exhaust free-tier PostgreSQL connection limits; must use SQLAlchemy connection pooling + pooler URL (`pgbouncer`/Supavisor) safely.
3. **Embedding Dimension Mismatch:** `sentence-transformers/all-MiniLM-L6-v2` produces **384-dimensional** vectors; `pgvector` schema must enforce `vector(384)` and match cosine distance (`<=>`).
4. **In-Request Upload Latency/Memory:** Large PDFs parsed + embedded synchronously can time out or OOM a 512 MB container; need upload size limits, batched embeddings, and processing job tracking (`document_processing_jobs`).

---

## 8. Recommended Cloud-Native Target Architecture

- **Database + Vector Store:** Managed **PostgreSQL + `pgvector`** (SQLAlchemy 2.x + Alembic migrations + `pgvector` `vector(384)` column with HNSW index on `document_chunks`), accessed via repository interfaces (`app/repositories/`).
- **Object Storage:** **Private object storage bucket** (Supabase Storage or Cloudflare R2) with user-scoped object keys (`{user_id}/{doc_id}/{safe_filename}`), SHA-256 integrity checks, size/type validation, and signed download URLs.
- **LangGraph Persistence:** PostgreSQL-backed `PostgresSaver` (`langgraph-checkpoint-postgres` + `psycopg[binary,pool]`) alongside repository-backed `conversation_messages` / `conversation_threads`.
- **Security & Observability:** Rate limiting, security headers, strict upload limits, `audit_logs`, structured JSON logging with correlation IDs and secret redaction, and separate liveness (`/health/live`) vs readiness (`/health` / `/health/ready`) checks.

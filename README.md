# NEXUS AI

NEXUS AI is a cloud-native, multi-agent AI career and learning intelligence platform built with **FastAPI**, **LangGraph**, **Google Gemini**, **Tavily**, **Neon PostgreSQL (`pgvector`)**, **Cloudflare R2**, and **Next.js (TypeScript)**.

---

## 1. Main Features

- **JWT Authentication & Strict Tenant Isolation:** SHA-256 + `bcrypt` password hashing, HS256 JWT tokens, and server-derived `user_id` ownership verification across all endpoints, vector searches, and private objects.
- **Multi-Agent AI Assistant (`POST /nexus/ask`):** LangGraph orchestrator (`memory -> progress -> rag -> router -> [research | roadmap | learning | career]`) backed by durable PostgreSQL `PostgresSaver` checkpointing.
- **Multi-Thread Conversation Management:** Create, search (`?q=`), pin/unpin, rename, switch, and delete persistent threads with responsive desktop & mobile drawer UI.
- **Structured Interactive Roadmaps (`POST /roadmap`):** 3-step roadmap wizard persisting normalized `roadmaps` and `roadmap_milestones`, with milestone toggles synced directly to `user_progress`.
- **Career Fit Analyzer (`POST /career/analyze`):** Evaluates pasted job descriptions against a user's uploaded knowledge base via `pgvector` semantic similarity search.
- **Private Document Storage & RAG (`POST /documents/upload`):** Validates PDF (`%PDF-`) and UTF-8 TXT files (max 10 MB), uploads privately to **Cloudflare R2**, embeds 384-dim vectors (`all-MiniLM-L6-v2`) into PostgreSQL `pgvector` (HNSW), and serves short-lived signed download URLs.
- **Observability & Security Hardening:** Structured JSON logs with `X-Correlation-ID`, secret redaction, sliding-window rate limiting, HTTP security headers, `audit_logs`, and separated liveness (`/health/live`) and readiness (`/health/ready`) endpoints.

---

## 2. Architecture & System Design Documentation

Full architecture diagrams (C4 Context/Container/Component/Deployment), ER diagram, 11 sequence diagrams, ADRs, reliability runbook, and interview walkthrough live in [`docs/system-design/`](docs/system-design/README.md):

- [Architecture Audit](ARCHITECTURE_AUDIT.md)
- [Free-Tier Infrastructure Comparison](INFRASTRUCTURE_COMPARISON.md)
- [System Architecture & C4 Diagrams](docs/system-design/01_SYSTEM_ARCHITECTURE.md)
- [Data & Storage Architecture](docs/system-design/02_DATA_AND_STORAGE_ARCHITECTURE.md)
- [Request Flows (Sequence Diagrams)](docs/system-design/03_REQUEST_FLOWS.md)
- [Distributed Systems & Reliability](docs/system-design/04_DISTRIBUTED_SYSTEMS_AND_RELIABILITY.md)
- [Architectural Decision Records (ADRs)](docs/system-design/05_ADRS.md)
- [System Design Interview Guide](docs/system-design/NEXUS_SYSTEM_DESIGN_INTERVIEW.md)
- [Migration Plan](MIGRATION_PLAN.md) & [Migration Report](MIGRATION_REPORT.md)

---

## 3. Technology Stack

- **Backend:** Python 3.13, FastAPI, Pydantic, SQLAlchemy 2.x, Alembic, Uvicorn
- **Relational + Vector DB:** Neon PostgreSQL + `pgvector` (`vector(384)`, HNSW cosine index), `psycopg3` + `psycopg_pool`
- **Object Storage:** Cloudflare R2 (S3-compatible private bucket via `boto3`), with local adapter for offline tests
- **AI & Orchestration:** LangChain, LangGraph (`langgraph-checkpoint-postgres`), Google Gemini, Tavily, `sentence-transformers/all-MiniLM-L6-v2`, `pypdf`
- **Frontend:** Next.js 14 (App Router), React 18, TypeScript, Tailwind CSS, Framer Motion

---

## 4. Local Setup & Environment Variables

### Backend

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
pip install -r requirements-dev.txt
Copy-Item .env.example .env
```

Key environment variables (see `.env.example`):
- `GOOGLE_API_KEY` / `GEMINI_MODEL` (default `gemini-1.5-flash`)
- `TAVILY_API_KEY`
- `JWT_SECRET_KEY`, `JWT_EXPIRE_MINUTES`
- `DATABASE_URL` (Neon pooled URL) & `DIRECT_DATABASE_URL` (Neon direct URL for Alembic & `PostgresSaver.setup()`); leave unset for local SQLite dev mode
- `STORAGE_PROVIDER` (`r2` in production, `local` offline), `R2_ACCOUNT_ID`, `R2_BUCKET_NAME`, `R2_ACCESS_KEY_ID`, `R2_SECRET_ACCESS_KEY`
- `CORS_ORIGINS`, `RATE_LIMIT_ENABLED`, `MAX_UPLOAD_BYTES`

Run Alembic migrations & start FastAPI:

```powershell
python -m alembic upgrade head
uvicorn app.main:app --reload --port 8000
```

### Frontend

```powershell
cd frontend
npm.cmd install
Copy-Item .env.example .env.local
npm.cmd run dev
```

---

## 5. Testing

### Backend
```powershell
python -m pytest -q
# Optional live PostgreSQL + pgvector integration test:
$env:TEST_DATABASE_URL="postgresql+psycopg://..."
python -m pytest tests/test_storage_and_vector_repo.py -q
```

### Frontend
```powershell
cd frontend
npm.cmd run typecheck
npm.cmd run lint
npm.cmd run build
```

---

## 6. Safe Migration, Backup & Restore

```powershell
# Export local/source SQLite + ChromaDB + uploads with SHA-256 manifest
python scripts/export_data.py --sqlite-path nexus.db --chroma-dir chroma_db --uploads-dir uploads --output-dir backups/export_01

# Dry-run validate checksums before importing
python scripts/import_data.py --bundle-dir backups/export_01 --dry-run

# Import idempotently into PostgreSQL + pgvector + R2
python scripts/import_data.py --bundle-dir backups/export_01

# Verify record counts, SHA-256 object integrity, and vector retrieval
python scripts/verify_migration.py --bundle-dir backups/export_01
```

See [MIGRATION_PLAN.md](MIGRATION_PLAN.md) for the full production cutover and rollback procedure.

---

## 7. Deployment (Render Free + Vercel + Neon + Supabase Storage)

1. **Neon:** Create free project (`neondb`), enable `pgvector`, copy pooled (`DATABASE_URL`) and direct (`DIRECT_DATABASE_URL`) connection strings, and run `python -m alembic upgrade head`.
2. **Supabase Storage:** Create a **private** bucket (`nexus-documents`) and configure `SUPABASE_URL`, `SUPABASE_SECRET_KEY`, and `STORAGE_PROVIDER=supabase` on Render only.
3. **Render:** Configure [render.yaml](render.yaml) env vars (`ENVIRONMENT=production`, `DATABASE_URL`, `DIRECT_DATABASE_URL`, `STORAGE_PROVIDER=supabase`, `SUPABASE_*`, `GOOGLE_API_KEY`, `TAVILY_API_KEY`, `CORS_ORIGINS`, `FRONTEND_URL`), deploy, and verify `GET /health/ready` returns `200`.
4. **Vercel:** Set Root Directory to `frontend` and `NEXT_PUBLIC_API_BASE_URL=https://nexsus-ai-7gcu.onrender.com` (see [DEPLOYMENT.md](DEPLOYMENT.md)).

### Free-Tier Limitations
- **Render Free:** Spins down after inactivity (~30–60s cold start) and has ~512 MB RAM; keep `MAX_UPLOAD_BYTES=10485760`.
- **Neon Free:** 1 GB storage/project, 100 CU-hours/month, compute scales to zero after 5 minutes of inactivity (~1–2s wake-up latency).
- **Supabase Free Storage:** Private bucket storage (`nexus-documents`) with signed URL access; used exclusively for binary files, never as the relational DB.

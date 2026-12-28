# NEXUS AI — Production Deployment Guide (Render + Neon + Supabase + Vercel)

This guide covers deploying and verifying the **NEXUS AI** FastAPI backend on **Render**, backed by **Neon PostgreSQL (`pgvector` + LangGraph checkpoints)**, **Supabase Private Storage**, and a **Vercel** Next.js frontend.

---

## 1. Architecture Overview

| Component | Provider | Role |
|---|---|---|
| Backend API | **Render** (Python 3.13 Web Service) | FastAPI (`app.main:app`), LangGraph agent orchestration |
| Primary Database | **Neon PostgreSQL** (`pgvector`) | Users, conversations, roadmaps, progress, document metadata/chunks, audit logs, LangGraph checkpoints |
| Document Object Storage | **Supabase Storage** (Private bucket only) | Raw uploaded PDF/text/markdown files under user-scoped keys |
| Vercel Frontend | **Vercel** (Next.js) | Calls Render backend directly via `NEXT_PUBLIC_API_BASE_URL` |
| AI & Search | **Google Gemini** + **Tavily** | LLM reasoning + live career/learning web research |

> **Critical separation:** Neon is the **only** application database. Supabase is used **exclusively** for private object storage (`SUPABASE_URL`, `SUPABASE_SECRET_KEY`, `SUPABASE_STORAGE_BUCKET`). Never configure `NEXT_PUBLIC_` variables for any backend credential.

---

## 2. Render Service Configuration

The repository includes [render.yaml](render.yaml) and [.python-version](.python-version) (`3.13`).

- **Service Type:** Web Service
- **Runtime:** Python (`3.13` via `.python-version`)
- **Root Directory:** `.` (repository root)
- **Plan:** Free (note: spins down after inactivity; cold starts can take 30–60s)

---

## 3. Build & Start Commands

- **Build Command:**
  ```bash
  pip install -r requirements.txt
  ```
- **Start Command (`render.yaml`):**
  ```bash
  sh -c "python -m alembic upgrade head && python start.py"
  ```
  - Runs Alembic migrations against `DIRECT_DATABASE_URL` (falling back to `DATABASE_URL` if unset) before accepting HTTP traffic.
  - Starts Uvicorn via [start.py](start.py), binding `0.0.0.0` on Render's injected `$PORT` (defaults to `10000` if `PORT` is unset).
  - In production (`ENVIRONMENT=production` or `RENDER=true`), `init_db()` **never** calls `Base.metadata.create_all()` against PostgreSQL; schema state is strictly managed by Alembic, and LangGraph enforces `PostgresSaver` (no silent in-memory fallback).

---

## 4. Health-Check Endpoints

Configure Render's **Health Check Path** to:

```text
/health/ready
```

| Endpoint | Purpose | Response & Behavior |
|---|---|---|
| `GET /health/live` | Process liveness probe | Always returns HTTP `200` `{"status": "alive"}` while the process runs. |
| `GET /health/ready` | Production readiness probe | Checks Neon DB connectivity (`SELECT 1`), object storage connectivity (`health_check()`), and LangGraph checkpointer readiness. Returns HTTP `200` (`status: "ok"`) when ready or HTTP `503` (`status: "degraded"`) if a core dependency fails. |
| `GET /health` | Backward-compatible readiness probe | Same readiness payload and `200`/`503` status behavior as `/health/ready`. |

Security and resilience guarantees:
- Public health responses expose only coarse status flags (`status`, `database`, `storage`, `checkpointer`, `llm_configured`, `tavily_configured`) — never credentials, URLs, or internal provider/vendor identifiers.
- Missing or temporarily unavailable `GOOGLE_API_KEY` or `TAVILY_API_KEY` marks `llm_configured` / `tavily_configured` as `false` without crashing startup or failing `/health/ready`.

---

## 5. Environment Variables Reference

Configure these in **Render Dashboard → Service → Environment**. Never commit secret values to Git or `render.yaml`, and never prefix backend secrets with `NEXT_PUBLIC_`.

### Required in Production

| Variable | Example / Format | Notes |
|---|---|---|
| `ENVIRONMENT` | `production` | Enforces PostgreSQL checkpointer and disables dev auto-schema creation. |
| `PYTHONUNBUFFERED` | `1` | Streams startup and structured JSON logs immediately to Render Logs. |
| `PORT` | `10000` | Automatically injected by Render (`start.py` binds `0.0.0.0:$PORT`). |
| `DATABASE_URL` | `postgresql+psycopg://...pooler...?sslmode=require` | Neon **pooled** (`-pooler`) connection string on `neondb` (`sslmode=require`). Used by runtime API traffic. |
| `DIRECT_DATABASE_URL` | `postgresql+psycopg://...?sslmode=require` | Neon **direct** (non-pooler) connection string on `neondb` (`sslmode=require`). Used by Alembic migrations and LangGraph `PostgresSaver` DDL setup. |
| `JWT_SECRET_KEY` | Auto-generated (32+ random bytes) | Required in production; do not fall back to dev secret. |
| `STORAGE_PROVIDER` | `supabase` | Selects private Supabase object storage (`SupabaseStorageService`). |
| `SUPABASE_URL` | `https://<project-ref>.supabase.co` | Supabase project URL. |
| `SUPABASE_SECRET_KEY` | `sb_secret_...` (or service role key) | Backend-only secret key for private bucket read/write/signed URLs. |
| `SUPABASE_STORAGE_BUCKET` | `nexus-documents` | Private Supabase Storage bucket name (must exist with **Public = OFF**). |
| `GOOGLE_API_KEY` | Gemini API key | Required for AI chat, career analysis, and structured roadmap generation. |
| `TAVILY_API_KEY` | Tavily API key | Required for live web research node; app remains healthy if absent. |

### Recommended / Optional Tuning Variables

| Variable | Default | Notes |
|---|---|---|
| `CORS_ORIGINS` | `http://localhost:3000,http://127.0.0.1:3000` | Comma-separated approved browser origins (never `*` with credentials). |
| `FRONTEND_URL` | `https://your-app.vercel.app` | Primary deployed Vercel frontend origin added to FastAPI CORS allowlist. |
| `CORS_ORIGIN_REGEX` | `""` (optional) | Optional regex for Vercel preview subdomains (e.g. `^https://.*\\.vercel\\.app$`). |
| `GEMINI_MODEL` | `gemini-1.5-flash` | Gemini model passed to `ChatGoogleGenerativeAI`. |
| `JWT_EXPIRE_MINUTES` | `1440` | Access token lifetime in minutes. |
| `DB_POOL_SIZE` | `5` | SQLAlchemy pool size (sized conservatively for Render Free + Neon). |
| `DB_MAX_OVERFLOW` | `5` | Max burst connections above `DB_POOL_SIZE`. |
| `DB_POOL_RECYCLE` | `300` | Recycle idle DB connections every 5 minutes. |
| `DB_CONNECT_TIMEOUT` | `10` | PostgreSQL connect timeout in seconds. |
| `CHECKPOINTER_POOL_MAX_SIZE` | `5` | `psycopg_pool.ConnectionPool` max size for LangGraph `PostgresSaver`. |
| `MAX_UPLOAD_BYTES` | `10485760` | 10 MB per-file upload cap. |
| `RATE_LIMIT_ENABLED` | `true` | Enables per-IP/user rate limiting middleware. |
| `RATE_LIMIT_PER_MINUTE` | `120` | General API requests per minute. |
| `AUTH_RATE_LIMIT_PER_MINUTE` | `30` | Auth route requests per minute. |
| `EMBEDDING_MODEL_NAME` | `sentence-transformers/all-MiniLM-L6-v2` | SentenceTransformer embedding model (384 dimensions). |
| `LOG_LEVEL` | `info` | Uvicorn log level (`info`, `warning`, `debug`). |
| `ENABLE_ADMIN_EXPORT` | `false` | Must remain `false` unless performing an authenticated snapshot export. |

### Vercel Frontend Deployment (`frontend/`)

1. Import the repository in **Vercel** with **Root Directory** set to `frontend` ([vercel.json](frontend/vercel.json) is preconfigured for Next.js).
2. Add the frontend environment variable in **Vercel → Project Settings → Environment Variables**:

| Variable | Value |
|---|---|
| `NEXT_PUBLIC_API_BASE_URL` | `https://nexsus-ai-7gcu.onrender.com` |

3. Copy your deployed Vercel domain (`https://<your-app>.vercel.app`) into Render's `FRONTEND_URL` environment variable so FastAPI CORS permits browser requests only from approved origins.

---

## 6. Alembic Migration Command

Before or during Render startup (using `DIRECT_DATABASE_URL`):

```powershell
python -m alembic upgrade head
```

Check current schema revision:

```powershell
python -m alembic current
```

> **Windows note:** If Windows Application Control blocks `alembic.exe`, invoke Alembic via `python -m alembic ...` or run the migration inside Render / Linux CI targeting Neon.

---

## 7. Verify Neon Connectivity & Schema

Run the built-in verification script (never prints passwords or full connection strings):

```powershell
python -m scripts.verify_db
```

What it checks:
1. PostgreSQL `SELECT 1` connectivity
2. PostgreSQL server version and current database name (`neondb`)
3. Pooled (`DATABASE_URL`) vs. direct (`DIRECT_DATABASE_URL`) connection detection
4. `pgvector` extension (`vector`) availability and version
5. All 10 required domain tables (`users`, `conversation_threads`, `conversation_messages`, `roadmaps`, `roadmap_milestones`, `user_progress`, `documents`, `document_chunks`, `document_processing_jobs`, `audit_logs`)
6. Current Alembic revision and LangGraph checkpoint tables (`checkpoints`, `checkpoint_blobs`, `checkpoint_writes`, `checkpoint_migrations`)

---

## 8. Verify Supabase Storage

1. In **Supabase Dashboard → Storage**, confirm bucket `nexus-documents` exists and **Public bucket is OFF (Private)**.
2. From PowerShell (with `STORAGE_PROVIDER=supabase`, `SUPABASE_URL`, `SUPABASE_SECRET_KEY`, and `SUPABASE_STORAGE_BUCKET` set locally for testing):

```powershell
python -c "from app.storage.factory import get_object_storage; s = get_object_storage(); print(s.provider_name, s.health_check())"
```

Expected output: `supabase True`.

In production, verify `GET /health/ready` reports `"storage": "connected"`.

---

## 9. Inspecting Render Deployment Logs

1. Open **Render Dashboard → `nexsus-ai` → Logs**.
2. During boot, look for the startup sequence from [start.py](start.py):
   - `INFO  [alembic.runtime.migration]` applying any pending revisions
   - `NEXUS START: importing application...`
   - `NEXUS START: application imported successfully`
   - `NEXUS START: starting server on 0.0.0.0:10000`
   - `Uvicorn running on http://0.0.0.0:10000`
3. Runtime logs are structured JSON (`app.core.logging.JsonFormatter`) containing `timestamp`, `level`, `correlation_id`, `method`, `path`, `status_code`, and `duration_ms`. All secrets (`Bearer` tokens, PostgreSQL URL passwords, Google keys, Tavily keys) are automatically redacted by `redact_sensitive()`.
4. Filter logs by the `X-Correlation-ID` response header returned by any failing HTTP call to trace the exact request.

---

## 10. Production Smoke-Test Checklist (Windows PowerShell)

Run these checks against your live Render URL after manually deploying in the Render dashboard (allow up to 60s on the first request if Free tier spun down):

```powershell
$BASE = "https://nexsus-ai-7gcu.onrender.com"

# 1. Process liveness
Invoke-RestMethod "$BASE/health/live"

# 2. Readiness (Neon + Supabase Storage + LangGraph checkpointer)
Invoke-RestMethod "$BASE/health/ready"

# 3. Root & OpenAPI schema
Invoke-RestMethod "$BASE/"
(Invoke-RestMethod "$BASE/openapi.json").paths.Keys | Sort-Object
```

Manual E2E verification flow after readiness returns `200 OK`:
- [ ] Register a new user (`POST /auth/register`) and log in (`POST /auth/login`)
- [ ] Start a multi-turn AI chat (`POST /nexus/ask`) and confirm conversation history persists after refreshing/reloading
- [ ] Generate a structured roadmap (`POST /roadmap`) and sync a milestone to `/progress`
- [ ] Upload a PDF (`POST /documents/upload`), verify RAG retrieval (`POST /nexus/ask`), test download URL/stream, and delete the document (`DELETE /documents/{doc_id}`)
- [ ] Verify the Vercel frontend (`NEXT_PUBLIC_API_BASE_URL=$BASE`) completes login, chat, roadmap, and document upload/signed-download workflows without CORS errors

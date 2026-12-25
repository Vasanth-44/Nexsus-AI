# NEXUS AI — Engineering Report

**Last Updated:** 2026-12-25  
**Repository:** `Vasanth-44/Nexsus-AI` (`main`)

---

## 1. Completed Work & Bugs Fixed

### Phase 1 & 2 — Repository Audit, Lazy Gemini Initialization & Pytest Suite
- **Lazy LLM Initialization (`app/services/llm.py`, `app/agents/career_analyzer.py`, `app/agents/nodes.py`):**
  - Replaced eager module-level `ChatGoogleGenerativeAI(...)` instantiation with `get_llm()`, `get_structured_llm()`, and lazy proxies (`llm`, `structured_llm`).
  - Importing `app.main` and running unit tests no longer require `GOOGLE_API_KEY` at import time.
  - Added `LLMConfigurationError` handled globally in `app/main.py` as HTTP `503` without exposing credentials.
  - Made Gemini model configurable via `GEMINI_MODEL` (default `gemini-1.5-flash`).
- **Pytest Configuration & Route Assertion (`pytest.ini`, `tests/test_api_contracts.py`):**
  - Added `pytest.ini` (`testpaths = tests`) to exclude legacy top-level scripts.
  - Fixed `test_single_nexus_router_registration` to inspect `app.openapi()["paths"]` and recursively walk FastAPI `0.165.0` `_IncludedRouter` / `APIRoute` entries.

### Phase 3 — Authentication & User Isolation
- **Auth Service & Routes (`app/services/auth_service.py`, `app/routes/auth.py`, `app/services/database.py`):**
  - Added `users` SQLite table.
  - Implemented `bcrypt` password hashing (with SHA-256 pre-hashing to safely support passwords >72 bytes on `bcrypt 5.1.0`) and HS256 JWT creation/verification via `python-jose`.
  - Added `POST /auth/register`, `POST /auth/login`, and `GET /auth/me`.
- **Protected Endpoints & Cross-User Isolation (`app/routes/*.py`):**
  - Added `Depends(get_current_user)` and `resolve_authorized_user_id` to `/nexus/*`, `/progress/*`, `/documents/*`, `/career/*`, and `/roadmap/*`.
  - Missing/invalid/expired tokens return `401 Unauthorized`; mismatched `user_id` parameters return `403 Forbidden`.

### Phase 4 — Multi-Thread Conversation Management
- **Backend Threads (`app/services/conversation_store.py`, `app/routes/nexus.py`, `app/services/database.py`):**
  - Added `conversation_threads` SQLite table and legacy thread backfilling so existing `conversation_messages` are preserved.
  - Added `GET /nexus/threads`, `POST /nexus/threads`, and `PATCH /nexus/history/{user_id}/{thread_id}` alongside existing history GET/DELETE endpoints.
- **Frontend Threads UI (`frontend/components/assistant/AssistantClient.tsx`):**
  - Added responsive conversation sidebar (desktop panel + mobile slide-over drawer), thread creation, thread switching, inline renaming, deletion confirmation, timestamps, message counts, agent badges, and empty states.

### Phase 5 — Structured AI Roadmap Experience
- **Backend (`app/models/schemas.py`, `app/agents/nodes.py`, `app/services/roadmap_store.py`, `app/routes/roadmap.py`):**
  - Enriched `Roadmap` / `NexusResponse` with structured `phases` (`duration`, `description`, `resources`, `milestones`) while preserving `skill_gaps`, `roadmap`, `projects`, and `next_steps`.
  - Added `roadmaps` SQLite table and endpoints: `POST /roadmap`, `GET /roadmap`, `GET /roadmap/{roadmap_id}`, `PATCH /roadmap/{roadmap_id}/milestones/{milestone_id}` (auto-syncing milestone progress to `skills`), and `DELETE /roadmap/{roadmap_id}`.
- **Frontend (`frontend/components/roadmap/RoadmapClient.tsx`):**
  - Built 3-step roadmap wizard (Goal -> Skills & Experience -> Schedule & Duration), saved roadmap switcher, skill gap badges, phased milestone checklist with Progress sync, recommended resources, and one-click project tracking.

### Phase 6 — LangGraph Multi-Agent Improvements
- **Context & Resilience (`app/agents/nexus_graph.py`, `app/agents/roadmap_agent.py`, `app/agents/learning_agent.py`, `app/agents/career_agent.py`, `tools/web_search.py`):**
  - Propagated `history = get_conversation_history(state)` to `roadmap_agent`, `learning_agent`, and `career_agent`.
  - Gated `progress_node` with `is_progress_message` to skip unnecessary extra LLM calls on non-progress messages.
  - Added keyword routing fallback in `router_node`, graceful error handling in specialist nodes, and error handling in `web_search` (re-raising `LLMConfigurationError` so missing keys return `503`).

### Phase 7 & 8 — Frontend Integration & Code Cleanup
- **Frontend Auth, Timeouts & UI (`frontend/components/auth/AuthProvider.tsx`, `frontend/app/login/page.tsx`, `frontend/app/register/page.tsx`, `frontend/lib/api.ts`, `frontend/components/layout/*`, `frontend/components/settings/SettingsClient.tsx`):**
  - Implemented login/registration pages, session persistence, `AppShell` route protection, Bearer JWT headers, `AbortController` request timeouts, and `401` auto-logout handling.
- **Dead Code Cleanup:**
  - Verified no active references and removed legacy prototype files: `old_agent.py`, `agent/`, `app/agents/supervisor.py`, `app/agents/general_agent.py`, `app/agents/state.py`, `app/agents/research_graph.py`, `app/agents/test_graph.py`, `app/services/recommendations.py`, `test_agent.py`, `test_memory.py`, `test_router.py`, `tools/test_search.py`.

### Phase 9 & 10 — Deployment Preparation
- Updated `requirements.txt` (added `python-dotenv`, removed unused `passlib`).
- Updated `render.yaml` with `uvicorn app.main:app --host 0.0.0.0 --port $PORT`, `healthCheckPath: /health`, `GEMINI_MODEL`, `JWT_SECRET_KEY` (`generateValue: true`), `NEXUS_DATA_DIR`, `CORS_ORIGINS`, and persistent disk notes (`/var/data`).
- Confirmed `uuid_utils` (`0.20.0`, required by `langchain-core` / `langsmith`) DLL blocking is a Windows Application Control policy issue on local Windows environments and does not apply to Render Linux wheels.
- Updated `.env.example` and `frontend/.env.example`.

---

## 2. Verification Results (Observed)

### Backend
- `python -m py_compile ...`: **Passed** (exit code `0`, Python `3.13.15`).
- `python -m pytest -q` (run without `GOOGLE_API_KEY` after all backend changes & cleanup):
  - **24 passed in 8.30s** across:
    - `tests/test_api_contracts.py` (7 passed)
    - `tests/test_auth_and_security.py` (4 passed)
    - `tests/test_nexus_graph.py` (5 passed)
    - `tests/test_persistence_and_isolation.py` (3 passed)
    - `tests/test_roadmap_and_failures.py` (5 passed)

### Frontend
- `npm.cmd install` in `frontend/`: **Passed** (`393 packages` installed).
- `npm.cmd run typecheck` (`tsc --noEmit`): **Passed** (0 errors).
- `npm.cmd run lint` (`next lint`): **Passed** (`✔ No ESLint warnings or errors`).
- `npm.cmd run build` (`next build`): **Passed** (`15/15` static routes compiled).

---

## 3. Deployment Status & Manual Blockers

- **Live Deployment Status:** **Not deployed / not verified live** in this environment (`render` and `vercel` CLIs are not installed locally, and no `.env`, `GOOGLE_API_KEY`, `TAVILY_API_KEY`, Render account, or Vercel account credentials are present).
- **Live Gemini / Tavily API Verification:** Automated tests verified integration contracts with mocked LLM/Tavily responses; live calls with real `GOOGLE_API_KEY` and `TAVILY_API_KEY` must be executed by the user with valid keys.
- **Persistent Disk on Render:** Setting `NEXUS_DATA_DIR=/var/data` requires attaching a Render Persistent Disk mounted at `/var/data` in the Render dashboard (paid Web Service plan).

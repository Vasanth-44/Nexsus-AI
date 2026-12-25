# NEXUS AI

NEXUS AI is a full-stack, multi-agent AI career and learning intelligence platform built with **FastAPI**, **LangGraph**, **Google Gemini**, **Tavily**, **ChromaDB**, **SQLite**, and **Next.js (TypeScript)**.

It helps users analyze career goals, identify skill gaps, generate interactive milestone-driven learning roadmaps, upload resumes/notes for RAG-powered career analysis, conduct web-backed technical research, and track skill and project progress across persistent multi-thread conversations.

---

## 1. Main Features

- **JWT Authentication & User Isolation:** Email/password registration and login (`bcrypt` + HS256 JWT) with strict token-derived user isolation across conversations, roadmaps, documents, and progress.
- **Multi-Agent AI Assistant (`POST /nexus/ask`):** LangGraph pipeline that tracks progress updates, retrieves RAG context from uploaded documents, routes queries across specialist agents (`roadmap`, `learning`, `career`, `research`), and propagates conversation history across turns.
- **Multi-Thread Conversation Management:** Create, browse, switch, rename, and delete persistent conversation threads with SQLite storage and mobile drawer support.
- **Structured Interactive Roadmaps (`POST /roadmap`):** 3-step roadmap builder generating current level assessment, skill gaps, phased learning plans, recommended resources, practical projects, and interactive milestone toggles synced directly to Progress.
- **Career Fit Analyzer (`POST /career/analyze`):** Evaluates a job description against a user's uploaded resume/knowledge base in ChromaDB and outputs match score, strong matches, missing skills, resume gaps, interview topics, and action plans.
- **Document RAG Knowledge Base (`POST /documents/upload`):** Upload `.pdf` and `.txt` files, extract and chunk text, store embeddings in ChromaDB per user, and delete documents along with their vectors.
- **Progress Dashboard:** Track skills and projects with real-time progress bars, completion metrics, and roadmap milestone synchronization.

---

## 2. Architecture Overview

```
Next.js Frontend (App Router, TypeScript, Tailwind CSS)
   │  /api/backend/* proxy rewrite + Authorization: Bearer <JWT>
   ▼
FastAPI Backend (app/main.py)
   ├── /auth/*       ──► bcrypt + HS256 JWT (app/services/auth_service.py)
   ├── /nexus/*      ──► LangGraph Multi-Agent Pipeline (app/agents/nexus_graph.py)
   │                       ├── memory_node    (SQLite progress)
   │                       ├── progress_node  (NL progress extraction)
   │                       ├── rag_node       (ChromaDB similarity search)
   │                       ├── router_node    (LLM + keyword fallback)
   │                       └── specialists    (research[Tavily], roadmap, learning, career)
   ├── /roadmap/*    ──► Structured Roadmap Graph (app/agents/graph.py) + SQLite
   ├── /career/*     ──► Career Analyzer (app/agents/career_analyzer.py) + ChromaDB
   ├── /documents/*  ──► PDF/TXT Ingestion + ChromaDB (all-MiniLM-L6-v2)
   └── /progress/*   ──► SQLite Skill & Project Store
```

---

## 3. Technology Stack

- **Backend:** Python 3.13, FastAPI, Pydantic, Uvicorn
- **AI & Orchestration:** LangChain, LangGraph, Google Gemini (`langchain-google-genai`), Tavily (`tavily-python`)
- **Vector Store & Embeddings:** ChromaDB (`langchain-chroma`), HuggingFace (`sentence-transformers/all-MiniLM-L6-v2`), `pypdf`
- **Security:** `bcrypt` password hashing, `python-jose` HS256 JWT
- **Database:** SQLite (`users`, `skills`, `projects`, `documents`, `conversation_threads`, `conversation_messages`, `roadmaps`)
- **Frontend:** Next.js 14, React 18, TypeScript, Tailwind CSS, Framer Motion, Lucide Icons

---

## 4. Project Folder Structure

```
Nexsus-AI/
├── app/
│   ├── main.py                    # FastAPI app factory, CORS, /health, router registration
│   ├── agents/
│   │   ├── nexus_graph.py         # Main LangGraph multi-agent orchestrator
│   │   ├── graph.py               # Structured roadmap StateGraph
│   │   ├── nodes.py               # Goal, skill-gap, and roadmap generator nodes
│   │   ├── research_agent.py      # 2-step Tavily search + synthesis LangGraph
│   │   ├── career_analyzer.py     # Structured CareerAnalysis extractor
│   │   ├── career_agent.py        # Conversational career guidance agent
│   │   ├── learning_agent.py      # Conversational learning coach agent
│   │   ├── roadmap_agent.py       # Conversational roadmap agent
│   │   └── progress_agent.py      # Natural-language progress extractor
│   ├── models/
│   │   ├── progress.py            # Progress Pydantic models
│   │   └── schemas.py             # Roadmap & CareerAnalysis schemas
│   ├── routes/
│   │   ├── auth.py                # /auth/register, /auth/login, /auth/me
│   │   ├── nexus.py               # /nexus/ask, /nexus/threads, /nexus/history/*
│   │   ├── roadmap.py             # /roadmap CRUD & milestone progress sync
│   │   ├── career.py              # /career/analyze
│   │   ├── documents.py           # /documents/upload, list, delete
│   │   └── progress.py            # /progress skill & project CRUD
│   └── services/
│       ├── auth_service.py        # bcrypt hashing, JWT creation/verification
│       ├── database.py            # SQLite schema initialization & health check
│       ├── llm.py                 # Lazy-initialized Gemini client & text extractor
│       ├── conversation_store.py  # SQLite thread & message persistence
│       ├── roadmap_store.py       # SQLite roadmap & milestone persistence
│       ├── document_store.py      # File storage & SQLite document metadata
│       ├── document_processor.py  # PDF/TXT extraction & recursive chunking
│       ├── vector_store.py        # Lazy-loaded ChromaDB + HuggingFace embeddings
│       ├── rag_service.py         # Document indexing, deletion & context retrieval
│       └── progress_store.py      # SQLite skill & project persistence
├── frontend/
│   ├── app/                       # Next.js App Router pages (/login, /register, /dashboard, etc.)
│   ├── components/                # AuthProvider, AppShell, Assistant, Roadmap, Career, Documents, Progress
│   ├── hooks/                     # useProgress, useUserId
│   └── lib/                       # API client, storage helpers, TypeScript types, utilities
├── tests/                         # Pytest suite (API contracts, auth, isolation, graph, roadmaps)
├── tools/web_search.py            # Tavily search tool
├── render.yaml                    # Render backend deployment blueprint
├── requirements.txt               # Production Python dependencies
├── requirements-dev.txt           # Development/test dependencies
└── ENGINEERING_REPORT.md          # Engineering & verification report
```

---

## 5. Local Installation & Development

### Backend Setup

```powershell
python -m venv venv
.\venv\Scripts\Activate.ps1
pip install -r requirements.txt
pip install -r requirements-dev.txt
Copy-Item .env.example .env
```

Edit `.env` with your keys:

```env
GOOGLE_API_KEY=your_google_api_key
GEMINI_MODEL=gemini-1.5-flash
TAVILY_API_KEY=your_tavily_api_key
JWT_SECRET_KEY=replace_with_a_long_random_secret
NEXUS_DATA_DIR=.
CORS_ORIGINS=http://localhost:3000,http://127.0.0.1:3000
```

Start the backend server:

```powershell
uvicorn app.main:app --reload --port 8000
```

### Frontend Setup

```powershell
cd frontend
npm.cmd install
Copy-Item .env.example .env.local
npm.cmd run dev
```

Open `http://localhost:3000` (redirects to `/login` when unauthenticated, `/dashboard` once signed in).

---

## 6. API Documentation

Interactive OpenAPI docs are available at `http://127.0.0.1:8000/docs` when running locally.

| Method & Path | Auth | Description |
|---|---|---|
| `GET /health` | Public | Returns DB connectivity and LLM/Tavily configuration status |
| `POST /auth/register` | Public | Register user (`email`, `password`, `full_name`) -> JWT + user |
| `POST /auth/login` | Public | Authenticate user -> JWT + user |
| `GET /auth/me` | Bearer JWT | Return current authenticated user |
| `POST /nexus/ask` | Bearer JWT | Run multi-agent LangGraph assistant with thread memory |
| `GET /nexus/threads` | Bearer JWT | List conversation threads for authenticated user |
| `POST /nexus/threads` | Bearer JWT | Create a new conversation thread |
| `GET /nexus/history/{user_id}/{thread_id}` | Bearer JWT | Restore messages for a thread |
| `PATCH /nexus/history/{user_id}/{thread_id}` | Bearer JWT | Rename a thread |
| `DELETE /nexus/history/{user_id}/{thread_id}` | Bearer JWT | Delete a thread and its messages |
| `POST /roadmap` | Bearer JWT | Generate & persist a structured phased roadmap |
| `GET /roadmap` | Bearer JWT | List saved roadmaps |
| `PATCH /roadmap/{roadmap_id}/milestones/{milestone_id}` | Bearer JWT | Toggle milestone completion & sync with skill progress |
| `DELETE /roadmap/{roadmap_id}` | Bearer JWT | Delete a saved roadmap |
| `POST /career/analyze` | Bearer JWT | Analyze job description vs user's uploaded RAG documents |
| `GET /documents/{user_id}` | Bearer JWT | List uploaded documents |
| `POST /documents/upload` | Bearer JWT | Upload & index PDF/TXT document in ChromaDB |
| `DELETE /documents/{user_id}/{doc_id}` | Bearer JWT | Delete document, disk file, and ChromaDB vectors |
| `GET /progress/{user_id}` | Bearer JWT | Fetch tracked skills and projects |
| `POST /progress/{user_id}/skill` | Bearer JWT | Upsert skill progress (`0..100`) |
| `DELETE /progress/{user_id}/skill` | Bearer JWT | Remove a skill |
| `POST /progress/{user_id}/project` | Bearer JWT | Upsert project progress (`0..100`) |
| `DELETE /progress/{user_id}/project` | Bearer JWT | Remove a project |

---

## 7. Testing

### Backend

```powershell
python -m pytest -q
```

Tests use isolated temporary directories (`tmp_path`), offline embeddings for ChromaDB verification, and mocked LLM/Tavily responses so the suite runs without live API credentials.

### Frontend

```powershell
cd frontend
npm.cmd run typecheck
npm.cmd run lint
npm.cmd run build
```

---

## 8. Deployment Instructions

### Backend (Render)
1. Connect this GitHub repository to Render as a Python Web Service (or Blueprint using `render.yaml`).
2. **Persistent Storage:** Attach a Render Persistent Disk mounted at `/var/data` and set `NEXUS_DATA_DIR=/var/data` so SQLite (`nexus.db`), ChromaDB (`chroma_db/`), and `uploads/` survive restarts/redeploys. *(Note: setting `NEXUS_DATA_DIR` without a mounted Persistent Disk does not persist data across Render deploys.)*
3. Configure environment variables on Render:
   - `GOOGLE_API_KEY`
   - `TAVILY_API_KEY`
   - `JWT_SECRET_KEY` (auto-generated in `render.yaml`)
   - `GEMINI_MODEL` (e.g. `gemini-1.5-flash` or `gemini-2.5-flash`)
   - `CORS_ORIGINS` = your Vercel frontend URL (e.g. `https://your-app.vercel.app`)
4. Verify `GET https://<your-render-url>/health` returns HTTP `200` with `"database": "connected"`.

### Frontend (Vercel)
1. Import the repository in Vercel and set **Root Directory** to `frontend`.
2. Set environment variable `NEXT_PUBLIC_API_URL` to your deployed Render backend URL (no trailing slash).
3. Deploy and verify login, registration, assistant threads, structured roadmap generation, document uploads, and progress sync.

---

## 9. Known Limitations
- **SQLite Concurrency:** SQLite is well-suited for single-instance Render deployments with a mounted Persistent Disk; horizontal multi-instance scaling would require migrating to PostgreSQL + `pgvector`.
- **Token Revocation:** JWT tokens are stateless HS256 tokens (`JWT_EXPIRE_MINUTES`, default 24h) without a server-side token blocklist.
- **Live AI Quota & Model Availability:** Runtime AI calls depend on valid `GOOGLE_API_KEY` and `TAVILY_API_KEY` credentials and model availability on your Gemini API tier (`GEMINI_MODEL`).

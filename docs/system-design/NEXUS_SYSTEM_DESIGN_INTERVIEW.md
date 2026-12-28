# NEXUS AI — System Design Interview Walkthrough

Use this guide to walk through NEXUS AI's architecture, trade-offs, and scaling strategy in senior/staff backend and AI engineering interviews.

---

## 1. Problem Statement & Requirements

### Functional Requirements
- Authenticated users manage personal career profiles, skills, and portfolio projects.
- Multi-turn conversational AI assistant routes queries dynamically across specialized agents (Roadmap, Learning, Career, Live Web Research).
- Users upload private PDF/TXT resumes and notes, query them via RAG, and evaluate job-fit against pasted job descriptions.
- Users generate structured, multi-phase AI roadmaps with milestones synced to skill progress.

### Non-Functional Requirements
- **Durability:** Zero reliance on ephemeral app-server local storage.
- **Tenant Isolation:** Strict per-user isolation across SQL rows, `pgvector` chunks, LangGraph threads, and private object storage keys.
- **Cost Constraint:** Operate at **$0/month** on free-tier managed cloud services without hard vendor lock-in.
- **Observability & Security:** Structured logs with correlation IDs, secret redaction, rate limiting, and health/readiness separation.

---

## 2. Estimated Capacity Assumptions (Clearly Labeled Estimates)

*Note: The numbers below are engineering planning estimates for a portfolio/early-SaaS deployment, not observed production traffic.*

- **Target Users (Initial):** ~500–2,000 registered users; ~50–100 DAU.
- **Documents:** ~2–5 PDFs/user (~300 KB average) -> ~1.5–3 GB max long-term, ~10–30 chunks per document -> ~5,000–50,000 total vector chunks.
- **Vector Footprint (`all-MiniLM-L6-v2`, 384-dim `float32`):** ~1.5 KB raw + ~2 KB metadata/HNSW overhead ≈ **~3.5 KB/chunk** -> 50,000 chunks ≈ **175 MB** (fits inside Neon Free's 1 GB limit).
- **QPS:** Peak ~2–5 RPS; LLM/RAG latency ~1.5–5s per turn.

---

## 3. High-Level Architecture & Key Decisions

1. **Compute Split:** Vercel (Next.js SSR/static + `/api/backend` proxy) + Render Free (stateless FastAPI + LangGraph).
2. **Unified Relational + Vector Store (Neon PostgreSQL + `pgvector`):**
   - Eliminates split-brain state between SQLite (`documents`) and ChromaDB (`chroma_db/`).
   - `FOREIGN KEY ... ON DELETE CASCADE` guarantees deleting a document removes `document_chunks` and `document_processing_jobs` atomically.
   - HNSW cosine index (`vector_cosine_ops`) gives fast ANN search without IVFFlat training headaches.
3. **Private Object Storage (Cloudflare R2):**
   - Stores raw PDFs/TXTs privately under `<user_id>/<doc_id>/<filename>` with SHA-256 verification and short-lived presigned URLs.
4. **Repository & Storage Abstractions:**
   - LangGraph agents and FastAPI routes depend on repositories (`ConversationRepository`, `RoadmapRepository`, `ProgressRepository`, `DocumentRepository`, `VectorRepository`, `ObjectStorageService`), never raw SDKs/SQL strings.

---

## 4. Bottlenecks & Failure Scenarios

| Scenario | Impact | Current Mitigation | Scale-Out Upgrade |
|---|---|---|---|
| **Synchronous PDF embedding on Render Free (512 MB RAM)** | Memory spike & request latency | `MAX_UPLOAD_BYTES=10MB`, lazy model load, `document_processing_jobs` status tracking | Offload chunking/embedding to async worker queue reading `document_processing_jobs` |
| **Render Free 50s Cold Start + Neon 5m Suspend** | Slow first request after idle | Client `45s–90s` timeouts, `pool_pre_ping=True`, `pool_recycle=300` | Always-on Render instance + Neon Launch tier |
| **Gemini / Tavily API Outage or Rate Limit** | Assistant turn errors | `LLMConfigurationError` -> `503`, `router_node` keyword fallback, specialist error fallback, Tavily `try/except` | Circuit breaker + fallback LLM provider |
| **In-memory Rate Limiter Across Multiple Replicas** | Per-instance limits only | Acceptable for single Render Free instance | Move sliding-window counters to managed Redis (e.g. Upstash) |
| **Local `all-MiniLM-L6-v2` CPU RAM** | ~350–450 MB RAM footprint | Fits 1-worker Render container if concurrency is bounded | Move to hosted Gemini `text-embedding-004` API (768-dim) to make Render container <100 MB RAM |

---

## 5. How to Present This in an Interview (2-Minute Pitch)

> *"NEXUS AI started as a FastAPI + LangGraph prototype backed by local SQLite, ChromaDB, and local file uploads. When moving to production on Render Free, the primary architectural flaw was relying on an ephemeral container filesystem and in-memory LangGraph checkpoints.*
> *I designed a cloud-native upgrade on free-tier infrastructure without changing external API contracts: Neon PostgreSQL + `pgvector` (HNSW, 384-dim) replaced both SQLite and ChromaDB so relational state, chat threads, normalized roadmap milestones, LangGraph checkpoints (`PostgresSaver`), and vector embeddings share one ACID boundary with cascade deletes and `user_id` tenant isolation. Binary documents moved to private Cloudflare R2 buckets via an `ObjectStorageService` abstraction with SHA-256 integrity checks and presigned URLs. Finally, I built an idempotent, checksum-verified export/import/verify migration pipeline so existing data can be moved safely with zero data loss."*

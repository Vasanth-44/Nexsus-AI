# 01 — System Architecture & C4 Diagrams

## 1. High-Level Architecture

```mermaid
flowchart LR
    User["User Browser"] -->|"HTTPS"| Vercel["Vercel (Next.js 14 App Router)"]
    Vercel -->|"/api/backend/* Rewrite + JWT"| Render["Render Free (FastAPI + LangGraph)"]
    Render -->|"SQLAlchemy Pool (TLS)"| Neon[("Neon PostgreSQL + pgvector")]
    Render -->|"S3v4 HTTPS (boto3)"| R2[("Cloudflare R2 Private Bucket")]
    Render -->|"LLM API"| Gemini["Google Gemini API"]
    Render -->|"Search API"| Tavily["Tavily Web Search API"]
```

---

## 2. C4 Level 1 — System Context Diagram

```mermaid
flowchart TB
    Learner["Learner / Job Seeker"] -->|"Chats, uploads resume, tracks roadmaps & progress"| Nexus["NEXUS AI Platform"]
    Nexus -->|"Generates advice, roadmaps, career analysis"| Gemini["Google Gemini Developer API"]
    Nexus -->|"Queries live web docs & trends"| Tavily["Tavily Search API"]
    Nexus -->|"Persists relational state & 384-dim embeddings"| Neon["Neon Managed PostgreSQL + pgvector"]
    Nexus -->|"Stores & signs private PDF/TXT uploads"| R2["Cloudflare R2 Object Storage"]
```

---

## 3. C4 Level 2 — Container Diagram

```mermaid
flowchart TB
    subgraph Client ["User Device"]
        Browser["Next.js SPA / SSR Pages\n(React 18, TypeScript, Tailwind)"]
    end

    subgraph Edge ["Vercel Hosting"]
        NextProxy["Next.js Server & /api/backend Rewrite"]
    end

    subgraph Compute ["Render Free Web Service"]
        FastAPI["FastAPI API Gateway\n(Auth, Rate Limit, Security Headers, Logging)"]
        LangGraph["LangGraph Multi-Agent Engine\n(Router, Career, Learning, Roadmap, Research)"]
        Embedder["Local Sentence-Transformer\n(all-MiniLM-L6-v2, 384-dim)"]
    end

    subgraph Data ["Managed Cloud Persistence"]
        NeonDB[("Neon PostgreSQL + pgvector\n(10 Domain Tables + LangGraph Checkpoints)")]
        R2Bucket[("Cloudflare R2\n(Private Object Bucket)")]
    end

    Browser --> NextProxy
    NextProxy -->|"HTTPS + Bearer JWT"| FastAPI
    FastAPI --> LangGraph
    FastAPI --> Embedder
    FastAPI -->|"psycopg3 / SQLAlchemy Pool"| NeonDB
    LangGraph -->|"PostgresSaver"| NeonDB
    FastAPI -->|"boto3 S3v4"| R2Bucket
```

---

## 4. C4 Level 3 — Backend Component Diagram

```mermaid
flowchart TB
    Routes["FastAPI Routers\n(/auth, /nexus, /roadmap, /career, /documents, /progress, /health)"]
    MW["Middleware Stack\n(CORS, Observability/CorrelationID, RateLimit, SecurityHeaders)"]
    AuthSvc["AuthService\n(bcrypt + HS256 JWT)"]
    Repos["Repository Layer\n(User, Conversation, Roadmap, Progress, Document, Vector, Audit)"]
    Storage["ObjectStorageService\n(CloudflareR2StorageService / LocalObjectStorageService)"]
    Graph["LangGraph Orchestrator\n(nexus_graph + research_agent + roadmap graph)"]
    LLM["Lazy Gemini Client\n(app/services/llm.py)"]

    MW --> Routes
    Routes --> AuthSvc
    Routes --> Repos
    Routes --> Storage
    Routes --> Graph
    Graph --> Repos
    Graph --> LLM
```

---

## 5. Deployment Diagram

```mermaid
flowchart LR
    subgraph VercelCloud ["Vercel (Frontend)"]
        VNext["Next.js 14 Production Build\nNEXT_PUBLIC_API_URL=https://nexsus-ai-7gcu.onrender.com"]
    end

    subgraph RenderCloud ["Render Free (Backend Container)"]
        RUvicorn["alembic upgrade head && uvicorn app.main:app --host 0.0.0.0 --port $PORT"]
    end

    subgraph NeonCloud ["Neon Free (us-east/eu)"]
        NPool["Neon PgBouncer Pooler (DATABASE_URL)"]
        NDirect["Neon Direct Endpoint (DIRECT_DATABASE_URL)"]
        NStorage[("PostgreSQL 16+ / pgvector")]
        NPool --> NStorage
        NDirect --> NStorage
    end

    subgraph CloudflareCloud ["Cloudflare R2 Free"]
        R2Priv[("Private Bucket: nexsus-ai-docs\nS3v4 TLS Endpoint")]
    end

    VNext -->|"HTTPS"| RUvicorn
    RUvicorn -->|"Runtime Queries"| NPool
    RUvicorn -->|"Alembic DDL & Checkpointer Setup"| NDirect
    RUvicorn -->|"PUT / GET / DELETE / Presign"| R2Priv
```

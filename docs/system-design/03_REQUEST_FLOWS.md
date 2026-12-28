# 03 — Request Flows (Sequence Diagrams)

## 1. User Registration
```mermaid
sequenceDiagram
    actor User
    participant FE as Next.js Frontend
    participant API as FastAPI /auth/register
    participant DB as Neon PostgreSQL
    User->>FE: Submit name, email, password
    FE->>API: POST /auth/register
    API->>DB: SELECT users WHERE email = ?
    alt Email exists
        API-->>FE: 409 Conflict
    else New email
        API->>API: SHA-256 + bcrypt hash password
        API->>DB: INSERT users + INSERT audit_logs
        API->>API: Sign HS256 JWT (sub=user.id)
        API-->>FE: 201 Created {access_token, user}
    end
```

## 2. User Login
```mermaid
sequenceDiagram
    actor User
    participant FE as Next.js Frontend
    participant API as FastAPI /auth/login
    participant DB as Neon PostgreSQL
    User->>FE: Submit email, password
    FE->>API: POST /auth/login
    API->>DB: SELECT users WHERE email = ?
    API->>API: Verify bcrypt hash
    alt Invalid credentials
        API-->>FE: 401 Unauthorized
    else Valid credentials
        API->>API: Sign HS256 JWT
        API-->>FE: 200 OK {access_token, user}
    end
```

## 3. AI Assistant Request
```mermaid
sequenceDiagram
    actor User
    participant FE as AssistantClient
    participant API as POST /nexus/ask
    participant Graph as LangGraph (nexus_graph)
    participant DB as Neon PostgreSQL
    User->>FE: Send message in thread_id
    FE->>API: POST /nexus/ask (Bearer JWT)
    API->>API: Verify JWT -> user_id
    API->>Graph: Check checkpoint state for user_id:thread_id
    opt Cold start (no checkpoint)
        API->>DB: SELECT conversation_messages
    end
    API->>Graph: invoke(messages, user_id)
    Graph-->>API: {result, agent_type}
    API->>DB: INSERT user + assistant messages & update thread
    API-->>FE: 200 OK {result, agent_type, thread_id}
```

## 4. LangGraph Agent Routing
```mermaid
sequenceDiagram
    participant Graph as StateGraph
    participant Mem as memory_node
    participant Prog as progress_node
    participant Rag as rag_node
    participant Router as router_node
    participant Spec as Specialist Node
    Graph->>Mem: Load user_progress from DB
    Mem->>Prog: Check is_progress_message()
    opt Progress detected
        Prog->>Prog: LLM extract skill/project -> upsert DB
    end
    Prog->>Rag: pgvector similarity_search(user_id)
    Rag->>Router: Classify (research|career|learning|roadmap)
    alt LLM fails
        Router->>Router: Keyword fallback routing
    end
    Router->>Spec: Dispatch with history + progress + rag_context
    Spec-->>Graph: Return AIMessage + result
```

## 5. Roadmap Generation
```mermaid
sequenceDiagram
    actor User
    participant FE as RoadmapClient
    participant API as POST /roadmap
    participant Graph as Roadmap StateGraph
    participant DB as Neon PostgreSQL
    User->>FE: Complete 3-step goal/skills/schedule form
    FE->>API: POST /roadmap (Bearer JWT)
    API->>Graph: goal_analyzer -> skill_gap_analyzer -> roadmap_generator
    Graph-->>API: Structured Roadmap (phases, milestones, projects)
    API->>DB: INSERT roadmaps + roadmap_milestones (1 transaction)
    API-->>FE: 200 OK {id, phases, skill_gaps, projects, next_steps}
```

## 6. Conversation Persistence
```mermaid
sequenceDiagram
    participant FE as AssistantClient
    participant API as /nexus/threads & /nexus/history
    participant DB as Neon PostgreSQL + Checkpoints
    FE->>API: GET /nexus/threads?q=...
    API->>DB: SELECT conversation_threads ORDER BY is_pinned DESC, updated_at DESC
    API-->>FE: 200 OK [ThreadSummary]
    FE->>API: GET /nexus/history/{user_id}/{thread_id}
    API->>DB: SELECT conversation_messages ORDER BY id ASC
    API-->>FE: 200 OK {messages}
    FE->>API: DELETE /nexus/history/{user_id}/{thread_id}
    API->>DB: DELETE messages + thread + LangGraph checkpoints
    API-->>FE: 200 OK
```

## 7. Document Upload
```mermaid
sequenceDiagram
    actor User
    participant FE as DocumentsClient
    participant API as POST /documents/upload
    participant R2 as Cloudflare R2
    participant DB as Neon PostgreSQL
    User->>FE: Select PDF/TXT
    FE->>API: Multipart upload (Bearer JWT)
    API->>API: Validate extension, size <= 10MB, %PDF- / UTF-8
    API->>R2: put_object(user_id/doc_id/filename, sha256)
    API->>DB: INSERT documents(status=processing) + document_processing_jobs
    API->>API: Extract text & split into chunks
    API->>DB: INSERT document_chunks(embedding vector(384))
    API->>DB: UPDATE documents(status=completed, chunks=N) + audit_logs
    API-->>FE: 200 OK {id, filename, chunks, sha256}
```

## 8. Document Embedding
```mermaid
sequenceDiagram
    participant Proc as DocumentProcessor
    participant Vec as vector_store.py
    participant Model as all-MiniLM-L6-v2
    participant Repo as PgVectorRepository
    participant PG as Neon pgvector
    Proc->>Vec: add_documents(chunks, user_id, doc_id)
    Vec->>Model: embed_documents(texts) [batch]
    Model-->>Vec: List[float[384]]
    Vec->>Repo: add_chunks(user_id, doc_id, chunk_inputs)
    Repo->>Repo: Assert len(embedding) == 384
    Repo->>PG: INSERT INTO document_chunks
```

## 9. RAG Retrieval
```mermaid
sequenceDiagram
    participant Agent as CareerAnalyzer / rag_node
    participant Rag as rag_service.py
    participant Model as all-MiniLM-L6-v2
    participant PG as Neon pgvector (HNSW)
    Agent->>Rag: retrieve_context(query, user_id)
    Rag->>Model: embed_query(query)
    Model-->>Rag: float[384]
    Rag->>PG: SELECT ... WHERE user_id = ? ORDER BY embedding <=> query LIMIT k
    PG-->>Rag: Top-k user-isolated chunks
    Rag-->>Agent: Joined context + citations
```

## 10. Progress Update
```mermaid
sequenceDiagram
    actor User
    participant FE as RoadmapClient / ProgressClient
    participant API as PATCH /roadmap/... or POST /progress/...
    participant DB as Neon PostgreSQL
    User->>FE: Toggle milestone or update skill
    FE->>API: Authenticated request
    API->>DB: UPDATE roadmap_milestones & roadmaps.phases_json
    opt sync_to_progress = true
        API->>DB: UPSERT user_progress (completed / total * 100)
    end
    API-->>FE: Updated Roadmap / UserProgress
```

## 11. Document Deletion
```mermaid
sequenceDiagram
    actor User
    participant FE as DocumentsClient
    participant API as DELETE /documents/{user_id}/{doc_id}
    participant DB as Neon PostgreSQL
    participant R2 as Cloudflare R2
    User->>FE: Click delete on document
    FE->>API: DELETE /documents/{user_id}/{doc_id}
    API->>API: Verify JWT user_id == path user_id
    API->>DB: DELETE FROM document_chunks WHERE user_id=? AND document_id=?
    API->>R2: delete_object(storage_key)
    API->>DB: DELETE FROM documents + INSERT audit_logs
    API-->>FE: 200 OK {id}
```

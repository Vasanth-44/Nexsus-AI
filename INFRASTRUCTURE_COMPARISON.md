# NEXUS AI — Free-Tier Infrastructure Comparison

**Verification Date:** 2026-12-28  
**Workload Profile:** Low-to-moderate traffic portfolio / early-stage SaaS AI application hosted on **Render Free** (backend) + **Vercel Hobby** (frontend).

---

## 1. Provider Comparison (Verified Official Free-Tier Quotas)

| Criterion | Supabase (Free Plan) | Neon Postgres (Free Tier) | Cloudflare R2 (Free Tier) |
|---|---|---|---|
| **Role** | Unified: Managed Postgres + `pgvector` + Object Storage | Database + `pgvector` only (no file storage) | Object Storage only (S3-compatible) |
| **PostgreSQL Storage** | **500 MB** per project (Nano shared compute) | **1 GB** per project (up to 20 GB account cap) | N/A |
| **`pgvector` Support** | Native `pgvector` extension included | Native `pgvector` extension included | N/A |
| **Object / File Storage** | **1 GB** total storage; **50 MB** max single file; public/private buckets | None | **10 GB-month** storage; **1M Class A** & **10M Class B** ops/month |
| **Egress / Bandwidth** | **5 GB** standard + **5 GB** cached egress/month | **5 GB** public network transfer/project | **$0 egress** (completely free outbound transfer) |
| **Connections & Pooling** | **60** direct max; **200** Supavisor pooler clients (default pool size 15) | Built-in serverless connection pooling; autoscaling up to 2 CU (~8 GB RAM); **100 CU-hours/month** | HTTP/S3 API (`boto3`) |
| **Inactivity / Pause Policy** | **Paused after 7 days (1 week)** of inactivity; manual restore via dashboard | Compute **scales to zero after 5 min** of inactivity (wakes automatically on next query; no 7-day hard pause) | Always active (no pause) |
| **Backups & Recovery** | **No automated daily backups / no PITR** on Free; manual `pg_dump` / `supabase db dump` | **6-hour copy-on-write history window** + 1 manual branch/snapshot; use `pg_dump` for portable dumps | Object versioning/manual export |
| **Credit Card Required?** | No | No | No (required only to exceed free tier / Pay-As-You-Go) |
| **Migration & Ops Complexity** | **Low** — single provider, single dashboard, Postgres + `pgvector` + Storage REST/S3 SDK | **Medium** — requires pairing with a separate storage provider (e.g. R2 or Supabase Storage) | **Low/Medium** — requires separate Cloudflare account + S3 credentials |
| **Vendor Lock-in** | **Low** — standard PostgreSQL + `pgvector` + S3-compatible / HTTP Storage wrapped behind `ObjectStorageService` | **Low** — standard PostgreSQL + `pgvector` | **Low** — standard S3 API (`boto3`) |

---

## 2. Capacity Check Against NEXUS AI Requirements

- **Relational Tables (`users`, `threads`, `messages`, `roadmaps`, `milestones`, `progress`, `documents`, `audit_logs`):** Typical usage is a few KB per user; thousands of users fit well under **50 MB**.
- **Vector Embeddings (`all-MiniLM-L6-v2`, 384 dimensions):**
  - 384 `float32` dimensions ≈ 1.5 KB raw vector + metadata/index overhead ≈ ~3–4 KB per chunk.
  - Even **50,000 chunks** (~150–200 MB) fits comfortably inside Supabase Free's **500 MB** database limit and Neon's **1 GB** limit.
- **Uploaded PDF/TXT Documents:** Enforcing a **10 MB per-file upload limit** (well under Supabase's **50 MB** free single-file cap) allows ~100–500+ typical resumes/PDFs inside **1 GB** Supabase Storage (or ~1,000+ inside **10 GB** Cloudflare R2).

---

## 3. Architecture Recommendation

### Recommended Unified Solution: **Supabase Free (PostgreSQL + `pgvector` + Private Supabase Storage)**

1. **Why Supabase Free is the best primary fit:**
   - Satisfies **all three missing persistence layers** (relational PostgreSQL, `pgvector` semantic search, and private object storage with signed URLs) in **one free-tier account** with **no credit card required**.
   - Built-in **Supavisor** connection pooling supports Render Free's small memory/connection footprint cleanly.
   - Because NEXUS AI abstracts persistence behind `DatabaseRepository` / `VectorRepository` / `ObjectStorageService`, there is zero lock-in to Supabase-specific APIs inside LangGraph agents or FastAPI business logic.

2. **Key Free-Tier Trade-offs to Mitigate:**
   - **7-Day Inactivity Pause (Supabase Free):** If the app receives zero DB queries for 7 consecutive days, Supabase pauses the project until manually resumed in the dashboard. *(Alternative if zero-intervention wakeup is preferred over unified management: **Neon Free** for Postgres + `pgvector` — scales to zero in 5 minutes and wakes automatically on request, paired with **Cloudflare R2** for 10 GB free zero-egress file storage.)*
   - **No Automatic Daily Backups on Supabase Free:** Mitigated by providing `scripts/export_data.py` + `pg_dump` backup procedures in `README.md` / `MIGRATION_PLAN.md`.
   - **Supavisor Connection Modes:** `pg_dump`, Alembic DDL migrations, and `PostgresSaver.setup()` require a **session-mode or direct connection** (port `5432`), whereas runtime stateless queries can use session or transaction pooling cleanly (`prepare_threshold=None` if using transaction mode with `psycopg`).

---

## 4. Decision Checkpoint

Because our repository layer (`ObjectStorageService`, `Database` config via `DATABASE_URL`) is provider-agnostic:
- **PostgreSQL + `pgvector`** works identically with **Supabase** or **Neon** via `DATABASE_URL`.
- **Object Storage** can implement `SupabaseStorageService` (with S3/HTTP fallback or `S3StorageService` for R2) behind `ObjectStorageService`.

Please confirm whether you want to proceed with **Option A (Unified Supabase Free: Postgres + `pgvector` + Supabase Storage)** or **Option B (Neon Free Postgres + `pgvector` + Cloudflare R2 Storage)** before we implement Phase 3–18!

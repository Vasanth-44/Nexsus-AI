# NEXUS AI — Safe Data Migration Plan & Runbook

**Objective:** Migrate existing SQLite, ChromaDB, and local upload data to **Neon PostgreSQL + `pgvector`** and **Cloudflare R2** with zero data loss and full SHA-256 verification.

---

## 1. Pre-Migration Checklist (MANDATORY BEFORE CUTOVER)

- [ ] **Confirm Render Production Data Status:** Determine whether `https://nexsus-ai-7gcu.onrender.com` holds live user accounts, documents, or threads that must be preserved. *(Remember: triggering a Render redeploy wipes Render Free's ephemeral disk.)*
- [ ] **Create Neon Project:** Enable `pgvector` (`CREATE EXTENSION IF NOT EXISTS vector;`), record **Pooled** (`DATABASE_URL`) and **Direct** (`DIRECT_DATABASE_URL`) connection strings.
- [ ] **Create Private Cloudflare R2 Bucket:** Create bucket (e.g., `nexsus-ai-docs`) with **no public access**, generate an S3 API token (`Object Read & Write`), and record `R2_ACCOUNT_ID`, `R2_BUCKET_NAME`, `R2_ACCESS_KEY_ID`, `R2_SECRET_ACCESS_KEY`.
- [ ] **Backup Source Data First:** Export any source SQLite/Chroma/uploads directory before touching target databases.

---

## 2. Step-by-Step Execution

### Step 1: Export Source Data (Read-Only)
```powershell
python scripts/export_data.py `
  --sqlite-path nexus.db `
  --chroma-dir chroma_db `
  --uploads-dir uploads `
  --output-dir backups/prod_pre_cutover
```
Verify `backups/prod_pre_cutover/manifest.json` counts and `data_sha256`.

### Step 2: Run Alembic Migrations on Neon PostgreSQL
```powershell
$env:DATABASE_URL="postgresql+psycopg://USER:PASS@HOST-pooler.neon.tech/neondb?sslmode=require"
$env:DIRECT_DATABASE_URL="postgresql+psycopg://USER:PASS@HOST.neon.tech/neondb?sslmode=require"
python -m alembic upgrade head
```

### Step 3: Dry-Run & Import Into Neon + Cloudflare R2
```powershell
$env:STORAGE_PROVIDER="r2"
$env:R2_ACCOUNT_ID="..."
$env:R2_BUCKET_NAME="..."
$env:R2_ACCESS_KEY_ID="..."
$env:R2_SECRET_ACCESS_KEY="..."

# 1. Validate checksums and schema without writing
python scripts/import_data.py --bundle-dir backups/prod_pre_cutover --dry-run

# 2. Idempotent transactional import
python scripts/import_data.py --bundle-dir backups/prod_pre_cutover
```

### Step 4: Verify Record Counts, Checksums & Vector Retrieval
```powershell
python scripts/verify_migration.py --bundle-dir backups/prod_pre_cutover
```
Confirm `"verified": true`, `"vector_retrieval_verified": true`, and `"mismatches": []`.

### Step 5: Explicit Approval & Production Cutover
Only after Step 4 passes:
1. Set `DATABASE_URL`, `DIRECT_DATABASE_URL`, `STORAGE_PROVIDER=r2`, and R2 secrets in Render Environment Variables.
2. Deploy updated `main` to Render and confirm `GET https://nexsus-ai-7gcu.onrender.com/health/ready` returns `200` with `"database_backend": "postgresql"` and `"storage_provider": "r2"`.
3. Configure `NEXT_PUBLIC_API_URL=https://nexsus-ai-7gcu.onrender.com` on Vercel and verify E2E login, assistant chat, document upload/download, and roadmap sync.

---

## 3. Rollback Plan
- **Before Render Cutover:** Neon + R2 are independent of live Render; aborting leaves live Render untouched.
- **After Render Cutover:**
  1. Keep `backups/prod_pre_cutover/` intact for at least 30 days.
  2. If a schema regression occurs, roll back Alembic (`python -m alembic downgrade -1`) or re-point Render to the prior commit (`3450ad8`) while preserving Neon data.
  3. Never run `Base.metadata.drop_all()` or delete R2 buckets during rollback.

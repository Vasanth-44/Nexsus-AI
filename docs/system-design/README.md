# NEXUS AI — System Design & Architecture Documentation

This directory documents the cloud-native architecture of **NEXUS AI** running on free-tier infrastructure: **Vercel** (Next.js frontend), **Render Free** (FastAPI + LangGraph backend), **Neon PostgreSQL + `pgvector`** (relational + vector persistence), and **Cloudflare R2** (private object storage).

## Contents

1. [System Architecture & C4 Diagrams](01_SYSTEM_ARCHITECTURE.md)
2. [Data & Storage Architecture (ERD, Schema, Indexing, R2, Backups)](02_DATA_AND_STORAGE_ARCHITECTURE.md)
3. [Request Flows (11 End-to-End Sequence Diagrams)](03_REQUEST_FLOWS.md)
4. [Distributed Systems, Reliability & Operations Runbook](04_DISTRIBUTED_SYSTEMS_AND_RELIABILITY.md)
5. [Architectural Decision Records (ADRs)](05_ADRS.md)
6. [System Design Interview Guide](NEXUS_SYSTEM_DESIGN_INTERVIEW.md)

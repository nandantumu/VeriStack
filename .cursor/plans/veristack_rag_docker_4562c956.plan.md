---
name: VeriStack RAG Docker
overview: Expand the existing high-level plan into a more detailed, stepwise implementation for a self-hosted RAG stack with Docker Compose, covering service scaffolding, ingestion, retrieval, UI, and backup/restore.
todos:
  - id: compose-skeleton
    content: Create compose, env, and README scaffolding
    status: pending
  - id: api-skeleton
    content: Build FastAPI app, models, and DB client
    status: pending
    dependencies:
      - compose-skeleton
  - id: db-schema
    content: Add schema/migration and init hooks
    status: pending
    dependencies:
      - api-skeleton
  - id: embed-service
    content: Implement embed/rerank HTTP service
    status: pending
    dependencies:
      - compose-skeleton
  - id: ingestion-worker
    content: Docling extract + chunk + index flow
    status: pending
    dependencies:
      - db-schema
      - embed-service
  - id: rag-path
    content: Retrieval, rerank, prompt, streaming LLM
    status: pending
    dependencies:
      - api-skeleton
      - embed-service
      - ingestion-worker
  - id: web-ui
    content: Upload + chat UI with streaming
    status: pending
    dependencies:
      - api-skeleton
  - id: backup-restore
    content: Scripts + documentation
    status: pending
    dependencies:
      - compose-skeleton
---

# VeriStack RAG Docker Plan (Detailed)

## Scope And Assumptions

- Target: single-host, offline-friendly Docker Compose stack; all data persisted locally.
- Default choices: FastAPI + Python worker, Qdrant, Postgres, Ollama; SPA UI (React) unless Streamlit is preferred later.
- No code exists yet; this plan creates all scaffolding and then implements each component.

## Architecture And Data Flow

```mermaid
flowchart LR
  subgraph client [Client]
    Browser[Browser]
  end
  subgraph stack [DockerCompose]
    Web[WebUI]
    API[BackendAPI]
    Worker[IngestionWorker]
    Embed[EmbedRerank]
    VecDB[VectorDB]
    MetaDB[MetadataDB]
    LLM[LLMServer]
  end
  subgraph vols [Volumes]
    PDFVol[pdf_storage]
    VecVol[vector_data]
    MetaVol[metadata_data]
    LLMVol[ollama_models]
  end
  Browser --> Web
  Web --> API
  API --> Embed
  API --> VecDB
  API --> MetaDB
  API --> LLM
  API --> PDFVol
  Worker --> PDFVol
  Worker --> Embed
  Worker --> VecDB
  Worker --> MetaDB
  VecDB --> VecVol
  MetaDB --> MetaVol
  LLM --> LLMVol
```

## Detailed Implementation Steps

### 1) Compose Skeleton And Environment

- Create `docker-compose.yml` with services: `web`, `api`, `worker`, `embed`, `qdrant`, `postgres`, `ollama`.
- Define volumes: `pdf_storage`, `vector_data`, `metadata_data`, `ollama_models`.
- Set `.env.example` with ports, model names, and paths (no secrets).
- Add `README.md` section for basic `docker compose up/down`, volume locations, and port map.

Files:

- [`/home/nandan/.cursor/worktrees/VeriStack__SSH__gc_/uta/docker-compose.yml`](/home/nandan/.cursor/worktrees/VeriStack__SSH__gc_/uta/docker-compose.yml)
- [`/home/nandan/.cursor/worktrees/VeriStack__SSH__gc_/uta/.env.example`](/home/nandan/.cursor/worktrees/VeriStack__SSH__gc_/uta/.env.example)
- [`/home/nandan/.cursor/worktrees/VeriStack__SSH__gc_/uta/README.md`](/home/nandan/.cursor/worktrees/VeriStack__SSH__gc_/uta/README.md)

### 2) Backend API Skeleton (FastAPI)

- Add `api/` with `Dockerfile`, `requirements.txt`, and `main.py`.
- Implement endpoints:
  - `POST /upload` (multipart PDF): save to `pdf_storage`, insert `documents` row, enqueue job.
  - `POST /chat` (JSON): embed query → vector search → rerank → prompt → stream LLM response.
  - `GET /health` for liveness.
- Create Pydantic models for requests/responses in `api/models/`.

Files:

- [`/home/nandan/.cursor/worktrees/VeriStack__SSH__gc_/uta/api/main.py`](/home/nandan/.cursor/worktrees/VeriStack__SSH__gc_/uta/api/main.py)
- [`/home/nandan/.cursor/worktrees/VeriStack__SSH__gc_/uta/api/models/`](/home/nandan/.cursor/worktrees/VeriStack__SSH__gc_/uta/api/models/)
- [`/home/nandan/.cursor/worktrees/VeriStack__SSH__gc_/uta/api/requirements.txt`](/home/nandan/.cursor/worktrees/VeriStack__SSH__gc_/uta/api/requirements.txt)

### 3) Metadata DB Schema And Migrations

- Add a minimal schema:
  - `documents(id, filename, path, status, created_at)`
  - `chunks(id, document_id, page_start, page_end, text_preview, created_at)`
  - `ingest_jobs(id, document_id, status, created_at, started_at, finished_at)`
- Add lightweight migration or init SQL on container start.

Files:

- [`/home/nandan/.cursor/worktrees/VeriStack__SSH__gc_/uta/api/db/schema.sql`](/home/nandan/.cursor/worktrees/VeriStack__SSH__gc_/uta/api/db/schema.sql)
- [`/home/nandan/.cursor/worktrees/VeriStack__SSH__gc_/uta/api/db/client.py`](/home/nandan/.cursor/worktrees/VeriStack__SSH__gc_/uta/api/db/client.py)

### 4) Embedding + Rerank Service

- Add `embed/` service with lightweight HTTP API:
  - `POST /embed` → vectors for list of texts.
  - `POST /rerank` → scores for query + candidate passages.
- Use `sentence-transformers` and a cross-encoder; cache models at startup.
- Provide health check endpoint.

Files:

- [`/home/nandan/.cursor/worktrees/VeriStack__SSH__gc_/uta/embed/server.py`](/home/nandan/.cursor/worktrees/VeriStack__SSH__gc_/uta/embed/server.py)
- [`/home/nandan/.cursor/worktrees/VeriStack__SSH__gc_/uta/embed/requirements.txt`](/home/nandan/.cursor/worktrees/VeriStack__SSH__gc_/uta/embed/requirements.txt)

### 5) Ingestion Worker

- Add `api/ingestion/` with Docling-based extraction:
  - Convert PDF → text + page mapping.
  - Chunk with overlap; keep page_start/page_end per chunk.
  - Write chunk metadata to Postgres.
  - Embed chunks via `embed` service; write vectors to Qdrant.
- Worker runs as separate process from API; polls `ingest_jobs`.

Files:

- [`/home/nandan/.cursor/worktrees/VeriStack__SSH__gc_/uta/api/ingestion/`](/home/nandan/.cursor/worktrees/VeriStack__SSH__gc_/uta/api/ingestion/)
- [`/home/nandan/.cursor/worktrees/VeriStack__SSH__gc_/uta/api/worker.py`](/home/nandan/.cursor/worktrees/VeriStack__SSH__gc_/uta/api/worker.py)

### 6) Vector DB Integration

- Use Qdrant client in API/worker; ensure collection exists on startup with correct dimensions.
- Store vectors with payload containing `chunk_id`, `document_id`, `page_start`, `page_end`.

Files:

- [`/home/nandan/.cursor/worktrees/VeriStack__SSH__gc_/uta/api/vector/qdrant.py`](/home/nandan/.cursor/worktrees/VeriStack__SSH__gc_/uta/api/vector/qdrant.py)

### 7) RAG Query Path

- In `api/rag/`, implement:
  - `embed_query()`
  - `retrieve_top_k()`
  - `rerank_candidates()`
  - `build_prompt()` with citations
  - `stream_llm()` using Ollama HTTP API
- Wire `POST /chat` to stream tokens to the UI.

Files:

- [`/home/nandan/.cursor/worktrees/VeriStack__SSH__gc_/uta/api/rag/`](/home/nandan/.cursor/worktrees/VeriStack__SSH__gc_/uta/api/rag/)

### 8) Web UI

- Add `web/` SPA with:
  - Upload form (file picker + progress)
  - Chat interface with streaming replies
  - Source citations (page numbers)
- API base URL configured via env at build/runtime.

Files:

- [`/home/nandan/.cursor/worktrees/VeriStack__SSH__gc_/uta/web/`](/home/nandan/.cursor/worktrees/VeriStack__SSH__gc_/uta/web/)

### 9) Backup And Restore

- Implement `scripts/backup.sh` and `scripts/restore.sh` to copy or tar `pdf_storage`, `vector_data`, `metadata_data`, and `ollama_models`.
- Document usage in `README.md`.

Files:

- [`/home/nandan/.cursor/worktrees/VeriStack__SSH__gc_/uta/scripts/backup.sh`](/home/nandan/.cursor/worktrees/VeriStack__SSH__gc_/uta/scripts/backup.sh)
- [`/home/nandan/.cursor/worktrees/VeriStack__SSH__gc_/uta/scripts/restore.sh`](/home/nandan/.cursor/worktrees/VeriStack__SSH__gc_/uta/scripts/restore.sh)

## Validation And Smoke Tests

- `docker compose up` starts all services and health checks pass.
- Upload a small PDF → document status transitions to `indexed`.
- Chat returns grounded answers with page citations.
- Backup/restore results in the same documents and vector counts after restart.

## Implementation Todos

- `compose-skeleton`: Create compose, env, and README scaffolding.
- `api-skeleton`: Build FastAPI app, models, and DB client.
- `db-schema`: Add schema/migration and init hooks.
- `embed-service`: Implement embed/rerank HTTP service.
- `ingestion-worker`: Docling extract + chunk + index flow.
- `rag-path`: Retrieval, rerank, prompt, streaming LLM.
- `web-ui`: Upload + chat UI with streaming.
- `backup-restore`: Scripts + documentation.
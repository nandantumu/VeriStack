# VeriStack: Self-Hosted RAG Stack Plan

## Goals (from user stories)

- Run UI, ingestion, DBs, embeddings, reranker, and 14B LLM entirely on your workstation (no data off-network).
- Deploy and operate via Docker Compose (single host, easy up/down, reproducible, portable).
- Persist and back up all data on local volumes (PDFs, metadata, vector indexes).
- Upload and persist PDFs; index with text extraction (**Docling**), chunking with page provenance, and vector embeddings.
- Chat over the corpus using a self-hosted 14B LLM with retrieval + reranking so answers are grounded in your documents.

---

## High-Level Architecture

```mermaid
flowchart LR
  subgraph client [Client]
    Browser[Browser]
  end
  subgraph stack [Docker Compose Stack]
    UI[Web UI]
    API[Backend API]
    Worker[Ingestion Worker]
    Embed[Embedding Service]
    Rerank[Reranker]
    VecDB[(Vector DB)]
    MetaDB[(Metadata DB)]
    LLM[LLM Server 14B]
  end
  subgraph volumes [Local Volumes]
    PDFVol[pdf_storage]
    VecVol[vector_data]
    MetaVol[metadata]
  end
  Browser --> UI
  UI --> API
  API --> Worker
  API --> Embed
  API --> Rerank
  API --> LLM
  Worker --> Embed
  Worker --> VecDB
  Worker --> MetaDB
  API --> VecDB
  API --> MetaDB
  API --> PDFVol
  Worker --> PDFVol
  VecDB --> VecVol
  MetaDB --> MetaVol
```

- **Web UI**: Chat + PDF upload; talks only to Backend API.
- **Backend API**: Auth-optional REST/optional WebSocket; uploads PDFs to disk and enqueues ingestion; chat endpoint: embed query → vector search → rerank → prompt LLM → stream response.
- **Ingestion worker**: Consumes jobs (e.g. from DB or in-memory queue); for each PDF: extract text with **Docling**, chunk with page refs, call Embedding Service, write to Vector DB and Metadata DB; files read from `pdf_storage`.
- **Embedding service**: One service that runs both embedder and reranker (same Python + sentence-transformers/cross-encoder) to reduce containers; optional split later.
- **Vector DB**: Stores document chunks and vectors; runs in Docker, data on `vector_data` volume.
- **Metadata DB**: Stores document metadata, chunk metadata, and optionally job queue; data on `metadata` volume.
- **LLM server**: Serves a 14B model (e.g. via Ollama or vLLM); API only from backend.

All persistent state: `pdf_storage`, `vector_data`, `metadata` (and optional model cache volume). Backup = copy these volumes; restore = attach and bring stack up.

---

## Technology Choices (recommended defaults)

| Concern                                 | Choice                                                                          | Rationale                                                                                                                                                |

| --------------------------------------- | ------------------------------------------------------------------------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------- |

| Backend + ingestion + embeddings/rerank | **Python 3.11+**                                                                | Best ecosystem for PDF (Docling), sentence-transformers, and RAG pipelines.                                                                              |

| Web UI                                  | **React or Vue SPA** (or **Streamlit** for fastest MVP)                         | Chat + upload; SPA gives a polished UX and fits Docker; Streamlit is one Python app if you prefer speed to customize.                                    |

| PDF extraction                          | **Docling**                                                                     | Docling handles academic PDFs (tables, layout, structure) well; use its document conversion API for text + page/block mapping.                           |

| Chunking                                | **Fixed-size with overlap + page boundaries**                                   | Preserve page numbers per chunk for citations; e.g. 512 tokens, 50 overlap, don’t split mid-page when possible.                                          |

| Embeddings                              | **sentence-transformers** (e.g. `all-MiniLM-L6-v2` or `BAAI/bge-small-en-v1.5`) | Runs in same container as API/worker or dedicated microservice; no cloud.                                                                                |

| Reranker                                | **Cross-encoder** (e.g. `BAAI/bge-reranker-base`)                               | Run in same Python service as embeddings to reuse GPU/CPU.                                                                                               |

| Vector DB                               | **Qdrant** or **Chroma**                                                        | Both Docker-friendly, good Python clients; Qdrant scales better; Chroma is simpler. Alternative: **pgvector** if you want one DB for metadata + vectors. |

| Metadata DB                             | **PostgreSQL** (or **SQLite** if minimal)                                       | Postgres: one DB + pgvector possible; SQLite: single file, easy backup.                                                                                  |

| LLM server                              | **Ollama** (default) or **vLLM**                                                | Ollama: trivial to add 14B model and manage; vLLM: higher throughput if you have a strong GPU.                                                           |

| Orchestration                           | **Docker Compose**                                                              | Single `docker-compose.yml` (or Compose V2 `compose.yaml`); all services and volumes defined there.                                                      |

---

## Service Layout (Docker Compose)

- `**app**` (or `web`): Frontend (Node-built SPA or Streamlit). Port e.g. 3000 or 8501.
- `**api**`: Backend API (FastAPI/Flask). Port 8000. Serves upload, chat, and (optional) job status.
- `**worker**`: Ingestion worker (same codebase as API, different command: `worker` or `celery`). No exposed port.
- `**embed**`: Embedding + reranker service (Python, sentence-transformers). Port 8080 (HTTP) or unix socket; only API/worker call it.
- `**qdrant**` (or `chroma`): Vector DB. Port 6333 (Qdrant) or 8001 (Chroma). Data volume.
- `**postgres**`: Metadata DB (+ optional pgvector). Port 5432 internal only. Data volume.
- `**ollama**` (or `vllm`): LLM server. Port 11434 (Ollama) or 8000 (vLLM). Optional volume for model cache.

Volumes (all local, no cloud):

- `**pdf_storage**`: Mount at e.g. `/data/pdfs`; raw PDFs and filenames.
- `**vector_data**`: Qdrant/Chroma persistence.
- `**metadata_data**`: Postgres (or SQLite file path) persistence.
- `**ollama_models**` (optional): Ollama model cache so you don’t re-download after restart.

---

## Data Flows

### Upload and indexing

1. User uploads PDF in UI → API stores file under `pdf_storage` with a unique ID (e.g. UUID), writes a row to metadata DB (path, name, status = `pending`), and enqueues an ingestion job (e.g. in Postgres or Redis).
2. Worker picks up job, reads PDF path from metadata, runs **Docling (or PyMuPDF)** → full text + per-page or per-block mapping.
3. Chunker splits text into chunks (e.g. 512 tokens, overlap 50), attaching **page numbers** to each chunk; stores chunk records in metadata DB (doc_id, page_start, page_end, text_snippet).
4. Worker calls **embedding service** for chunk texts → gets vectors; writes vectors + chunk IDs to **vector DB** (collection keyed by corpus or doc_id).
5. Worker updates document status to `indexed` in metadata DB.

### Chat (RAG)

1. User sends message in UI → API receives query.
2. API calls **embedding service** to embed query.
3. API queries **vector DB** for top-k (e.g. 20–30) candidate chunks.
4. API sends query + candidate chunks to **reranker** (same service), gets top-n (e.g. 5).
5. API builds a prompt: system + retrieved chunks (with page refs) + conversation history + user message; sends to **LLM server**; streams response back to UI.
6. UI displays streamed reply and (optional) “Sources: pages X, Y, Z”.

---

## Repo Structure (suggested)

```
VeriStack/
├── docker-compose.yml      # All services and volumes
├── .env.example            # Ports, paths, model names (no secrets required for local)
├── README.md               # How to run, backup, restore
├── api/                    # Backend + worker
│   ├── Dockerfile
│   ├── requirements.txt
│   ├── main.py             # FastAPI app: upload, chat, health
│   ├── ingestion/          # PDF extract, chunk, embed, write to vector + meta
│   ├── rag/                # Query embed, retrieve, rerank, prompt LLM
│   └── models/             # Pydantic/schemas for documents, chunks, chat
├── embed/                  # Embedding + reranker service (or merged into api)
│   ├── Dockerfile
│   ├── requirements.txt
│   └── server.py           # Small HTTP server: /embed, /rerank
├── web/                    # Frontend (if SPA)
│   ├── Dockerfile          # Build + nginx or serve static
│   ├── package.json
│   └── src/                # Chat component, upload, API client
├── ingest-pdf/             # Optional: shared lib for Docling/PyMuPDF + chunking
│   └── ...
└── scripts/
    ├── backup.sh           # Copy volumes to a path
    └── restore.sh          # Restore volumes from backup
```

If you use **Streamlit** for the UI, replace `web/` with a `streamlit/` app and a single Dockerfile that runs Streamlit; it can call the same API.

---

## Implementation Order

1. **Docker Compose skeleton** – Define services (api, worker, embed, qdrant, postgres, ollama), networks, and volumes; no app logic yet. Get `docker compose up` to start all containers (with placeholder or minimal commands).
2. **Metadata DB schema** – Tables: documents (id, path, filename, status, created_at), chunks (id, document_id, page_start, page_end, text_preview, created_at). Optional: job queue table for ingestion.
3. **Embedding service** – Implement `/embed` (list of texts → vectors) and `/rerank` (query + list of passages → scores); Dockerfile + add to Compose.
4. **Vector DB** – Create collection(s) on startup; document in README how to run migrations if needed (e.g. Qdrant collections with correct dimension).
5. **PDF ingestion pipeline** – In worker: **Docling** → text + page mapping; chunker with page provenance; call embed service; write to vector DB and metadata DB; update document status.
6. **Backend API** – Upload endpoint (save to `pdf_storage`, insert document, enqueue job); chat endpoint (embed query → vector search → rerank → build prompt → call LLM → stream); health checks.
7. **LLM integration** – Configure Ollama (or vLLM) in Compose; document pulling a 14B model (e.g. `ollama pull llama3.2:14b`); API uses same hostname as service name for requests.
8. **Web UI** – Chat view (message list + input), optional source citations; upload form (file picker + progress); call API from same origin or via Compose hostname.
9. **Backup/restore** – Scripts that archive `pdf_storage`, `vector_data`, `metadata_data` (and optionally `ollama_models`); restore instructions in README.

---

## Backup and Restore (user story 3)

- **Backup**: Stop stack (or run from read-only snapshot); copy `pdf_storage`, `vector_data`, `metadata_data` (and optionally `ollama_models`) to a timestamped directory or tarball.
- **Restore**: Place backed-up data into the same volume paths (or replace volume contents), then `docker compose up`. No cloud dependency; all identifiers (paths, IDs) stay local.

---

## Optional Enhancements (out of scope for initial plan)

- **Auth**: Simple API key or login so only you can upload and chat.
- **Multiple corpora or namespaces**: Separate vector collections or metadata filters per “library”.
- **CPU-only fallback**: Smaller embedding model and quantized 14B (e.g. GGUF) with llama.cpp server instead of vLLM; same Compose layout, different images/commands.

---

## Clarifications That May Affect the Plan

- **GPU**: Do you have an NVIDIA GPU? (Affects whether we use CUDA images for embed/rerank/LLM and vLLM vs Ollama.)
- **UI preference**: Prefer a minimal SPA (React/Vue), or is a quick Streamlit UI acceptable for the first version?
- **Vector DB**: Any preference for Qdrant vs Chroma vs pgvector (e.g. “one DB” with Postgres)?

Once you confirm these (or accept the defaults above), the next step is to implement the Compose skeleton and then each component in the order listed.
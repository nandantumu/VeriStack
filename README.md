# VeriStack: Self-Hosted RAG Stack

A complete self-hosted Retrieval-Augmented Generation (RAG) stack that runs entirely on your workstation. Upload PDFs, index them with embeddings, and chat with your documents using a self-hosted 14B LLM—all without sending data off your network.

## Features

- 🐳 **Docker Compose Deployment**: Single command to start all services
- 📄 **PDF Processing**: Extract text from PDFs using Docling with page-level provenance
- 🔍 **Vector Search**: Qdrant vector database for semantic search
- 🎯 **Reranking**: Cross-encoder reranking for improved retrieval quality
- 🤖 **Self-Hosted LLM**: Ollama integration for 14B model inference
- 💾 **Local Data**: All data (PDFs, vectors, metadata) stored in local Docker volumes
- 🔄 **Backup/Restore**: Simple scripts to backup and restore all data

## Architecture

```
┌─────────┐
│ Browser │
└────┬────┘
     │
     ▼
┌─────────┐     ┌─────────┐     ┌─────────┐
│   Web   │────▶│   API   │────▶│  Worker │
│ (UI)    │     │         │     │         │
└─────────┘     └────┬────┘     └────┬────┘
                     │                │
          ┌──────────┼──────────┐     │
          │          │          │     │
          ▼          ▼          ▼     ▼
     ┌────────┐ ┌────────┐ ┌────────┐
     │ Qdrant │ │ Embed  │ │ Ollama │
     │ (Vec)  │ │ Service│ │ (LLM)  │
     └────────┘ └────────┘ └────────┘
          │          │
          ▼          ▼
     ┌────────┐ ┌────────┐
     │Postgres│ │  PDFs  │
     │(Meta)  │ │Storage │
     └────────┘ └────────┘
```

## Prerequisites

- Docker and Docker Compose installed
- At least 16GB RAM (32GB recommended for 14B model)
- NVIDIA GPU recommended (but CPU-only is possible with smaller models)
- ~50GB free disk space for models and data

## Quick Start

1. **Clone and navigate to the repository:**
   ```bash
   cd VeriStack
   ```

2. **Start all services:**
   ```bash
   docker compose up -d
   ```

3. **Pull the LLM model (first time only):**
   ```bash
   docker exec veristack_ollama ollama pull llama3.2:14b
   ```
   
   For CPU-only or less memory, use a smaller model:
   ```bash
   docker exec veristack_ollama ollama pull llama3.2:3b
   ```

4. **Access the web UI:**
   Open your browser to http://localhost:8501

5. **Upload a PDF and start chatting!**

## Services

| Service | Port | Description |
|---------|------|-------------|
| Web UI (Streamlit) | 8501 | User interface for chat and uploads |
| API | 8000 | Backend REST API |
| Qdrant | 6333 | Vector database |
| Postgres | 5432 | Metadata database (internal) |
| Ollama | 11434 | LLM server |
| Embed Service | 8080 | Embedding and reranking service (internal) |
| **Grafana** | **3001** | **Monitoring dashboard (GPU, VRAM, logs)** |
| Prometheus | 9091 | Metrics storage (GPU/DCGM) |
| Loki | 3100 | Log aggregation (internal) |

## Configuration

All service config and environment variables live in **`.env.example`**. Compose uses that file by default so the stack runs without any setup.

To override (e.g. passwords, model names, or feature flags):

1. Copy the template: `cp .env.example .env`
2. Edit `.env` with your values
3. In `docker-compose.yml`, change each `env_file: .env.example` to `env_file: .env` (or use a `docker-compose.override.yml` that sets `env_file: .env` for the services you need to override)

Variables are grouped in `.env.example` by service (PostgreSQL, embed, API, worker, web). Key ones:

- **PostgreSQL**: `POSTGRES_USER`, `POSTGRES_PASSWORD`, `POSTGRES_DB`
- **Embed**: `EMBEDDING_MODEL`, `RERANKER_MODEL`
- **API / LLM**: `LLM_MODEL`, `LLM_TEMPERATURE`, chunk/retrieval sizes, Docling enrichment flags
- **Worker**: overrides in compose (smaller chunks, picture enrichments off by default)
- **Web**: `API_URL`

### VLM PDF Parsing (Optional)

VeriStack supports two PDF parsing pipelines via Docling:

1. **Standard pipeline** (default): Uses `ThreadedPdfPipeline` with GPU-accelerated layout analysis, optional code/formula/picture enrichments
2. **VLM pipeline**: Uses vision-language model (Granite Docling) via Ollama for AI-powered page understanding

To enable VLM parsing:

1. **Pull the Granite Docling model** into Ollama:
   ```bash
   # After starting the stack
   bash scripts/pull_ollama_granite_docling.sh
   
   # Or manually
   docker compose exec ollama ollama pull ibm/granite-docling:258m
   ```

2. **Enable VLM mode** by uncommenting these lines in [docker-compose.yml](docker-compose.yml) under the `worker` service:
   ```yaml
   - DOCLING_PIPELINE=vlm
   - DOCLING_VLM_OLLAMA_URL=http://ollama:11434/v1/chat/completions
   ```

3. **Rebuild and restart** the worker:
   ```bash
   docker compose down
   docker compose up --build -d
   ```

**Notes:**
- VLM pipeline analyzes each page with a vision model (slower but may handle complex layouts better)
- The model runs in Ollama (not in the worker), so no additional GPU memory in the worker container
- For local (non-Docker) development, use `DOCLING_VLM_OLLAMA_URL=http://localhost:11434/v1/chat/completions`

## Usage

### Uploading Documents

1. Open the web UI at http://localhost:8501
2. Use the sidebar to upload a PDF file
3. The document will be automatically indexed (extracted, chunked, embedded)
4. Check the document status in the sidebar

### Chatting with Documents

1. Type your question in the chat interface
2. The system will:
   - Embed your query
   - Search for relevant chunks in the vector database
   - Rerank results for better relevance
   - Generate an answer using the LLM with retrieved context
3. Sources are shown with page numbers

### Monitoring (GPU, VRAM & logs)

The stack includes an optional monitoring suite: **Grafana** (dashboard), **Prometheus** (metrics), **Loki** (logs), **Promtail** (log collection), **NVIDIA DCGM Exporter** (GPU metrics per device), and a **per-container GPU exporter** (GPU memory per Docker container). They start with the rest of the stack.

1. **Open Grafana:** http://localhost:3001  
   - Login: `admin` / `admin` (change on first login if desired).

2. **Dashboard:** Open **Dashboards → VeriStack → VeriStack – GPU, VRAM & logs**.  
   - **GPU utilization (%)** and **GPU VRAM used** per device (from DCGM).  
   - **Per-container GPU usage**: **GPU memory by container** (stacked and per-line) so you can see which container (e.g. `veristack_embed`, `veristack_worker`, `veristack_ollama`) is using how much VRAM.  
   - **GPU temperature** and **GPU power usage**.  
   - **All container logs** (Loki): aggregated logs from all Docker containers; filter by `container` (e.g. `veristack_api`, `veristack_worker`).

3. **Logs only:** In Grafana go to **Explore**, choose **Loki**, and run e.g. `{container=~"veristack_.+"}` to see VeriStack container logs.

GPU metrics require the **NVIDIA Container Toolkit** and drivers on the host; see [NVIDIA Container Toolkit](https://docs.nvidia.com/datacenter/cloud-native/container-toolkit/). If you have no GPU, the DCGM exporter may fail to start; you can still use Grafana for Prometheus (self-metrics) and Loki/Promtail for logs.

### API Endpoints

- `GET /health` - Health check for all services
- `POST /upload` - Upload a PDF file
- `GET /documents` - List all uploaded documents
- `POST /chat` - Chat endpoint (streaming)
- `POST /chat/stream` - Chat endpoint with sources

## Backup and Restore

### Backup

Stop the stack and backup all volumes:

```bash
./scripts/backup.sh
```

This creates a timestamped backup in `./backups/` containing all PDFs, vectors, metadata, and models.

### Restore

Restore from a backup:

```bash
./scripts/restore.sh ./backups/veristack_backup_YYYYMMDD_HHMMSS
```

Then start the stack:

```bash
docker compose up -d
```

## Data Volumes

All persistent data is stored in Docker volumes:

- `veristack_pdf_storage` - Uploaded PDF files
- `veristack_vector_data` - Qdrant vector database
- `veristack_metadata_data` - PostgreSQL database
- `veristack_ollama_models` - Ollama model cache
- `prometheus_data` - Prometheus metrics (monitoring)
- `loki_data` - Loki logs (monitoring)
- `grafana_data` - Grafana dashboards and settings (monitoring)

## Development

### Project Structure

```
VeriStack/
├── docker-compose.yml      # Service definitions
├── api/                    # Backend API and worker
│   ├── main.py            # FastAPI application
│   ├── ingestion/         # PDF processing pipeline
│   ├── rag/               # Retrieval and generation
│   └── models/            # Database models and schemas
├── embed/                 # Embedding service
│   └── server.py          # Embedding and reranking endpoints
├── web/                   # Streamlit UI
│   └── app.py             # Web interface
├── monitoring/            # Optional: Grafana, Prometheus, Loki, Promtail, DCGM, per-container GPU
│   ├── gpu-container-exporter/  # Per-container GPU memory (nvidia-smi + Docker)
│   ├── prometheus/       # Prometheus config
│   ├── loki/              # Loki config
│   ├── promtail/          # Promtail config (Docker log collection)
│   └── grafana/           # Grafana provisioning (datasources, dashboards)
└── scripts/               # Backup/restore scripts
```

### Running Locally (Development)

1. Install dependencies:
   ```bash
   cd api && pip install -r requirements.txt
   cd ../embed && pip install -r requirements.txt
   cd ../web && pip install -r requirements.txt
   ```

2. Set environment variables (see `.env.example`)

3. Start services individually or use Docker Compose

## Troubleshooting

### Services not starting

Check service health:
```bash
docker compose ps
docker compose logs <service_name>
```

### LLM not responding

1. Verify Ollama model is pulled:
   ```bash
   docker exec veristack_ollama ollama list
   ```

2. Check Ollama logs:
   ```bash
   docker compose logs ollama
   ```

### Out of memory

- Use a smaller LLM model (e.g., `llama3.2:3b` instead of `llama3.2:14b`)
- Reduce chunk size in `api/ingestion/chunker.py`
- Reduce `top_k` in retrieval

### Slow embedding

- The first request loads models (can take 30-60 seconds)
- Consider using GPU-enabled Docker images for faster inference

## Model Recommendations

### Embedding Models
- **BAAI/bge-small-en-v1.5** (default) - Good balance of speed and quality
- **BAAI/bge-base-en-v1.5** - Better quality, slower
- **all-MiniLM-L6-v2** - Fastest, smaller size

### Reranking Models
- **BAAI/bge-reranker-base** (default) - Good quality
- **BAAI/bge-reranker-large** - Better quality, slower

### LLM Models (Ollama)
- **llama3.2:14b** (default) - Best quality, requires 16GB+ RAM
- **llama3.2:3b** - Good for CPU or limited RAM
- **mistral:7b** - Alternative 7B model

## License

This project is provided as-is for self-hosted use.

## Contributing

This is a self-hosted stack. Feel free to fork and customize for your needs!

## Support

For issues or questions, check the logs:
```bash
docker compose logs
```

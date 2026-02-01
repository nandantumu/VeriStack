---
name: VeriStack Full Implementation
overview: "Complete implementation guide for a self-hosted RAG stack with all technical specifications: Dockerfiles, dependencies, configurations, error handling, and operational details needed to build from scratch."
todos:
  - id: compose
    content: Create docker-compose.yml with all 7 services, health checks, and volumes
    status: completed
  - id: env
    content: Create .env.example with all configuration variables
    status: completed
  - id: db-schema
    content: Create api/init_db.sql with documents, chunks, and jobs tables
    status: completed
  - id: api-config
    content: Create api/config.py with Pydantic settings
    status: completed
  - id: api-models
    content: Create api/models/ with SQLAlchemy models and Pydantic schemas
    status: completed
  - id: api-db-session
    content: Create api/models/db_session.py for database connection management
    status: completed
  - id: pdf-extractor
    content: Create api/ingestion/pdf_extractor.py with Docling and PyMuPDF fallback
    status: completed
  - id: chunker
    content: Create api/ingestion/chunker.py with token-based chunking and page tracking
    status: completed
  - id: processor
    content: Create api/ingestion/processor.py to orchestrate extraction, chunking, and embedding
    status: completed
  - id: worker
    content: Create api/ingestion/worker.py with polling loop and graceful shutdown
    status: completed
  - id: retriever
    content: Create api/rag/retriever.py for vector search and reranking
    status: completed
  - id: llm-client
    content: Create api/rag/llm_client.py with streaming Ollama integration
    status: completed
  - id: api-main
    content: Create api/main.py with FastAPI app and all endpoints
    status: completed
  - id: api-dockerfile
    content: Create api/Dockerfile with multi-stage build
    status: completed
  - id: embed-server
    content: Create embed/server.py with embedding and reranking endpoints
    status: completed
  - id: embed-dockerfile
    content: Create embed/Dockerfile
    status: completed
  - id: web-app
    content: Create web/app.py Streamlit chat interface
    status: completed
  - id: web-dockerfile
    content: Create web/Dockerfile
    status: completed
  - id: setup-script
    content: Create setup.sh for first-time initialization
    status: completed
  - id: backup-scripts
    content: Create scripts/backup.sh and scripts/restore.sh
    status: completed
  - id: readme
    content: Create README.md with setup instructions and usage guide
    status: completed
---


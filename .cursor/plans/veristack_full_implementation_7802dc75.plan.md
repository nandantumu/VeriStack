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

# VeriStack: Complete Implementation Guide

## 1. System Requirements

### Hardware Requirements

| Component | Minimum | Recommended |

|-----------|---------|-------------|

| CPU | 8 cores | 16+ cores |

| RAM | 16 GB | 32+ GB |

| Storage | 50 GB SSD | 200+ GB NVMe |

| GPU (optional) | - | NVIDIA RTX 3080+ (16GB VRAM) |

**Memory Breakdown (CPU-only mode)**:

- Ollama 14B model (Q4 quantized): ~8-10 GB RAM
- Embedding model: ~500 MB RAM
- Reranker model: ~500 MB RAM
- PostgreSQL: ~256 MB RAM
- Qdrant: ~512 MB RAM (scales with vectors)
- API/Worker: ~256 MB each

---

## 2. Architecture Overview

```mermaid
flowchart TB
    subgraph client [Client Layer]
        Browser[Browser]
    end
    
    subgraph frontend [Frontend Service]
        WebUI[Streamlit Web UI<br/>Port 8501]
    end
    
    subgraph backend [Backend Services]
        API[FastAPI Backend<br/>Port 8000]
        Worker[Ingestion Worker<br/>Background Process]
    end
    
    subgraph ml [ML Services]
        Embed[Embedding Service<br/>Port 8080]
        LLM[Ollama LLM<br/>Port 11434]
    end
    
    subgraph storage [Storage Layer]
        Postgres[(PostgreSQL<br/>Port 5432)]
        Qdrant[(Qdrant Vector DB<br/>Port 6333)]
    end
    
    subgraph volumes [Docker Volumes]
        PDFVol[pdf_storage]
        VecVol[qdrant_data]
        MetaVol[postgres_data]
        ModelVol[ollama_models]
    end
    
    Browser --> WebUI
    WebUI --> API
    API --> Worker
    API --> Embed
    API --> LLM
    API --> Postgres
    API --> Qdrant
    Worker --> Embed
    Worker --> Postgres
    Worker --> Qdrant
    Postgres --> MetaVol
    Qdrant --> VecVol
    API --> PDFVol
    Worker --> PDFVol
    LLM --> ModelVol
```

---

## 3. Project Structure

```
veristack/
├── docker-compose.yml
├── .env                        # Environment variables (create from .env.example)
├── .env.example
├── .gitignore
├── README.md
├── setup.sh                    # First-time setup script
│
├── api/
│   ├── Dockerfile
│   ├── .dockerignore
│   ├── requirements.txt
│   ├── main.py                 # FastAPI application entry point
│   ├── config.py               # Pydantic settings from environment
│   ├── init_db.sql             # PostgreSQL schema
│   ├── models/
│   │   ├── __init__.py
│   │   ├── database.py         # SQLAlchemy ORM models
│   │   ├── schemas.py          # Pydantic request/response schemas
│   │   └── db_session.py       # Database connection and session
│   ├── ingestion/
│   │   ├── __init__.py
│   │   ├── pdf_extractor.py    # Docling text extraction
│   │   ├── chunker.py          # Text chunking with page tracking
│   │   ├── processor.py        # Full ingestion pipeline
│   │   └── worker.py           # Background job processor
│   └── rag/
│       ├── __init__.py
│       ├── retriever.py        # Vector search + reranking
│       └── llm_client.py       # Ollama streaming client
│
├── embed/
│   ├── Dockerfile
│   ├── .dockerignore
│   ├── requirements.txt
│   └── server.py               # Embedding/reranking FastAPI service
│
├── web/
│   ├── Dockerfile
│   ├── .dockerignore
│   ├── requirements.txt
│   └── app.py                  # Streamlit chat interface
│
└── scripts/
    ├── backup.sh               # Volume backup script
    └── restore.sh              # Volume restore script
```

---

## 4. Environment Configuration

### .env.example

```bash
# === Database ===
POSTGRES_USER=veristack
POSTGRES_PASSWORD=veristack_secret_change_me
POSTGRES_DB=veristack
DATABASE_URL=postgresql://${POSTGRES_USER}:${POSTGRES_PASSWORD}@postgres:5432/${POSTGRES_DB}

# === Vector Database ===
QDRANT_HOST=qdrant
QDRANT_PORT=6333
QDRANT_COLLECTION=documents

# === Embedding Service ===
EMBED_SERVICE_URL=http://embed:8080
EMBEDDING_MODEL=BAAI/bge-small-en-v1.5
EMBEDDING_DIMENSION=384
RERANKER_MODEL=BAAI/bge-reranker-base

# === LLM Service ===
LLM_SERVICE_URL=http://ollama:11434
LLM_MODEL=qwen2.5:14b
LLM_CONTEXT_LENGTH=8192
LLM_TEMPERATURE=0.7

# === PDF Storage ===
PDF_STORAGE_PATH=/data/pdfs
MAX_UPLOAD_SIZE_MB=100

# === RAG Parameters ===
CHUNK_SIZE_TOKENS=512
CHUNK_OVERLAP_TOKENS=50
RETRIEVAL_TOP_K=20
RERANK_TOP_N=5

# === Worker Settings ===
WORKER_POLL_INTERVAL_SECONDS=5
WORKER_BATCH_SIZE=1
WORKER_MAX_RETRIES=3

# === Logging ===
LOG_LEVEL=INFO
LOG_FORMAT=json
```

---

## 5. Dockerfiles

### api/Dockerfile

```dockerfile
FROM python:3.11-slim as builder

WORKDIR /app

# Install build dependencies
RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    curl \
    && rm -rf /var/lib/apt/lists/*

# Install Python dependencies
COPY requirements.txt .
RUN pip wheel --no-cache-dir --no-deps --wheel-dir /app/wheels -r requirements.txt

# --- Production stage ---
FROM python:3.11-slim

WORKDIR /app

# Install runtime dependencies (for Docling PDF processing)
RUN apt-get update && apt-get install -y --no-install-recommends \
    libgl1-mesa-glx \
    libglib2.0-0 \
    poppler-utils \
    tesseract-ocr \
    curl \
    && rm -rf /var/lib/apt/lists/*

# Copy wheels and install
COPY --from=builder /app/wheels /wheels
RUN pip install --no-cache /wheels/*

# Copy application code
COPY . .

# Create non-root user
RUN useradd -m -u 1000 appuser && \
    mkdir -p /data/pdfs && \
    chown -R appuser:appuser /app /data
USER appuser

EXPOSE 8000

# Health check
HEALTHCHECK --interval=30s --timeout=10s --start-period=5s --retries=3 \
    CMD curl -f http://localhost:8000/health || exit 1

CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8000"]
```

### api/requirements.txt

```
# Web framework
fastapi==0.109.0
uvicorn[standard]==0.27.0
python-multipart==0.0.6

# Database
sqlalchemy==2.0.25
psycopg2-binary==2.9.9
alembic==1.13.1

# PDF Processing
docling==1.16.0
pymupdf==1.23.8

# Vector DB
qdrant-client==1.7.3

# HTTP client
httpx==0.26.0
aiohttp==3.9.1

# Utilities
pydantic==2.5.3
pydantic-settings==2.1.0
python-dotenv==1.0.0
tenacity==8.2.3

# Tokenization (for chunking)
tiktoken==0.5.2
```

### embed/Dockerfile

```dockerfile
FROM python:3.11-slim

WORKDIR /app

# Install dependencies
RUN apt-get update && apt-get install -y --no-install-recommends \
    curl \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

# Create non-root user
RUN useradd -m -u 1000 appuser && chown -R appuser:appuser /app
USER appuser

# Pre-download models at build time (optional, makes container larger but faster startup)
# RUN python -c "from sentence_transformers import SentenceTransformer; SentenceTransformer('BAAI/bge-small-en-v1.5')"
# RUN python -c "from sentence_transformers import CrossEncoder; CrossEncoder('BAAI/bge-reranker-base')"

EXPOSE 8080

HEALTHCHECK --interval=30s --timeout=10s --start-period=60s --retries=3 \
    CMD curl -f http://localhost:8080/health || exit 1

CMD ["uvicorn", "server:app", "--host", "0.0.0.0", "--port", "8080"]
```

### embed/requirements.txt

```
fastapi==0.109.0
uvicorn[standard]==0.27.0
sentence-transformers==2.2.2
torch==2.1.2
numpy==1.26.3
pydantic==2.5.3
```

### web/Dockerfile

```dockerfile
FROM python:3.11-slim

WORKDIR /app

RUN apt-get update && apt-get install -y --no-install-recommends \
    curl \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

RUN useradd -m -u 1000 appuser && chown -R appuser:appuser /app
USER appuser

EXPOSE 8501

HEALTHCHECK --interval=30s --timeout=10s --start-period=5s --retries=3 \
    CMD curl -f http://localhost:8501/_stcore/health || exit 1

CMD ["streamlit", "run", "app.py", "--server.port=8501", "--server.address=0.0.0.0"]
```

### web/requirements.txt

```
streamlit==1.30.0
requests==2.31.0
sseclient-py==1.8.0
```

---

## 6. Database Schema

### api/init_db.sql

```sql
-- Enable UUID extension
CREATE EXTENSION IF NOT EXISTS "pgcrypto";

-- Documents table: tracks uploaded PDFs
CREATE TABLE IF NOT EXISTS documents (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    filename VARCHAR(255) NOT NULL,           -- Stored filename (UUID-based)
    original_filename VARCHAR(255) NOT NULL,  -- User's original filename
    file_path VARCHAR(512) NOT NULL,          -- Full path in pdf_storage volume
    file_size_bytes BIGINT,
    page_count INTEGER,
    status VARCHAR(50) DEFAULT 'pending' 
        CHECK (status IN ('pending', 'processing', 'indexed', 'failed')),
    error_message TEXT,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    indexed_at TIMESTAMP WITH TIME ZONE
);

-- Chunks table: stores extracted text chunks with page references
CREATE TABLE IF NOT EXISTS chunks (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    document_id UUID NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
    chunk_index INTEGER NOT NULL,             -- Order within document
    text_content TEXT NOT NULL,               -- Full chunk text
    text_preview VARCHAR(200),                -- First 200 chars for UI display
    page_start INTEGER NOT NULL,              -- Starting page number
    page_end INTEGER NOT NULL,                -- Ending page number
    char_start INTEGER,                       -- Character offset in full document
    char_end INTEGER,
    token_count INTEGER,
    vector_id UUID,                           -- Reference to Qdrant point ID
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    
    UNIQUE(document_id, chunk_index)
);

-- Ingestion jobs queue (simple polling-based)
CREATE TABLE IF NOT EXISTS ingestion_jobs (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    document_id UUID NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
    status VARCHAR(50) DEFAULT 'pending'
        CHECK (status IN ('pending', 'processing', 'completed', 'failed')),
    attempts INTEGER DEFAULT 0,
    max_attempts INTEGER DEFAULT 3,
    error_message TEXT,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    started_at TIMESTAMP WITH TIME ZONE,
    completed_at TIMESTAMP WITH TIME ZONE,
    
    UNIQUE(document_id)  -- One job per document
);

-- Function to update updated_at timestamp
CREATE OR REPLACE FUNCTION update_updated_at_column()
RETURNS TRIGGER AS $$
BEGIN
    NEW.updated_at = CURRENT_TIMESTAMP;
    RETURN NEW;
END;
$$ language 'plpgsql';

-- Trigger for documents table
DROP TRIGGER IF EXISTS update_documents_updated_at ON documents;
CREATE TRIGGER update_documents_updated_at
    BEFORE UPDATE ON documents
    FOR EACH ROW
    EXECUTE FUNCTION update_updated_at_column();

-- Indexes for query performance
CREATE INDEX IF NOT EXISTS idx_documents_status ON documents(status);
CREATE INDEX IF NOT EXISTS idx_documents_created_at ON documents(created_at DESC);
CREATE INDEX IF NOT EXISTS idx_chunks_document_id ON chunks(document_id);
CREATE INDEX IF NOT EXISTS idx_chunks_vector_id ON chunks(vector_id);
CREATE INDEX IF NOT EXISTS idx_ingestion_jobs_status ON ingestion_jobs(status);
CREATE INDEX IF NOT EXISTS idx_ingestion_jobs_created_at ON ingestion_jobs(created_at);

-- Index for worker polling (pending jobs ordered by creation)
CREATE INDEX IF NOT EXISTS idx_ingestion_jobs_pending 
    ON ingestion_jobs(created_at) 
    WHERE status = 'pending';
```

---

## 7. Core Implementation Details

### 7.1 API Configuration (api/config.py)

```python
from pydantic_settings import BaseSettings
from functools import lru_cache

class Settings(BaseSettings):
    # Database
    database_url: str = "postgresql://veristack:veristack@postgres:5432/veristack"
    
    # Vector DB
    qdrant_host: str = "qdrant"
    qdrant_port: int = 6333
    qdrant_collection: str = "documents"
    
    # Embedding service
    embed_service_url: str = "http://embed:8080"
    embedding_dimension: int = 384
    
    # LLM service
    llm_service_url: str = "http://ollama:11434"
    llm_model: str = "qwen2.5:14b"
    llm_temperature: float = 0.7
    llm_context_length: int = 8192
    
    # PDF storage
    pdf_storage_path: str = "/data/pdfs"
    max_upload_size_mb: int = 100
    
    # Chunking
    chunk_size_tokens: int = 512
    chunk_overlap_tokens: int = 50
    
    # RAG
    retrieval_top_k: int = 20
    rerank_top_n: int = 5
    
    # Worker
    worker_poll_interval: int = 5
    worker_max_retries: int = 3
    
    # Logging
    log_level: str = "INFO"
    
    class Config:
        env_file = ".env"

@lru_cache()
def get_settings() -> Settings:
    return Settings()
```

### 7.2 Qdrant Collection Setup

Initialize on API startup in `main.py`:

```python
from qdrant_client import QdrantClient
from qdrant_client.models import Distance, VectorParams

async def init_qdrant():
    client = QdrantClient(host=settings.qdrant_host, port=settings.qdrant_port)
    
    collections = client.get_collections().collections
    collection_names = [c.name for c in collections]
    
    if settings.qdrant_collection not in collection_names:
        client.create_collection(
            collection_name=settings.qdrant_collection,
            vectors_config=VectorParams(
                size=settings.embedding_dimension,  # 384 for bge-small
                distance=Distance.COSINE
            ),
            # Optional: enable payload indexing for filtering
            # optimizers_config=OptimizersConfigDiff(indexing_threshold=0),
        )
        logger.info(f"Created Qdrant collection: {settings.qdrant_collection}")
```

**Vector Payload Schema** (stored with each point in Qdrant):

```python
{
    "document_id": "uuid-string",
    "chunk_id": "uuid-string",
    "chunk_index": 0,
    "document_filename": "paper.pdf",
    "page_start": 1,
    "page_end": 2,
    "text_preview": "First 200 characters..."
}
```

### 7.3 Worker Implementation (api/ingestion/worker.py)

```python
import asyncio
import signal
from datetime import datetime
from config import get_settings
from models.db_session import get_db
from ingestion.processor import process_document

settings = get_settings()

class IngestionWorker:
    def __init__(self):
        self.running = True
        self.current_job = None
        
    def handle_shutdown(self, signum, frame):
        """Graceful shutdown on SIGTERM/SIGINT"""
        logger.info("Shutdown signal received, finishing current job...")
        self.running = False
        
    async def poll_and_process(self):
        """Main worker loop"""
        signal.signal(signal.SIGTERM, self.handle_shutdown)
        signal.signal(signal.SIGINT, self.handle_shutdown)
        
        logger.info("Worker started, polling for jobs...")
        
        while self.running:
            try:
                job = await self.claim_next_job()
                
                if job:
                    self.current_job = job
                    await self.process_job(job)
                    self.current_job = None
                else:
                    # No jobs available, wait before polling again
                    await asyncio.sleep(settings.worker_poll_interval)
                    
            except Exception as e:
                logger.error(f"Worker error: {e}")
                await asyncio.sleep(settings.worker_poll_interval)
                
        logger.info("Worker shutdown complete")
        
    async def claim_next_job(self):
        """
        Atomically claim the next pending job.
        Uses SELECT FOR UPDATE SKIP LOCKED for safe concurrent access.
        """
        async with get_db() as db:
            result = await db.execute("""
                UPDATE ingestion_jobs 
                SET status = 'processing', 
                    started_at = NOW(),
                    attempts = attempts + 1
                WHERE id = (
                    SELECT id FROM ingestion_jobs 
                    WHERE status = 'pending' 
                      AND attempts < max_attempts
                    ORDER BY created_at 
                    FOR UPDATE SKIP LOCKED 
                    LIMIT 1
                )
                RETURNING id, document_id
            """)
            return result.fetchone()
            
    async def process_job(self, job):
        """Process a single ingestion job with error handling"""
        try:
            logger.info(f"Processing document {job.document_id}")
            
            await process_document(job.document_id)
            
            # Mark job completed
            async with get_db() as db:
                await db.execute("""
                    UPDATE ingestion_jobs 
                    SET status = 'completed', completed_at = NOW()
                    WHERE id = :job_id
                """, {"job_id": job.id})
                
                await db.execute("""
                    UPDATE documents 
                    SET status = 'indexed', indexed_at = NOW()
                    WHERE id = :doc_id
                """, {"doc_id": job.document_id})
                
            logger.info(f"Document {job.document_id} indexed successfully")
            
        except Exception as e:
            logger.error(f"Failed to process document {job.document_id}: {e}")
            
            async with get_db() as db:
                # Check if max retries exceeded
                result = await db.execute("""
                    SELECT attempts, max_attempts FROM ingestion_jobs 
                    WHERE id = :job_id
                """, {"job_id": job.id})
                row = result.fetchone()
                
                if row.attempts >= row.max_attempts:
                    # Mark as permanently failed
                    await db.execute("""
                        UPDATE ingestion_jobs 
                        SET status = 'failed', error_message = :error
                        WHERE id = :job_id
                    """, {"job_id": job.id, "error": str(e)})
                    
                    await db.execute("""
                        UPDATE documents 
                        SET status = 'failed', error_message = :error
                        WHERE id = :doc_id
                    """, {"doc_id": job.document_id, "error": str(e)})
                else:
                    # Reset to pending for retry
                    await db.execute("""
                        UPDATE ingestion_jobs 
                        SET status = 'pending', error_message = :error
                        WHERE id = :job_id
                    """, {"job_id": job.id, "error": str(e)})

if __name__ == "__main__":
    worker = IngestionWorker()
    asyncio.run(worker.poll_and_process())
```

### 7.4 PDF Extraction (api/ingestion/pdf_extractor.py)

```python
from pathlib import Path
from typing import List, Tuple
from docling.document_converter import DocumentConverter
import fitz  # PyMuPDF as fallback

class PDFExtractor:
    def __init__(self):
        self.converter = DocumentConverter()
        
    def extract(self, pdf_path: str) -> List[Tuple[int, str]]:
        """
        Extract text from PDF with page numbers.
        Returns: List of (page_number, text) tuples (1-indexed)
        """
        try:
            return self._extract_with_docling(pdf_path)
        except Exception as e:
            logger.warning(f"Docling failed, falling back to PyMuPDF: {e}")
            return self._extract_with_pymupdf(pdf_path)
            
    def _extract_with_docling(self, pdf_path: str) -> List[Tuple[int, str]]:
        """Use Docling for structured extraction (better for academic PDFs)"""
        result = self.converter.convert(pdf_path)
        doc = result.document
        
        pages = []
        current_page = 1
        current_text = []
        
        for item in doc.iterate_items():
            # Docling provides page info in metadata
            page_num = item.prov[0].page if item.prov else current_page
            
            if page_num != current_page:
                # Save previous page
                if current_text:
                    pages.append((current_page, "\n".join(current_text)))
                current_text = []
                current_page = page_num
                
            current_text.append(item.text)
            
        # Don't forget last page
        if current_text:
            pages.append((current_page, "\n".join(current_text)))
            
        return pages
        
    def _extract_with_pymupdf(self, pdf_path: str) -> List[Tuple[int, str]]:
        """Fallback extraction with PyMuPDF"""
        doc = fitz.open(pdf_path)
        pages = []
        
        for page_num in range(len(doc)):
            page = doc[page_num]
            text = page.get_text("text")
            if text.strip():
                pages.append((page_num + 1, text))  # 1-indexed
                
        doc.close()
        return pages
        
    def get_page_count(self, pdf_path: str) -> int:
        """Get total page count without full extraction"""
        doc = fitz.open(pdf_path)
        count = len(doc)
        doc.close()
        return count
```

### 7.5 Chunking (api/ingestion/chunker.py)

```python
import tiktoken
from typing import List
from dataclasses import dataclass

@dataclass
class Chunk:
    text: str
    page_start: int
    page_end: int
    chunk_index: int
    token_count: int
    char_start: int
    char_end: int

class TextChunker:
    def __init__(
        self, 
        chunk_size: int = 512,      # tokens
        overlap: int = 50,           # tokens
        min_chunk_size: int = 100    # tokens
    ):
        self.chunk_size = chunk_size
        self.overlap = overlap
        self.min_chunk_size = min_chunk_size
        self.tokenizer = tiktoken.get_encoding("cl100k_base")
        
    def chunk_document(
        self, 
        pages: List[Tuple[int, str]]
    ) -> List[Chunk]:
        """
        Chunk document while tracking page boundaries.
        
        Args:
            pages: List of (page_number, text) tuples
            
        Returns:
            List of Chunk objects with page provenance
        """
        chunks = []
        
        # Build full text with page markers
        full_text = ""
        page_boundaries = []  # (char_offset, page_number)
        
        for page_num, text in pages:
            page_boundaries.append((len(full_text), page_num))
            full_text += text + "\n\n"
            
        # Tokenize full text
        tokens = self.tokenizer.encode(full_text)
        
        # Sliding window chunking
        chunk_index = 0
        start_token = 0
        
        while start_token < len(tokens):
            end_token = min(start_token + self.chunk_size, len(tokens))
            
            # Try to end at sentence boundary
            chunk_tokens = tokens[start_token:end_token]
            chunk_text = self.tokenizer.decode(chunk_tokens)
            
            # Find last sentence boundary (., !, ?)
            last_sentence_end = max(
                chunk_text.rfind('. '),
                chunk_text.rfind('.\n'),
                chunk_text.rfind('? '),
                chunk_text.rfind('! ')
            )
            
            if last_sentence_end > len(chunk_text) * 0.5:
                # Trim to sentence boundary
                chunk_text = chunk_text[:last_sentence_end + 1]
                chunk_tokens = self.tokenizer.encode(chunk_text)
                
            # Skip if too small (unless it's the last chunk)
            if len(chunk_tokens) < self.min_chunk_size and end_token < len(tokens):
                start_token = end_token - self.overlap
                continue
                
            # Calculate character offsets
            char_start = len(self.tokenizer.decode(tokens[:start_token]))
            char_end = char_start + len(chunk_text)
            
            # Determine page range for this chunk
            page_start = self._get_page_at_offset(page_boundaries, char_start)
            page_end = self._get_page_at_offset(page_boundaries, char_end - 1)
            
            chunks.append(Chunk(
                text=chunk_text.strip(),
                page_start=page_start,
                page_end=page_end,
                chunk_index=chunk_index,
                token_count=len(chunk_tokens),
                char_start=char_start,
                char_end=char_end
            ))
            
            chunk_index += 1
            start_token = start_token + len(chunk_tokens) - self.overlap
            
        return chunks
        
    def _get_page_at_offset(
        self, 
        boundaries: List[Tuple[int, int]], 
        char_offset: int
    ) -> int:
        """Find which page contains a given character offset"""
        page = boundaries[0][1]
        for offset, page_num in boundaries:
            if offset > char_offset:
                break
            page = page_num
        return page
```

### 7.6 Embedding Service (embed/server.py)

```python
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel
from sentence_transformers import SentenceTransformer, CrossEncoder
import numpy as np
from typing import List
import os
import logging

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

app = FastAPI(title="Embedding Service")

# Configuration
EMBEDDING_MODEL = os.getenv("EMBEDDING_MODEL", "BAAI/bge-small-en-v1.5")
RERANKER_MODEL = os.getenv("RERANKER_MODEL", "BAAI/bge-reranker-base")
MAX_BATCH_SIZE = 32

# Global model instances (loaded once at startup)
embedder: SentenceTransformer = None
reranker: CrossEncoder = None

class EmbedRequest(BaseModel):
    texts: List[str]
    
class EmbedResponse(BaseModel):
    embeddings: List[List[float]]
    dimension: int
    
class RerankRequest(BaseModel):
    query: str
    passages: List[str]
    
class RerankResponse(BaseModel):
    scores: List[float]

@app.on_event("startup")
async def load_models():
    """Load models into memory at startup"""
    global embedder, reranker
    
    logger.info(f"Loading embedding model: {EMBEDDING_MODEL}")
    embedder = SentenceTransformer(EMBEDDING_MODEL)
    logger.info(f"Embedding dimension: {embedder.get_sentence_embedding_dimension()}")
    
    logger.info(f"Loading reranker model: {RERANKER_MODEL}")
    reranker = CrossEncoder(RERANKER_MODEL)
    
    logger.info("Models loaded successfully")

@app.get("/health")
async def health():
    if embedder is None or reranker is None:
        raise HTTPException(status_code=503, detail="Models not loaded")
    return {"status": "ok", "embedding_model": EMBEDDING_MODEL, "reranker_model": RERANKER_MODEL}

@app.post("/embed", response_model=EmbedResponse)
async def embed(request: EmbedRequest):
    """Generate embeddings for a list of texts"""
    if not request.texts:
        raise HTTPException(status_code=400, detail="No texts provided")
        
    if len(request.texts) > MAX_BATCH_SIZE:
        raise HTTPException(
            status_code=400, 
            detail=f"Batch size exceeds maximum ({MAX_BATCH_SIZE})"
        )
    
    try:
        # Generate embeddings (returns numpy array)
        embeddings = embedder.encode(
            request.texts,
            normalize_embeddings=True,  # L2 normalize for cosine similarity
            show_progress_bar=False
        )
        
        return EmbedResponse(
            embeddings=embeddings.tolist(),
            dimension=embeddings.shape[1]
        )
    except Exception as e:
        logger.error(f"Embedding error: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/rerank", response_model=RerankResponse)
async def rerank(request: RerankRequest):
    """Rerank passages by relevance to query"""
    if not request.passages:
        raise HTTPException(status_code=400, detail="No passages provided")
        
    try:
        # Create query-passage pairs for cross-encoder
        pairs = [[request.query, passage] for passage in request.passages]
        
        # Get relevance scores
        scores = reranker.predict(pairs, show_progress_bar=False)
        
        # Convert to Python floats
        if isinstance(scores, np.ndarray):
            scores = scores.tolist()
            
        return RerankResponse(scores=scores)
    except Exception as e:
        logger.error(f"Reranking error: {e}")
        raise HTTPException(status_code=500, detail=str(e))
```

### 7.7 RAG Retrieval (api/rag/retriever.py)

```python
from qdrant_client import QdrantClient
from typing import List
import httpx
from config import get_settings
from dataclasses import dataclass

settings = get_settings()

@dataclass
class RetrievedChunk:
    document_id: str
    chunk_id: str
    document_filename: str
    page_start: int
    page_end: int
    text: str
    text_preview: str
    score: float

class Retriever:
    def __init__(self):
        self.qdrant = QdrantClient(
            host=settings.qdrant_host, 
            port=settings.qdrant_port
        )
        self.embed_url = settings.embed_service_url
        
    async def retrieve(
        self, 
        query: str, 
        top_k: int = 20, 
        top_n: int = 5
    ) -> List[RetrievedChunk]:
        """
        Full retrieval pipeline:
        1. Embed query
        2. Vector search for top_k candidates
        3. Rerank to get top_n results
        """
        # Step 1: Embed query
        async with httpx.AsyncClient() as client:
            resp = await client.post(
                f"{self.embed_url}/embed",
                json={"texts": [query]},
                timeout=30.0
            )
            resp.raise_for_status()
            query_embedding = resp.json()["embeddings"][0]
            
        # Step 2: Vector search
        search_results = self.qdrant.search(
            collection_name=settings.qdrant_collection,
            query_vector=query_embedding,
            limit=top_k,
            with_payload=True
        )
        
        if not search_results:
            return []
            
        # Step 3: Rerank candidates
        candidates = []
        passages = []
        
        for result in search_results:
            payload = result.payload
            candidates.append({
                "document_id": payload["document_id"],
                "chunk_id": payload["chunk_id"],
                "document_filename": payload["document_filename"],
                "page_start": payload["page_start"],
                "page_end": payload["page_end"],
                "text": payload["text"],
                "text_preview": payload["text_preview"],
                "vector_score": result.score
            })
            passages.append(payload["text"])
            
        # Call reranker
        async with httpx.AsyncClient() as client:
            resp = await client.post(
                f"{self.embed_url}/rerank",
                json={"query": query, "passages": passages},
                timeout=30.0
            )
            resp.raise_for_status()
            rerank_scores = resp.json()["scores"]
            
        # Combine scores and sort
        for i, candidate in enumerate(candidates):
            candidate["rerank_score"] = rerank_scores[i]
            
        # Sort by rerank score descending
        candidates.sort(key=lambda x: x["rerank_score"], reverse=True)
        
        # Return top_n
        return [
            RetrievedChunk(
                document_id=c["document_id"],
                chunk_id=c["chunk_id"],
                document_filename=c["document_filename"],
                page_start=c["page_start"],
                page_end=c["page_end"],
                text=c["text"],
                text_preview=c["text_preview"],
                score=c["rerank_score"]
            )
            for c in candidates[:top_n]
        ]
```

### 7.8 LLM Client with Streaming (api/rag/llm_client.py)

```python
import httpx
from typing import AsyncGenerator, List
from config import get_settings
from rag.retriever import RetrievedChunk

settings = get_settings()

SYSTEM_PROMPT = """You are a helpful assistant that answers questions based on the provided document context. 

Guidelines:
- Always base your answers on the provided context
- Cite page numbers when referencing specific information (e.g., "According to page 5...")
- If the context doesn't contain enough information to answer, say so clearly
- Be concise but thorough"""

class LLMClient:
    def __init__(self):
        self.base_url = settings.llm_service_url
        self.model = settings.llm_model
        self.temperature = settings.llm_temperature
        
    def build_prompt(
        self, 
        query: str, 
        chunks: List[RetrievedChunk],
        conversation_history: List[dict] = None
    ) -> str:
        """Build the full prompt with context and history"""
        
        # Format retrieved chunks
        context_parts = []
        for i, chunk in enumerate(chunks, 1):
            pages = f"Page {chunk.page_start}" if chunk.page_start == chunk.page_end else f"Pages {chunk.page_start}-{chunk.page_end}"
            context_parts.append(
                f"[Source {i}: {chunk.document_filename}, {pages}]\n{chunk.text}"
            )
        context = "\n\n---\n\n".join(context_parts)
        
        # Format conversation history
        history_text = ""
        if conversation_history:
            history_parts = []
            for msg in conversation_history[-6:]:  # Last 3 turns
                role = "User" if msg["role"] == "user" else "Assistant"
                history_parts.append(f"{role}: {msg['content']}")
            history_text = "\n\nPrevious conversation:\n" + "\n".join(history_parts)
        
        return f"""{SYSTEM_PROMPT}

Document context:
{context}
{history_text}

User question: {query}

Answer:"""

    async def generate_stream(
        self, 
        prompt: str
    ) -> AsyncGenerator[str, None]:
        """Stream response tokens from Ollama"""
        
        async with httpx.AsyncClient() as client:
            async with client.stream(
                "POST",
                f"{self.base_url}/api/generate",
                json={
                    "model": self.model,
                    "prompt": prompt,
                    "stream": True,
                    "options": {
                        "temperature": self.temperature,
                        "num_ctx": settings.llm_context_length
                    }
                },
                timeout=120.0
            ) as response:
                response.raise_for_status()
                async for line in response.aiter_lines():
                    if line:
                        import json
                        data = json.loads(line)
                        if "response" in data:
                            yield data["response"]
                        if data.get("done", False):
                            break

    async def generate(self, prompt: str) -> str:
        """Non-streaming generation (for testing)"""
        async with httpx.AsyncClient() as client:
            resp = await client.post(
                f"{self.base_url}/api/generate",
                json={
                    "model": self.model,
                    "prompt": prompt,
                    "stream": False,
                    "options": {
                        "temperature": self.temperature,
                        "num_ctx": settings.llm_context_length
                    }
                },
                timeout=120.0
            )
            resp.raise_for_status()
            return resp.json()["response"]
```

### 7.9 API Endpoints (api/main.py)

```python
from fastapi import FastAPI, UploadFile, File, HTTPException, Depends
from fastapi.responses import StreamingResponse
from contextlib import asynccontextmanager
import uuid
import os
import logging
from pathlib import Path

from config import get_settings
from models.db_session import get_db, init_db
from models.schemas import (
    DocumentResponse, DocumentListResponse, 
    ChatRequest, ChatResponse, SourceChunk
)
from rag.retriever import Retriever
from rag.llm_client import LLMClient

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

settings = get_settings()

@asynccontextmanager
async def lifespan(app: FastAPI):
    """Startup and shutdown events"""
    # Startup
    logger.info("Initializing database...")
    await init_db()
    
    logger.info("Initializing Qdrant collection...")
    await init_qdrant()
    
    # Ensure PDF storage directory exists
    Path(settings.pdf_storage_path).mkdir(parents=True, exist_ok=True)
    
    logger.info("API ready")
    yield
    # Shutdown
    logger.info("Shutting down...")

app = FastAPI(
    title="VeriStack API",
    description="Self-hosted RAG API for document Q&A",
    version="1.0.0",
    lifespan=lifespan
)

retriever = Retriever()
llm_client = LLMClient()

# Health check
@app.get("/health")
async def health():
    return {"status": "ok"}

# Document endpoints
@app.get("/api/documents", response_model=DocumentListResponse)
async def list_documents(db=Depends(get_db)):
    """List all documents"""
    result = await db.execute("""
        SELECT id, filename, original_filename, status, page_count, 
               created_at, indexed_at
        FROM documents ORDER BY created_at DESC
    """)
    rows = result.fetchall()
    
    return DocumentListResponse(
        documents=[DocumentResponse(**dict(row)) for row in rows],
        total=len(rows)
    )

@app.post("/api/documents", response_model=DocumentResponse)
async def upload_document(
    file: UploadFile = File(...),
    db=Depends(get_db)
):
    """Upload a PDF document for indexing"""
    
    # Validate file type
    if not file.filename.lower().endswith('.pdf'):
        raise HTTPException(status_code=400, detail="Only PDF files are supported")
        
    # Validate file size
    contents = await file.read()
    size_mb = len(contents) / (1024 * 1024)
    if size_mb > settings.max_upload_size_mb:
        raise HTTPException(
            status_code=400, 
            detail=f"File too large. Maximum size is {settings.max_upload_size_mb}MB"
        )
    
    # Generate unique filename
    doc_id = uuid.uuid4()
    stored_filename = f"{doc_id}.pdf"
    file_path = os.path.join(settings.pdf_storage_path, stored_filename)
    
    # Save file
    with open(file_path, "wb") as f:
        f.write(contents)
        
    # Create document record
    await db.execute("""
        INSERT INTO documents (id, filename, original_filename, file_path, file_size_bytes, status)
        VALUES (:id, :filename, :original_filename, :file_path, :file_size, 'pending')
    """, {
        "id": str(doc_id),
        "filename": stored_filename,
        "original_filename": file.filename,
        "file_path": file_path,
        "file_size": len(contents)
    })
    
    # Create ingestion job
    await db.execute("""
        INSERT INTO ingestion_jobs (document_id, status)
        VALUES (:doc_id, 'pending')
    """, {"doc_id": str(doc_id)})
    
    await db.commit()
    
    logger.info(f"Document uploaded: {file.filename} -> {stored_filename}")
    
    # Fetch and return created document
    result = await db.execute("""
        SELECT id, filename, original_filename, status, page_count, created_at, indexed_at
        FROM documents WHERE id = :id
    """, {"id": str(doc_id)})
    
    return DocumentResponse(**dict(result.fetchone()))

@app.delete("/api/documents/{document_id}")
async def delete_document(document_id: str, db=Depends(get_db)):
    """Delete a document and all its chunks"""
    
    # Get document
    result = await db.execute(
        "SELECT file_path FROM documents WHERE id = :id",
        {"id": document_id}
    )
    row = result.fetchone()
    
    if not row:
        raise HTTPException(status_code=404, detail="Document not found")
        
    # Delete from Qdrant
    from qdrant_client import QdrantClient
    qdrant = QdrantClient(host=settings.qdrant_host, port=settings.qdrant_port)
    qdrant.delete(
        collection_name=settings.qdrant_collection,
        points_selector={"filter": {"must": [{"key": "document_id", "match": {"value": document_id}}]}}
    )
    
    # Delete from database (cascades to chunks and jobs)
    await db.execute("DELETE FROM documents WHERE id = :id", {"id": document_id})
    await db.commit()
    
    # Delete file
    if os.path.exists(row.file_path):
        os.remove(row.file_path)
        
    return {"status": "deleted", "id": document_id}

# Chat endpoints
@app.post("/api/chat", response_model=ChatResponse)
async def chat(request: ChatRequest):
    """Non-streaming chat endpoint"""
    
    # Retrieve relevant chunks
    chunks = await retriever.retrieve(
        request.message,
        top_k=settings.retrieval_top_k,
        top_n=settings.rerank_top_n
    )
    
    if not chunks:
        return ChatResponse(
            response="I couldn't find any relevant information in the uploaded documents to answer your question.",
            sources=[]
        )
    
    # Build prompt and generate
    prompt = llm_client.build_prompt(
        request.message,
        chunks,
        request.conversation_history
    )
    
    response_text = await llm_client.generate(prompt)
    
    # Format sources
    sources = [
        SourceChunk(
            document_id=c.document_id,
            document_name=c.document_filename,
            page_start=c.page_start,
            page_end=c.page_end,
            text_preview=c.text_preview,
            relevance_score=c.score
        )
        for c in chunks
    ]
    
    return ChatResponse(response=response_text, sources=sources)

@app.post("/api/chat/stream")
async def chat_stream(request: ChatRequest):
    """Streaming chat endpoint using Server-Sent Events"""
    
    # Retrieve relevant chunks
    chunks = await retriever.retrieve(
        request.message,
        top_k=settings.retrieval_top_k,
        top_n=settings.rerank_top_n
    )
    
    async def generate():
        if not chunks:
            yield f"data: {json.dumps({'type': 'token', 'content': 'I could not find any relevant information in the uploaded documents.'})}\n\n"
            yield f"data: {json.dumps({'type': 'done', 'sources': []})}\n\n"
            return
            
        # Build prompt
        prompt = llm_client.build_prompt(
            request.message,
            chunks,
            request.conversation_history
        )
        
        # Stream tokens
        async for token in llm_client.generate_stream(prompt):
            yield f"data: {json.dumps({'type': 'token', 'content': token})}\n\n"
            
        # Send sources at the end
        sources = [
            {
                "document_id": str(c.document_id),
                "document_name": c.document_filename,
                "page_start": c.page_start,
                "page_end": c.page_end,
                "text_preview": c.text_preview,
                "relevance_score": c.score
            }
            for c in chunks
        ]
        yield f"data: {json.dumps({'type': 'done', 'sources': sources})}\n\n"
    
    return StreamingResponse(
        generate(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive"
        }
    )
```

---

## 8. Web UI (Streamlit)

### web/app.py

```python
import streamlit as st
import requests
import sseclient
import json
from typing import List

API_URL = os.getenv("API_URL", "http://localhost:8000")

st.set_page_config(
    page_title="VeriStack - Document Q&A",
    page_icon="📚",
    layout="wide"
)

# Initialize session state
if "messages" not in st.session_state:
    st.session_state.messages = []
if "documents" not in st.session_state:
    st.session_state.documents = []

# Sidebar - Document Management
with st.sidebar:
    st.header("📁 Documents")
    
    # Upload section
    uploaded_file = st.file_uploader("Upload PDF", type=["pdf"])
    if uploaded_file:
        with st.spinner("Uploading..."):
            files = {"file": (uploaded_file.name, uploaded_file.getvalue(), "application/pdf")}
            response = requests.post(f"{API_URL}/api/documents", files=files)
            if response.status_code == 200:
                st.success(f"Uploaded: {uploaded_file.name}")
                st.rerun()
            else:
                st.error(f"Upload failed: {response.text}")
    
    st.divider()
    
    # Document list
    if st.button("🔄 Refresh"):
        st.rerun()
        
    try:
        response = requests.get(f"{API_URL}/api/documents")
        if response.status_code == 200:
            docs = response.json()["documents"]
            for doc in docs:
                col1, col2 = st.columns([3, 1])
                with col1:
                    status_icon = {
                        "indexed": "✅",
                        "processing": "⏳",
                        "pending": "🕐",
                        "failed": "❌"
                    }.get(doc["status"], "❓")
                    st.text(f"{status_icon} {doc['original_filename'][:25]}")
                with col2:
                    if st.button("🗑️", key=f"del_{doc['id']}"):
                        requests.delete(f"{API_URL}/api/documents/{doc['id']}")
                        st.rerun()
    except Exception as e:
        st.error(f"Could not load documents: {e}")

# Main chat area
st.title("📚 VeriStack Document Q&A")

# Display chat history
for message in st.session_state.messages:
    with st.chat_message(message["role"]):
        st.markdown(message["content"])
        if message.get("sources"):
            with st.expander("📄 Sources"):
                for src in message["sources"]:
                    pages = f"p.{src['page_start']}" if src['page_start'] == src['page_end'] else f"pp.{src['page_start']}-{src['page_end']}"
                    st.markdown(f"**{src['document_name']}** ({pages})")
                    st.caption(src['text_preview'][:200] + "...")

# Chat input
if prompt := st.chat_input("Ask a question about your documents..."):
    # Add user message
    st.session_state.messages.append({"role": "user", "content": prompt})
    with st.chat_message("user"):
        st.markdown(prompt)
    
    # Get assistant response
    with st.chat_message("assistant"):
        message_placeholder = st.empty()
        sources_placeholder = st.empty()
        
        full_response = ""
        sources = []
        
        try:
            # Prepare conversation history
            history = [
                {"role": m["role"], "content": m["content"]} 
                for m in st.session_state.messages[:-1]  # Exclude current message
            ]
            
            # Stream response
            response = requests.post(
                f"{API_URL}/api/chat/stream",
                json={"message": prompt, "conversation_history": history},
                stream=True,
                headers={"Accept": "text/event-stream"}
            )
            
            client = sseclient.SSEClient(response)
            for event in client.events():
                data = json.loads(event.data)
                if data["type"] == "token":
                    full_response += data["content"]
                    message_placeholder.markdown(full_response + "▌")
                elif data["type"] == "done":
                    sources = data.get("sources", [])
                    
            message_placeholder.markdown(full_response)
            
            # Show sources
            if sources:
                with sources_placeholder.expander("📄 Sources"):
                    for src in sources:
                        pages = f"p.{src['page_start']}" if src['page_start'] == src['page_end'] else f"pp.{src['page_start']}-{src['page_end']}"
                        st.markdown(f"**{src['document_name']}** ({pages})")
                        st.caption(src['text_preview'][:200] + "...")
                        
        except Exception as e:
            full_response = f"Error: {str(e)}"
            message_placeholder.error(full_response)
            
    # Save assistant message
    st.session_state.messages.append({
        "role": "assistant",
        "content": full_response,
        "sources": sources
    })
```

---

## 9. Setup and Operations

### setup.sh (First-time Setup)

```bash
#!/bin/bash
set -e

echo "=== VeriStack Setup ==="

# Check Docker
if ! command -v docker &> /dev/null; then
    echo "Error: Docker is not installed"
    exit 1
fi

# Create .env if not exists
if [ ! -f .env ]; then
    echo "Creating .env from .env.example..."
    cp .env.example .env
    echo "Please review .env and update any settings as needed"
fi

# Create required directories
mkdir -p data/pdfs

# Build and start services
echo "Building containers..."
docker compose build

echo "Starting infrastructure services..."
docker compose up -d postgres qdrant

echo "Waiting for databases to be ready..."
sleep 10

# Pull LLM model
echo "Pulling LLM model (this may take a while)..."
docker compose up -d ollama
sleep 5
docker compose exec ollama ollama pull qwen2.5:14b

echo "Starting all services..."
docker compose up -d

echo ""
echo "=== Setup Complete ==="
echo "Web UI: http://localhost:8501"
echo "API:    http://localhost:8000"
echo "API Docs: http://localhost:8000/docs"
echo ""
echo "To view logs: docker compose logs -f"
echo "To stop: docker compose down"
```

### scripts/backup.sh

```bash
#!/bin/bash
set -e

BACKUP_DIR="${1:-./backups}"
TIMESTAMP=$(date +%Y%m%d_%H%M%S)
BACKUP_PATH="$BACKUP_DIR/veristack_backup_$TIMESTAMP"

echo "=== VeriStack Backup ==="
echo "Backup location: $BACKUP_PATH"

mkdir -p "$BACKUP_PATH"

# Stop services for consistent backup
echo "Stopping services..."
docker compose stop api worker web

# Backup PostgreSQL
echo "Backing up PostgreSQL..."
docker compose exec -T postgres pg_dump -U veristack veristack > "$BACKUP_PATH/postgres.sql"

# Backup Qdrant
echo "Backing up Qdrant..."
docker compose exec -T qdrant tar czf - /qdrant/storage > "$BACKUP_PATH/qdrant.tar.gz"

# Backup PDFs
echo "Backing up PDF storage..."
docker run --rm -v veristack_pdf_storage:/data -v "$(pwd)/$BACKUP_PATH":/backup \
    alpine tar czf /backup/pdfs.tar.gz -C /data .

# Restart services
echo "Restarting services..."
docker compose start api worker web

# Create manifest
echo "Creating backup manifest..."
cat > "$BACKUP_PATH/manifest.json" << EOF
{
    "timestamp": "$TIMESTAMP",
    "components": ["postgres", "qdrant", "pdfs"],
    "docker_compose_version": "$(docker compose version --short)"
}
EOF

echo ""
echo "=== Backup Complete ==="
echo "Location: $BACKUP_PATH"
du -sh "$BACKUP_PATH"
```

### scripts/restore.sh

```bash
#!/bin/bash
set -e

BACKUP_PATH="${1}"

if [ -z "$BACKUP_PATH" ]; then
    echo "Usage: ./restore.sh <backup_path>"
    exit 1
fi

if [ ! -d "$BACKUP_PATH" ]; then
    echo "Error: Backup directory not found: $BACKUP_PATH"
    exit 1
fi

echo "=== VeriStack Restore ==="
echo "Restoring from: $BACKUP_PATH"
echo "WARNING: This will overwrite existing data!"
read -p "Continue? (y/N) " -n 1 -r
echo
if [[ ! $REPLY =~ ^[Yy]$ ]]; then
    exit 1
fi

# Stop all services
echo "Stopping all services..."
docker compose down

# Start only databases
echo "Starting databases..."
docker compose up -d postgres qdrant
sleep 10

# Restore PostgreSQL
echo "Restoring PostgreSQL..."
docker compose exec -T postgres psql -U veristack -c "DROP SCHEMA public CASCADE; CREATE SCHEMA public;"
docker compose exec -T postgres psql -U veristack veristack < "$BACKUP_PATH/postgres.sql"

# Restore Qdrant
echo "Restoring Qdrant..."
docker compose exec -T qdrant rm -rf /qdrant/storage/*
docker compose exec -T qdrant tar xzf - -C / < "$BACKUP_PATH/qdrant.tar.gz"

# Restore PDFs
echo "Restoring PDF storage..."
docker run --rm -v veristack_pdf_storage:/data -v "$(pwd)/$BACKUP_PATH":/backup \
    alpine sh -c "rm -rf /data/* && tar xzf /backup/pdfs.tar.gz -C /data"

# Restart all services
echo "Restarting all services..."
docker compose up -d

echo ""
echo "=== Restore Complete ==="
```

---

## 10. LLM Model Selection

### Recommended Models (by VRAM/RAM)

| VRAM/RAM Available | Model | Command |

|-------------------|-------|---------|

| 8GB | `qwen2.5:7b` | `ollama pull qwen2.5:7b` |

| 12GB | `qwen2.5:14b` (Q4) | `ollama pull qwen2.5:14b` |

| 16GB+ | `qwen2.5:14b` (Q8) | `ollama pull qwen2.5:14b-q8_0` |

| 24GB+ | `llama3.1:70b` (Q4) | `ollama pull llama3.1:70b` |

**Default**: `qwen2.5:14b` - Good balance of quality and resource usage.

To change the model, update `LLM_MODEL` in `.env` and run:

```bash
docker compose exec ollama ollama pull <model_name>
docker compose restart api
```

---

## 11. Verification Checklist

After setup, verify each component:

| Component | How to Verify |

|-----------|---------------|

| PostgreSQL | `docker compose exec postgres psql -U veristack -c "\dt"` - should show tables |

| Qdrant | `curl http://localhost:6333/collections` - should return JSON |

| Embedding | `curl http://localhost:8080/health` - should return `{"status": "ok"}` |

| Ollama | `curl http://localhost:11434/api/tags` - should list models |

| API | `curl http://localhost:8000/health` - should return `{"status": "ok"}` |

| Web UI | Open http://localhost:8501 in browser |

| Worker | `docker compose logs worker` - should show "polling for jobs" |

### End-to-End Test

1. Open http://localhost:8501
2. Upload a PDF document
3. Wait for status to change to "indexed" (refresh sidebar)
4. Ask a question about the document content
5. Verify response includes source citations

---

## 12. Troubleshooting

| Issue | Cause | Solution |

|-------|-------|----------|

| Embedding service slow to start | Model download | Wait 1-2 min on first start; models are cached after |

| "Connection refused" errors | Services not ready | Check health endpoints; increase `depends_on` wait time |

| Out of memory | Model too large | Use smaller model or add swap space |

| PDF extraction fails | Corrupted PDF or unsupported format | Check worker logs; try PyMuPDF fallback |

| Qdrant search returns empty | Collection not initialized | Restart API to trigger collection creation |

| Worker not processing | Job stuck in "processing" | Manually reset: `UPDATE ingestion_jobs SET status='pending' WHERE status='processing'` |

| LLM responses slow | CPU inference | Use GPU if available; or use smaller quantized model |

### Useful Commands

```bash
# View all logs
docker compose logs -f

# View specific service logs
docker compose logs -f api worker

# Restart a service
docker compose restart api

# Enter container shell
docker compose exec api bash

# Reset everything (WARNING: deletes data)
docker compose down -v
```

---

## 13. Implementation Todos
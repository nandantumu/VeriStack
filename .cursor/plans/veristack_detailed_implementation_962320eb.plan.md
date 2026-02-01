---
name: VeriStack Detailed Implementation
overview: A comprehensive implementation plan for a self-hosted RAG stack with Docker Compose, covering all services from PDF ingestion to chat with a 14B LLM, with detailed API contracts, database schemas, and configuration.
todos: []
---

# VeriStack: Detailed Implementation Plan

## 1. Architecture Overview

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

## 2. Docker Compose Configuration

### Services Definition

**[docker-compose.yml](docker-compose.yml)** - Complete service definitions:

```yaml
services:
  # Frontend - Streamlit UI
  web:
    build: ./web
    ports:
      - "8501:8501"
    environment:
      - API_URL=http://api:8000
    depends_on:
      api:
        condition: service_healthy
    networks:
      - veristack

  # Backend API
  api:
    build: ./api
    ports:
      - "8000:8000"
    environment:
      - DATABASE_URL=postgresql://veristack:veristack@postgres:5432/veristack
      - QDRANT_HOST=qdrant
      - QDRANT_PORT=6333
      - EMBED_SERVICE_URL=http://embed:8080
      - LLM_SERVICE_URL=http://ollama:11434
      - PDF_STORAGE_PATH=/data/pdfs
    volumes:
      - pdf_storage:/data/pdfs
    depends_on:
      postgres:
        condition: service_healthy
      qdrant:
        condition: service_healthy
      embed:
        condition: service_healthy
    healthcheck:
      test: ["CMD", "curl", "-f", "http://localhost:8000/health"]
      interval: 10s
      timeout: 5s
      retries: 5
    networks:
      - veristack

  # Ingestion Worker
  worker:
    build: ./api
    command: python -m ingestion.worker
    environment:
      - DATABASE_URL=postgresql://veristack:veristack@postgres:5432/veristack
      - QDRANT_HOST=qdrant
      - QDRANT_PORT=6333
      - EMBED_SERVICE_URL=http://embed:8080
      - PDF_STORAGE_PATH=/data/pdfs
    volumes:
      - pdf_storage:/data/pdfs
    depends_on:
      postgres:
        condition: service_healthy
      qdrant:
        condition: service_healthy
      embed:
        condition: service_healthy
    networks:
      - veristack

  # Embedding + Reranker Service
  embed:
    build: ./embed
    ports:
      - "8080:8080"
    environment:
      - EMBEDDING_MODEL=BAAI/bge-small-en-v1.5
      - RERANKER_MODEL=BAAI/bge-reranker-base
    healthcheck:
      test: ["CMD", "curl", "-f", "http://localhost:8080/health"]
      interval: 10s
      timeout: 5s
      retries: 5
    networks:
      - veristack
    # For GPU support, uncomment:
    # deploy:
    #   resources:
    #     reservations:
    #       devices:
    #         - driver: nvidia
    #           count: 1
    #           capabilities: [gpu]

  # PostgreSQL - Metadata Storage
  postgres:
    image: postgres:16-alpine
    environment:
      - POSTGRES_USER=veristack
      - POSTGRES_PASSWORD=veristack
      - POSTGRES_DB=veristack
    volumes:
      - postgres_data:/var/lib/postgresql/data
      - ./api/init_db.sql:/docker-entrypoint-initdb.d/init.sql
    healthcheck:
      test: ["CMD-SHELL", "pg_isready -U veristack"]
      interval: 5s
      timeout: 5s
      retries: 5
    networks:
      - veristack

  # Qdrant - Vector Database
  qdrant:
    image: qdrant/qdrant:v1.7.4
    ports:
      - "6333:6333"
    volumes:
      - qdrant_data:/qdrant/storage
    healthcheck:
      test: ["CMD", "curl", "-f", "http://localhost:6333/readiness"]
      interval: 5s
      timeout: 5s
      retries: 5
    networks:
      - veristack

  # Ollama - LLM Server
  ollama:
    image: ollama/ollama:latest
    ports:
      - "11434:11434"
    volumes:
      - ollama_models:/root/.ollama
    networks:
      - veristack
    # For GPU support, uncomment:
    # deploy:
    #   resources:
    #     reservations:
    #       devices:
    #         - driver: nvidia
    #           count: 1
    #           capabilities: [gpu]

volumes:
  pdf_storage:
  postgres_data:
  qdrant_data:
  ollama_models:

networks:
  veristack:
    driver: bridge
```

---

## 3. Database Schema

**[api/init_db.sql](api/init_db.sql)** - PostgreSQL initialization:

```sql
-- Documents table: tracks uploaded PDFs
CREATE TABLE documents (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    filename VARCHAR(255) NOT NULL,
    original_filename VARCHAR(255) NOT NULL,
    file_path VARCHAR(512) NOT NULL,
    file_size_bytes BIGINT,
    page_count INTEGER,
    status VARCHAR(50) DEFAULT 'pending',  -- pending, processing, indexed, failed
    error_message TEXT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    indexed_at TIMESTAMP
);

-- Chunks table: stores extracted text chunks with page references
CREATE TABLE chunks (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    document_id UUID REFERENCES documents(id) ON DELETE CASCADE,
    chunk_index INTEGER NOT NULL,
    text_content TEXT NOT NULL,
    text_preview VARCHAR(200),  -- First 200 chars for display
    page_start INTEGER NOT NULL,
    page_end INTEGER NOT NULL,
    char_start INTEGER,
    char_end INTEGER,
    token_count INTEGER,
    vector_id VARCHAR(100),  -- Reference to Qdrant point ID
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- Ingestion jobs queue (simple polling-based)
CREATE TABLE ingestion_jobs (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    document_id UUID REFERENCES documents(id) ON DELETE CASCADE,
    status VARCHAR(50) DEFAULT 'pending',  -- pending, processing, completed, failed
    attempts INTEGER DEFAULT 0,
    max_attempts INTEGER DEFAULT 3,
    error_message TEXT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    started_at TIMESTAMP,
    completed_at TIMESTAMP
);

-- Indexes for performance
CREATE INDEX idx_documents_status ON documents(status);
CREATE INDEX idx_chunks_document_id ON chunks(document_id);
CREATE INDEX idx_ingestion_jobs_status ON ingestion_jobs(status);
CREATE INDEX idx_ingestion_jobs_document_id ON ingestion_jobs(document_id);
```

---

## 4. Backend API Service

### Directory Structure

```
api/
├── Dockerfile
├── requirements.txt
├── main.py                 # FastAPI app entry point
├── config.py               # Environment configuration
├── init_db.sql             # Database schema
├── models/
│   ├── __init__.py
│   ├── database.py         # SQLAlchemy models
│   ├── schemas.py          # Pydantic request/response schemas
│   └── db_session.py       # Database session management
├── ingestion/
│   ├── __init__.py
│   ├── pdf_extractor.py    # Docling/PyMuPDF text extraction
│   ├── chunker.py          # Text chunking with page tracking
│   ├── processor.py        # Orchestrates extraction → chunk → embed → store
│   └── worker.py           # Background worker process
└── rag/
    ├── __init__.py
    ├── retriever.py        # Vector search + reranking
    └── llm_client.py       # Ollama API client
```

### API Endpoints

**[api/main.py](api/main.py)** - FastAPI routes:

| Endpoint | Method | Description |

|----------|--------|-------------|

| `/health` | GET | Health check for container orchestration |

| `/api/documents` | GET | List all documents with status |

| `/api/documents` | POST | Upload a new PDF document |

| `/api/documents/{id}` | GET | Get document details and chunks |

| `/api/documents/{id}` | DELETE | Delete document and its chunks |

| `/api/chat` | POST | Send message, get RAG response |

| `/api/chat/stream` | POST | Streaming chat response (SSE) |

### Request/Response Schemas

**[api/models/schemas.py](api/models/schemas.py)**:

```python
# Document schemas
class DocumentCreate(BaseModel):
    # File uploaded via multipart/form-data

class DocumentResponse(BaseModel):
    id: UUID
    filename: str
    original_filename: str
    status: str  # pending, processing, indexed, failed
    page_count: Optional[int]
    created_at: datetime
    indexed_at: Optional[datetime]

class DocumentListResponse(BaseModel):
    documents: List[DocumentResponse]
    total: int

# Chat schemas
class ChatMessage(BaseModel):
    role: str  # user, assistant
    content: str

class ChatRequest(BaseModel):
    message: str
    conversation_history: Optional[List[ChatMessage]] = []
    top_k: int = 20  # Candidates for reranking
    top_n: int = 5   # Final chunks after reranking

class SourceChunk(BaseModel):
    document_id: UUID
    document_name: str
    page_start: int
    page_end: int
    text_preview: str
    relevance_score: float

class ChatResponse(BaseModel):
    response: str
    sources: List[SourceChunk]
```

---

## 5. Embedding Service

### Directory Structure

```
embed/
├── Dockerfile
├── requirements.txt
└── server.py               # FastAPI embedding/reranking service
```

### API Contract

**[embed/server.py](embed/server.py)**:

| Endpoint | Method | Request | Response |

|----------|--------|---------|----------|

| `/health` | GET | - | `{"status": "ok"}` |

| `/embed` | POST | `{"texts": ["...", "..."]}` | `{"embeddings": [[0.1, ...], ...], "dimension": 384}` |

| `/rerank` | POST | `{"query": "...", "passages": ["...", "..."]}` | `{"scores": [0.95, 0.82, ...]}` |

### Implementation Details

- **Embedding Model**: `BAAI/bge-small-en-v1.5` (384 dimensions, good quality/speed tradeoff)
- **Reranker Model**: `BAAI/bge-reranker-base` (cross-encoder for relevance scoring)
- **Batch Processing**: Process up to 32 texts per batch for efficiency
- **Normalization**: L2 normalize embeddings for cosine similarity in Qdrant

---

## 6. PDF Ingestion Pipeline

### Data Flow

```mermaid
sequenceDiagram
    participant U as User
    participant API as Backend API
    participant DB as PostgreSQL
    participant W as Worker
    participant D as Docling
    participant E as Embed Service
    participant Q as Qdrant

    U->>API: Upload PDF
    API->>DB: Create document record (status=pending)
    API->>DB: Create ingestion job
    API-->>U: Return document ID
    
    W->>DB: Poll for pending jobs
    W->>DB: Update job status=processing
    W->>D: Extract text with page mapping
    D-->>W: Text + page boundaries
    W->>W: Chunk text (512 tokens, 50 overlap)
    W->>E: POST /embed with chunk texts
    E-->>W: Embeddings (384-dim vectors)
    W->>Q: Upsert vectors with metadata
    W->>DB: Insert chunk records
    W->>DB: Update document status=indexed
    W->>DB: Update job status=completed
```

### Chunking Strategy

**[api/ingestion/chunker.py](api/ingestion/chunker.py)**:

- **Chunk Size**: 512 tokens (roughly 2000 characters)
- **Overlap**: 50 tokens (10% overlap) to preserve context at boundaries
- **Page Tracking**: Each chunk stores `page_start` and `page_end`
- **Sentence Boundaries**: Prefer splitting at sentence endings when possible
- **Minimum Size**: Don't create chunks smaller than 100 tokens

### PDF Extraction

**[api/ingestion/pdf_extractor.py](api/ingestion/pdf_extractor.py)**:

- **Primary**: Docling for structured extraction (tables, headers, layout)
- **Fallback**: PyMuPDF (fitz) for simpler documents
- **Output Format**: List of `(page_number, text_content)` tuples

---

## 7. RAG Chat Pipeline

### Query Flow

```mermaid
sequenceDiagram
    participant U as User
    participant API as Backend API
    participant E as Embed Service
    participant Q as Qdrant
    participant L as Ollama LLM

    U->>API: POST /api/chat {message, history}
    API->>E: POST /embed {texts: [query]}
    E-->>API: Query embedding
    API->>Q: Search top_k=20 similar vectors
    Q-->>API: 20 candidate chunks
    API->>E: POST /rerank {query, passages}
    E-->>API: Relevance scores
    API->>API: Select top_n=5 chunks
    API->>API: Build prompt with context
    API->>L: POST /api/generate (streaming)
    L-->>API: Token stream
    API-->>U: SSE stream + sources
```

### Prompt Template

**[api/rag/llm_client.py](api/rag/llm_client.py)**:

```

System: You are a helpful assistant that answers questions based on the provided document context.

Always cite page numbers when referencing information from the documents.

If the context doesn't contain relevant information, say so clearly.

Context from documents:

---

[Document: {filename}]

[Pages {page_start}-{page_end}]

{chunk_text}

---

(repeated for each retrieved chunk)

Previous conversation:

{conversation_history}

User: {user_message}
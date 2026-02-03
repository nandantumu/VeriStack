"""Main FastAPI application."""

import os
import uuid
import aiofiles
from fastapi import FastAPI, UploadFile, File, Depends, HTTPException
from fastapi.responses import StreamingResponse
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy.orm import Session
from qdrant_client import QdrantClient
from qdrant_client.models import Distance, VectorParams
from typing import List

from models.db_session import get_db
from models.database import Document, IngestionJob
from models.schemas import (
    DocumentResponse,
    ChatMessage,
    ChatResponse,
    HealthResponse
)
from rag.retriever import RAGRetriever
from rag.llm_client import OllamaClient
from rag.agentic_rag import AgenticRAGAgent

app = FastAPI(title="VeriStack API", version="1.0.0")

# CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # In production, restrict this
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Configuration
PDF_STORAGE_PATH = os.getenv("PDF_STORAGE_PATH", "/data/pdfs")

# Build QDRANT_URL from QDRANT_HOST and QDRANT_PORT (from docker-compose)
QDRANT_HOST = os.getenv("QDRANT_HOST", "localhost")
QDRANT_PORT = os.getenv("QDRANT_PORT", "6333")
QDRANT_URL = os.getenv("QDRANT_URL", f"http://{QDRANT_HOST}:{QDRANT_PORT}")

# Use environment variables from docker-compose.yml
EMBED_URL = os.getenv("EMBED_SERVICE_URL", os.getenv("EMBED_URL", "http://localhost:8080"))
OLLAMA_URL = os.getenv("LLM_SERVICE_URL", os.getenv("OLLAMA_URL", "http://localhost:11434"))
LLM_MODEL = os.getenv("LLM_MODEL", "qwen2.5:14b")
COLLECTION_NAME = os.getenv("QDRANT_COLLECTION", os.getenv("QDRANT_COLLECTION_NAME", "documents"))

# Initialize clients
qdrant_client = QdrantClient(url=QDRANT_URL)
retriever = RAGRetriever(qdrant_client, EMBED_URL, COLLECTION_NAME)
llm_client = OllamaClient(OLLAMA_URL, LLM_MODEL)
agentic_rag = AgenticRAGAgent(retriever, llm_client, max_iterations=3, max_retrieval_per_step=5)


def ensure_collection_exists():
    """Ensure Qdrant collection exists with correct configuration."""
    try:
        collections = qdrant_client.get_collections().collections
        collection_names = [c.name for c in collections]
        
        if COLLECTION_NAME not in collection_names:
            # Create collection (dimension 384 for bge-small-en-v1.5)
            embedding_dim = int(os.getenv("EMBEDDING_DIMENSION", "384"))
            qdrant_client.create_collection(
                collection_name=COLLECTION_NAME,
                vectors_config=VectorParams(size=embedding_dim, distance=Distance.COSINE)
            )
            print(f"Created Qdrant collection '{COLLECTION_NAME}' with dimension {embedding_dim}")
        else:
            print(f"Qdrant collection '{COLLECTION_NAME}' already exists")
    except Exception as e:
        print(f"Warning: Could not ensure collection exists: {e}")


# Ensure collection exists on startup
ensure_collection_exists()


@app.get("/health", response_model=HealthResponse)
async def health(db: Session = Depends(get_db)):
    """Health check endpoint."""
    services = {
        "database": "unknown",
        "qdrant": "unknown",
        "embed": "unknown",
        "ollama": "unknown"
    }
    
    # Check database
    try:
        db.execute("SELECT 1")
        services["database"] = "healthy"
    except Exception:
        services["database"] = "unhealthy"
    
    # Check Qdrant
    try:
        qdrant_client.get_collections()
        services["qdrant"] = "healthy"
    except Exception:
        services["qdrant"] = "unhealthy"
    
    # Check embed service
    try:
        import httpx
        async with httpx.AsyncClient() as client:
            response = await client.get(f"{EMBED_URL}/health", timeout=5.0)
            if response.status_code == 200:
                services["embed"] = "healthy"
    except Exception:
        services["embed"] = "unhealthy"
    
    # Check Ollama
    try:
        import httpx
        async with httpx.AsyncClient() as client:
            response = await client.get(f"{OLLAMA_URL}/api/tags", timeout=5.0)
            if response.status_code == 200:
                services["ollama"] = "healthy"
    except Exception:
        services["ollama"] = "unhealthy"
    
    all_healthy = all(v == "healthy" for v in services.values())
    
    return HealthResponse(
        status="healthy" if all_healthy else "degraded",
        services=services
    )


@app.post("/upload", response_model=DocumentResponse)
async def upload_file(
    file: UploadFile = File(...),
    db: Session = Depends(get_db)
):
    """Upload a PDF file for indexing."""
    if not file.filename.endswith('.pdf'):
        raise HTTPException(status_code=400, detail="Only PDF files are supported")
    
    # Generate unique file ID
    file_id = str(uuid.uuid4())
    file_path = f"{file_id}.pdf"
    full_path = os.path.join(PDF_STORAGE_PATH, file_path)
    
    # Ensure directory exists
    os.makedirs(PDF_STORAGE_PATH, exist_ok=True)

    # Save file
    try:
        async with aiofiles.open(full_path, 'wb') as f:
            content = await file.read()
            await f.write(content)
    except OSError as e:
        raise HTTPException(status_code=500, detail=f"Failed to save file: {e}")

    file_size = len(content)

    # Create document record
    document = Document(
        filename=file.filename,
        file_path=file_path,
        file_size=file_size,
        status="pending"
    )
    db.add(document)
    db.flush()
    
    # Create ingestion job
    job = IngestionJob(document_id=document.id, status="pending")
    db.add(job)
    db.commit()
    db.refresh(document)
    
    return DocumentResponse.from_orm(document)


@app.get("/documents", response_model=List[DocumentResponse])
async def list_documents(db: Session = Depends(get_db)):
    """List all documents."""
    documents = db.query(Document).order_by(Document.created_at.desc()).all()
    return [DocumentResponse.from_orm(doc) for doc in documents]


@app.post("/chat")
async def chat(message: ChatMessage):
    """Chat endpoint with RAG."""
    query = message.message
    
    if not query:
        raise HTTPException(status_code=400, detail="Message cannot be empty")
    
    # Retrieve relevant chunks
    try:
        retrieved_chunks = await retriever.retrieve(query, top_k=20, rerank_top_n=5)
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Retrieval error: {str(e)}")
    
    # Build context from retrieved chunks
    context_parts = []
    sources = []
    
    for chunk in retrieved_chunks:
        page_info = f"pages {chunk['page_start']}-{chunk['page_end']}"
        context_parts.append(f"[From {chunk['filename']}, {page_info}]: {chunk['text']}")
        sources.append({
            "filename": chunk["filename"],
            "page_start": chunk["page_start"],
            "page_end": chunk["page_end"]
        })
    
    context = "\n\n".join(context_parts) if context_parts else "No relevant documents found."
    
    # Build system prompt
    system_prompt = """You are a helpful assistant that answers questions based on the provided document context.
Use the information from the documents to answer the user's question. If the information is not in the provided context, say so.
When referencing information, mention which document and pages it came from."""
    
    # Build user message with context
    user_message = f"""Context from documents:
{context}

User question: {query}

Please provide a helpful answer based on the context above."""
    
    # Stream response from LLM
    async def generate():
        full_response = ""
        async for chunk in llm_client.stream_chat(
            messages=[{"role": "user", "content": user_message}],
            system_prompt=system_prompt
        ):
            full_response += chunk
            yield chunk
        
        # Note: In a real implementation, you might want to store the conversation
        # For now, we just stream the response
    
    return StreamingResponse(
        generate(),
        media_type="text/plain"
    )


@app.post("/chat/stream")
async def chat_stream(message: ChatMessage):
    """Chat endpoint with streaming response and sources."""
    query = message.message
    
    if not query:
        raise HTTPException(status_code=400, detail="Message cannot be empty")
    
    # Retrieve relevant chunks
    try:
        retrieved_chunks = await retriever.retrieve(query, top_k=20, rerank_top_n=5)
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Retrieval error: {str(e)}")
    
    # Build context from retrieved chunks
    context_parts = []
    sources = []
    
    for chunk in retrieved_chunks:
        page_info = f"pages {chunk['page_start']}-{chunk['page_end']}"
        context_parts.append(f"[From {chunk['filename']}, {page_info}]: {chunk['text']}")
        sources.append({
            "filename": chunk["filename"],
            "page_start": chunk["page_start"],
            "page_end": chunk["page_end"]
        })
    
    context = "\n\n".join(context_parts) if context_parts else "No relevant documents found."
    
    # Build system prompt
    system_prompt = """You are a helpful assistant that answers questions based on the provided document context.
Use the information from the documents to answer the user's question. If the information is not in the provided context, say so.
When referencing information, mention which document and pages it came from."""
    
    # Build user message with context
    user_message = f"""Context from documents:
{context}

User question: {query}

Please provide a helpful answer based on the context above."""
    
    # Stream response from LLM
    async def generate():
        # Send sources as JSON first (in a simple format)
        import json
        sources_json = json.dumps({"sources": sources}) + "\n"
        yield sources_json
        
        # Stream the response and thinking
        async for content_type, content in llm_client.stream_chat(
            messages=[{"role": "user", "content": user_message}],
            system_prompt=system_prompt
        ):
            if content_type == "thinking":
                # Send thinking as JSON
                thinking_json = json.dumps({"type": "thinking", "content": content}) + "\n"
                yield thinking_json
            elif content_type == "response":
                # Send response content
                yield content
    
    return StreamingResponse(
        generate(),
        media_type="text/plain"
    )


@app.post("/chat/agentic")
async def chat_agentic(message: ChatMessage):
    """Agentic RAG chat endpoint with query planning and iterative retrieval."""
    query = message.message
    
    if not query:
        raise HTTPException(status_code=400, detail="Message cannot be empty")
    
    # Stream agentic RAG response
    async def generate():
        import json
        sources = []
        
        async for event_type, data in agentic_rag.process_query(query):
            if event_type == "planning":
                # Send planning status
                if isinstance(data, dict) and "status" in data:
                    planning_json = json.dumps({"type": "planning", "status": data["status"]}) + "\n"
                    yield planning_json
                else:
                    # Send full planning result
                    planning_json = json.dumps({"type": "planning", "data": data}) + "\n"
                    yield planning_json
            
            elif event_type == "retrieval":
                # Send retrieval status
                if isinstance(data, dict) and "status" in data:
                    retrieval_json = json.dumps({
                        "type": "retrieval",
                        "status": data.get("status"),
                        "query": data.get("query"),
                        "iteration": data.get("iteration")
                    }) + "\n"
                    yield retrieval_json
                elif isinstance(data, dict) and "chunks" in data:
                    # Send retrieved chunks info
                    chunks_info = {
                        "type": "retrieval",
                        "chunks_count": len(data.get("chunks", [])),
                        "query": data.get("query"),
                        "iteration": data.get("iteration")
                    }
                    retrieval_json = json.dumps(chunks_info) + "\n"
                    yield retrieval_json
            
            elif event_type == "decision":
                # Send decision
                decision_json = json.dumps({"type": "decision", "data": data}) + "\n"
                yield decision_json
            
            elif event_type == "thinking":
                # Send thinking
                thinking_json = json.dumps({"type": "thinking", "content": data}) + "\n"
                yield thinking_json
            
            elif event_type == "synthesis":
                # Send synthesis content (streaming)
                if isinstance(data, dict) and "status" in data:
                    synthesis_json = json.dumps({"type": "synthesis", "status": data["status"]}) + "\n"
                    yield synthesis_json
                else:
                    # Stream response content
                    yield data
            
            elif event_type == "sources":
                # Store sources to send at the end
                if isinstance(data, dict) and "sources" in data:
                    sources = data["sources"]
        
        # Send sources at the end
        if sources:
            sources_json = json.dumps({"type": "sources", "sources": sources}) + "\n"
            yield sources_json
    
    return StreamingResponse(
        generate(),
        media_type="text/plain"
    )


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)

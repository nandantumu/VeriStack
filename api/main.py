"""Main FastAPI application."""

import os
import uuid
import aiofiles
from fastapi import FastAPI, UploadFile, File, Depends, HTTPException
from fastapi.responses import StreamingResponse
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy.orm import Session
from qdrant_client import QdrantClient
from qdrant_client.models import Distance, VectorParams, PointIdsList
from typing import List, Optional

from models.db_session import get_db
from models.database import Document, IngestionJob
from models.schemas import (
    DocumentResponse,
    ChatMessage,
    ChatResponse,
    HealthResponse,
    DocumentUpdate,
    TagUpdate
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
            # Resolve dimension from embed service so it matches actual model output
            embedding_dim = _resolve_embedding_dimension()
            if embedding_dim is not None:
                qdrant_client.create_collection(
                    collection_name=COLLECTION_NAME,
                    vectors_config=VectorParams(size=embedding_dim, distance=Distance.COSINE)
                )
                print(f"Created Qdrant collection '{COLLECTION_NAME}' with dimension {embedding_dim}")
            else:
                print(f"Qdrant collection '{COLLECTION_NAME}' not created (embed service unreachable); will be created on first ingestion")
        else:
            print(f"Qdrant collection '{COLLECTION_NAME}' already exists")
    except Exception as e:
        print(f"Warning: Could not ensure collection exists: {e}")


def _resolve_embedding_dimension():
    """Get embedding dimension from embed service; fallback to EMBEDDING_DIMENSION env or None to skip creation."""
    try:
        import httpx
        with httpx.Client(timeout=15.0) as client:
            r = client.post(
                f"{EMBED_URL}/embed",
                json={"texts": ["dimension-probe"]},
            )
            if r.status_code == 200:
                dim = r.json().get("dimension")
                if isinstance(dim, int) and dim > 0:
                    return dim
    except Exception:
        pass
    fallback = os.getenv("EMBEDDING_DIMENSION")
    return int(fallback) if fallback else None


# Ensure collection exists on startup
ensure_collection_exists()


def update_qdrant_payload_for_document(document_id: uuid.UUID, document: Document, db: Session):
    """Update Qdrant payload for all chunks of a document when metadata changes."""
    try:
        # Get all chunks for this document
        from models.database import Chunk
        chunks = db.query(Chunk).filter(Chunk.document_id == document_id).all()
        
        if not chunks:
            return
        
        # Build updated payload
        updated_payload = {}
        if document.title:
            updated_payload["title"] = document.title
        if document.authors:
            updated_payload["authors"] = document.authors
        if document.venue:
            updated_payload["venue"] = document.venue
        if document.publication_month:
            updated_payload["publication_month"] = document.publication_month
        if document.publication_year:
            updated_payload["publication_year"] = document.publication_year
        if document.tags:
            updated_payload["tags"] = document.tags
        
        # Update filename if changed
        updated_payload["filename"] = document.filename
        
        # Update all points in Qdrant
        for chunk in chunks:
            # Get existing point to preserve other payload fields
            try:
                point = qdrant_client.retrieve(
                    collection_name=COLLECTION_NAME,
                    ids=[str(chunk.id)]
                )
                if point:
                    existing_payload = point[0].payload or {}
                    # Merge with updated payload
                    existing_payload.update(updated_payload)
                    # Update the point
                    qdrant_client.set_payload(
                        collection_name=COLLECTION_NAME,
                        payload=existing_payload,
                        points=[str(chunk.id)]
                    )
            except Exception as e:
                print(f"Warning: Could not update Qdrant point {chunk.id}: {e}")
    except Exception as e:
        print(f"Warning: Could not update Qdrant payloads: {e}")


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
async def list_documents(
    db: Session = Depends(get_db),
    tag: Optional[str] = None,
    venue: Optional[str] = None,
    year: Optional[int] = None,
    search: Optional[str] = None
):
    """List all documents with optional filtering."""
    query = db.query(Document)
    
    # Apply filters
    if tag:
        query = query.filter(Document.tags.contains([tag]))
    if venue:
        query = query.filter(Document.venue == venue)
    if year:
        query = query.filter(Document.publication_year == year)
    if search:
        # Search in title, filename, or authors
        search_term = f"%{search}%"
        query = query.filter(
            (Document.title.ilike(search_term)) |
            (Document.filename.ilike(search_term)) |
            (Document.venue.ilike(search_term))
        )
    
    documents = query.order_by(Document.created_at.desc()).all()
    return [DocumentResponse.from_orm(doc) for doc in documents]


@app.get("/documents/{document_id}", response_model=DocumentResponse)
async def get_document(document_id: uuid.UUID, db: Session = Depends(get_db)):
    """Get a specific document by ID."""
    document = db.query(Document).filter(Document.id == document_id).first()
    if not document:
        raise HTTPException(status_code=404, detail="Document not found")
    return DocumentResponse.from_orm(document)


@app.put("/documents/{document_id}", response_model=DocumentResponse)
async def update_document(
    document_id: uuid.UUID,
    update: DocumentUpdate,
    db: Session = Depends(get_db)
):
    """Update document metadata."""
    document = db.query(Document).filter(Document.id == document_id).first()
    if not document:
        raise HTTPException(status_code=404, detail="Document not found")
    
    # Update fields if provided
    if update.title is not None:
        document.title = update.title
    if update.authors is not None:
        document.authors = update.authors
    if update.venue is not None:
        document.venue = update.venue
    if update.publication_month is not None:
        document.publication_month = update.publication_month
    if update.publication_year is not None:
        document.publication_year = update.publication_year
    
    db.commit()
    db.refresh(document)
    
    # Update Qdrant payloads
    update_qdrant_payload_for_document(document_id, document, db)
    
    return DocumentResponse.from_orm(document)


@app.put("/documents/{document_id}/tags", response_model=DocumentResponse)
async def update_document_tags(
    document_id: uuid.UUID,
    tag_update: TagUpdate,
    db: Session = Depends(get_db)
):
    """Update document tags."""
    document = db.query(Document).filter(Document.id == document_id).first()
    if not document:
        raise HTTPException(status_code=404, detail="Document not found")
    
    document.tags = tag_update.tags
    db.commit()
    db.refresh(document)
    
    # Update Qdrant payloads
    update_qdrant_payload_for_document(document_id, document, db)
    
    return DocumentResponse.from_orm(document)


@app.post("/documents/{document_id}/tags/add", response_model=DocumentResponse)
async def add_document_tags(
    document_id: uuid.UUID,
    tag_update: TagUpdate,
    db: Session = Depends(get_db)
):
    """Add tags to a document (merges with existing tags)."""
    document = db.query(Document).filter(Document.id == document_id).first()
    if not document:
        raise HTTPException(status_code=404, detail="Document not found")
    
    current_tags = document.tags or []
    # Merge tags, removing duplicates
    new_tags = list(set(current_tags + tag_update.tags))
    document.tags = new_tags
    db.commit()
    db.refresh(document)
    
    # Update Qdrant payloads
    update_qdrant_payload_for_document(document_id, document, db)
    
    return DocumentResponse.from_orm(document)


@app.delete("/documents/{document_id}/tags/remove", response_model=DocumentResponse)
async def remove_document_tags(
    document_id: uuid.UUID,
    tag_update: TagUpdate,
    db: Session = Depends(get_db)
):
    """Remove tags from a document."""
    document = db.query(Document).filter(Document.id == document_id).first()
    if not document:
        raise HTTPException(status_code=404, detail="Document not found")
    
    current_tags = document.tags or []
    # Remove specified tags
    new_tags = [tag for tag in current_tags if tag not in tag_update.tags]
    document.tags = new_tags
    db.commit()
    db.refresh(document)
    
    # Update Qdrant payloads
    update_qdrant_payload_for_document(document_id, document, db)
    
    return DocumentResponse.from_orm(document)


@app.delete("/documents/{document_id}")
async def delete_document(document_id: uuid.UUID, db: Session = Depends(get_db)):
    """Delete a document and all its associated data."""
    document = db.query(Document).filter(Document.id == document_id).first()
    if not document:
        raise HTTPException(status_code=404, detail="Document not found")
    
    try:
        # Get all chunks for this document to delete from Qdrant
        from models.database import Chunk
        chunks = db.query(Chunk).filter(Chunk.document_id == document_id).all()
        
        # Delete all chunks from Qdrant
        if chunks:
            chunk_ids = [str(chunk.id) for chunk in chunks]
            try:
                qdrant_client.delete(
                    collection_name=COLLECTION_NAME,
                    points_selector=PointIdsList(points=chunk_ids)
                )
            except Exception as e:
                print(f"Warning: Could not delete chunks from Qdrant: {e}")
        
        # Delete the PDF file from storage
        pdf_path = os.path.join(PDF_STORAGE_PATH, document.file_path)
        if os.path.exists(pdf_path):
            try:
                os.remove(pdf_path)
            except Exception as e:
                print(f"Warning: Could not delete PDF file: {e}")
        
        # Delete the document from database (chunks and jobs will cascade)
        db.delete(document)
        db.commit()
        
        return {"success": True, "message": "Document deleted successfully"}
    except Exception as e:
        db.rollback()
        raise HTTPException(status_code=500, detail=f"Failed to delete document: {str(e)}")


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
When referencing information, mention which document and pages it came from. Please use markdown formatting for the answer."""
    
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
When referencing information, mention which document and pages it came from. Please use markdown formatting for the answer."""
    
    # Build user message with context
    user_message = f"""Context from documents:
{context}

User question: {query}

Please provide a helpful answer based on the context above."""
    
    # Stream response from LLM
    async def generate():
        import json
        # Send sources as JSON first (in a simple format)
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
            sources_json = json.dumps({"sources": sources}) + "\n"
            yield sources_json
    
    return StreamingResponse(
        generate(),
        media_type="text/plain"
    )


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)

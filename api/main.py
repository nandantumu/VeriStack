"""Main FastAPI application."""

import json
import logging
import os
import uuid
import aiofiles
from fastapi import FastAPI, UploadFile, File, Depends, HTTPException
from fastapi.responses import StreamingResponse
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy.orm import Session
from qdrant_client import QdrantClient
from typing import List, Optional

from models.db_session import get_db
from models.database import Document, IngestionJob
import uuid
from models.schemas import (
    DocumentResponse,
    ChatMessage,
    HealthResponse,
    DocumentUpdate,
    TagUpdate,
    ProgressResponse,
    ZoteroItemResponse,
    ZoteroImportRequest,
    ZoteroImportBatchRequest,
    ZoteroImportResponse,
)
from rag.retriever import RAGRetriever
from rag.llm_client import OllamaClient
from rag.agentic_rag import AgenticRAGAgent
from config import settings
from services.document_service import DocumentService
from services.chat_service import ChatService
from services.health_service import HealthService
from services.qdrant_service import QdrantService
from services.zotero_service import ZoteroService

# Configure logging
logging.basicConfig(
    level=logging.INFO, format="%(asctime)s - %(name)s - %(levelname)s - %(message)s"
)
logger = logging.getLogger(__name__)

app = FastAPI(title="VeriStack API", version="1.0.0")

# CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # In production, restrict this
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Initialize clients
qdrant_client = QdrantClient(url=settings.QDRANT_URL)
retriever = RAGRetriever(qdrant_client, settings.EMBED_URL, settings.QDRANT_COLLECTION)
llm_client = OllamaClient(settings.OLLAMA_URL, settings.LLM_MODEL)
agentic_rag = AgenticRAGAgent(
    retriever, llm_client, max_iterations=3, max_retrieval_per_step=5
)

# Initialize services
qdrant_service = QdrantService(qdrant_client)
document_service = DocumentService(qdrant_client, settings.QDRANT_COLLECTION)
chat_service = ChatService(retriever, llm_client)
health_service = HealthService(qdrant_client)

# Initialize Zotero service if configured
zotero_service = None
if settings.ZOTERO_API_KEY and settings.ZOTERO_LIBRARY_ID:
    try:
        zotero_service = ZoteroService(
            library_id=settings.ZOTERO_LIBRARY_ID,
            library_type=settings.ZOTERO_LIBRARY_TYPE,
            api_key=settings.ZOTERO_API_KEY,
            library_local=settings.ZOTERO_LIBRARY_LOCAL,
        )
        logger.info("Zotero service initialized successfully")
    except Exception as e:
        logger.warning(f"Failed to initialize Zotero service: {e}")
else:
    logger.info("Zotero service not configured (missing API key or library ID)")

# Ensure collection exists on startup
qdrant_service.ensure_collection_exists()


@app.get("/health", response_model=HealthResponse)
async def health(db: Session = Depends(get_db)):
    """Health check endpoint."""
    services = await health_service.check_all_services(db)
    all_healthy = all(v == "healthy" for v in services.values())

    return HealthResponse(
        status="healthy" if all_healthy else "degraded", services=services
    )


@app.post("/upload", response_model=DocumentResponse)
async def upload_file(file: UploadFile = File(...), db: Session = Depends(get_db)):
    """Upload a PDF file for indexing."""
    if not file.filename or not file.filename.endswith(".pdf"):
        raise HTTPException(status_code=400, detail="Only PDF files are supported")

    # Generate unique file ID
    file_id = str(uuid.uuid4())
    file_path = f"{file_id}.pdf"
    full_path = os.path.join(settings.PDF_STORAGE_PATH, file_path)

    # Ensure directory exists
    os.makedirs(settings.PDF_STORAGE_PATH, exist_ok=True)

    # Save file
    try:
        async with aiofiles.open(full_path, "wb") as f:
            content = await file.read()
            await f.write(content)
    except OSError as e:
        logger.error(f"Failed to save file: {e}")
        raise HTTPException(status_code=500, detail=f"Failed to save file: {e}")

    file_size = len(content)

    # Create document record
    document = Document(
        filename=file.filename,
        file_path=file_path,
        file_size=file_size,
        status="pending",
    )
    db.add(document)
    db.flush()

    # Create ingestion job
    job = IngestionJob(document_id=document.id, status="pending")
    db.add(job)
    db.commit()
    db.refresh(document)
    logger.info(
        "Document uploaded: %s (id=%s, job enqueued for worker)",
        document.filename,
        document.id,
    )
    return DocumentResponse.from_orm(document)


@app.get("/documents", response_model=List[DocumentResponse])
async def list_documents(
    db: Session = Depends(get_db),
    tag: Optional[str] = None,
    venue: Optional[str] = None,
    year: Optional[int] = None,
    search: Optional[str] = None,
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
        # Search in title, filename, or venue
        search_term = f"%{search}%"
        query = query.filter(
            (Document.title.ilike(search_term))
            | (Document.filename.ilike(search_term))
            | (Document.venue.ilike(search_term))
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


@app.get("/documents/{document_id}/progress", response_model=ProgressResponse)
async def get_document_progress(document_id: uuid.UUID, db: Session = Depends(get_db)):
    """Get processing progress for a document."""
    document = db.query(Document).filter(Document.id == document_id).first()
    if not document:
        raise HTTPException(status_code=404, detail="Document not found")

    # Get the latest job for this document
    job = (
        db.query(IngestionJob)
        .filter(IngestionJob.document_id == document_id)
        .order_by(IngestionJob.created_at.desc())
        .first()
    )

    if not job:
        # No job yet, return pending status
        return ProgressResponse(
            stage="pending", progress=0.0, message="Waiting to start processing"
        )

    # If job has progress data, return it
    if job.progress and isinstance(job.progress, dict):
        return ProgressResponse(
            stage=job.progress.get("stage", "pending"),
            progress=job.progress.get("progress", 0.0),
            current=job.progress.get("current"),
            total=job.progress.get("total"),
            message=job.progress.get("message"),
            error=job.error_message if job.status == "failed" else None,
        )

    # Fallback: derive from job status
    if job.status == "completed":
        return ProgressResponse(
            stage="completed", progress=1.0, message="Processing completed"
        )
    elif job.status == "failed":
        return ProgressResponse(
            stage="failed",
            progress=0.0,
            message="Processing failed",
            error=job.error_message,
        )
    elif job.status == "processing":
        return ProgressResponse(
            stage="processing", progress=0.5, message="Processing in progress"
        )
    else:
        return ProgressResponse(
            stage="pending", progress=0.0, message="Waiting to start processing"
        )


@app.put("/documents/{document_id}", response_model=DocumentResponse)
async def update_document(
    document_id: uuid.UUID, update: DocumentUpdate, db: Session = Depends(get_db)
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
    document_service.update_qdrant_payload_for_document(document_id, document, db)

    return DocumentResponse.from_orm(document)


@app.put("/documents/{document_id}/tags", response_model=DocumentResponse)
async def update_document_tags(
    document_id: uuid.UUID, tag_update: TagUpdate, db: Session = Depends(get_db)
):
    """Update document tags."""
    document = db.query(Document).filter(Document.id == document_id).first()
    if not document:
        raise HTTPException(status_code=404, detail="Document not found")

    document.tags = tag_update.tags
    db.commit()
    db.refresh(document)

    # Update Qdrant payloads
    document_service.update_qdrant_payload_for_document(document_id, document, db)

    return DocumentResponse.from_orm(document)


@app.post("/documents/{document_id}/tags/add", response_model=DocumentResponse)
async def add_document_tags(
    document_id: uuid.UUID, tag_update: TagUpdate, db: Session = Depends(get_db)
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
    document_service.update_qdrant_payload_for_document(document_id, document, db)

    return DocumentResponse.from_orm(document)


@app.delete("/documents/{document_id}/tags/remove", response_model=DocumentResponse)
async def remove_document_tags(
    document_id: uuid.UUID, tag_update: TagUpdate, db: Session = Depends(get_db)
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
    document_service.update_qdrant_payload_for_document(document_id, document, db)

    return DocumentResponse.from_orm(document)


@app.delete("/documents/{document_id}")
async def delete_document(document_id: uuid.UUID, db: Session = Depends(get_db)):
    """Delete a document and all its associated data."""
    document = db.query(Document).filter(Document.id == document_id).first()
    if not document:
        raise HTTPException(status_code=404, detail="Document not found")

    try:
        # Delete chunks from Qdrant
        document_service.delete_document_chunks_from_qdrant(document_id, db)

        # Delete the PDF file from storage
        document_service.delete_document_file(document.file_path)

        # Delete the document from database (chunks and jobs will cascade)
        db.delete(document)
        db.commit()

        return {"success": True, "message": "Document deleted successfully"}
    except Exception as e:
        db.rollback()
        logger.error(f"Failed to delete document {document_id}: {e}")
        raise HTTPException(
            status_code=500, detail=f"Failed to delete document: {str(e)}"
        )


# ===== Zotero Integration Endpoints =====


@app.get("/zotero/search", response_model=List[ZoteroItemResponse])
async def search_zotero_library(
    query: Optional[str] = None, limit: int = 50, db: Session = Depends(get_db)
):
    """Search Zotero library for items."""
    if not zotero_service:
        raise HTTPException(
            status_code=503,
            detail="Zotero service not configured. Please set ZOTERO_API_KEY and ZOTERO_LIBRARY_ID.",
        )

    try:
        if query:
            items = zotero_service.search_items(query, limit=limit)
        else:
            items = zotero_service.get_all_items(limit=limit)

        # Check which items already exist in VeriStack
        response_items = []
        for item in items:
            zotero_key = item.get("key")
            existing_doc = (
                db.query(Document).filter(Document.zotero_key == zotero_key).first()
            )

            # Check if item has PDF attachment
            has_pdf = zotero_service.has_pdf_attachment(zotero_key)

            response_items.append(
                ZoteroItemResponse(
                    key=item["key"],
                    version=item["version"],
                    title=item.get("title"),
                    authors=item.get("authors", []),
                    venue=item.get("venue"),
                    year=item.get("year"),
                    doi=item.get("doi"),
                    abstract=item.get("abstract"),
                    item_type=item.get("item_type"),
                    tags=item.get("tags", []),
                    has_pdf=has_pdf,
                    exists_in_veristack=existing_doc is not None,
                    veristack_document_id=existing_doc.id if existing_doc else None,
                )
            )

        return response_items
    except Exception as e:
        logger.error(f"Failed to search Zotero library: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/zotero/items/{item_key}", response_model=ZoteroItemResponse)
async def get_zotero_item(item_key: str, db: Session = Depends(get_db)):
    """Get a specific Zotero item by key."""
    if not zotero_service:
        raise HTTPException(
            status_code=503,
            detail="Zotero service not configured. Please set ZOTERO_API_KEY and ZOTERO_LIBRARY_ID.",
        )

    try:
        item = zotero_service.get_item(item_key)
        if not item:
            raise HTTPException(
                status_code=404, detail="Item not found in Zotero library"
            )

        # Check if exists in VeriStack
        existing_doc = (
            db.query(Document).filter(Document.zotero_key == item_key).first()
        )

        has_pdf = zotero_service.has_pdf_attachment(item_key)

        return ZoteroItemResponse(
            key=item["key"],
            version=item["version"],
            title=item.get("title"),
            authors=item.get("authors", []),
            venue=item.get("venue"),
            year=item.get("year"),
            doi=item.get("doi"),
            abstract=item.get("abstract"),
            item_type=item.get("item_type"),
            tags=item.get("tags", []),
            has_pdf=has_pdf,
            exists_in_veristack=existing_doc is not None,
            veristack_document_id=existing_doc.id if existing_doc else None,
        )
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to get Zotero item {item_key}: {e}")
        raise HTTPException(status_code=500, detail=str(e))


# Batch import must come BEFORE single import to avoid route matching issues
@app.post("/zotero/import/batch", response_model=List[ZoteroImportResponse])
async def import_zotero_items_batch(
    request: ZoteroImportBatchRequest, db: Session = Depends(get_db)
):
    """Import multiple Zotero items into VeriStack."""
    if not zotero_service:
        raise HTTPException(
            status_code=503,
            detail="Zotero service not configured. Please set ZOTERO_API_KEY and ZOTERO_LIBRARY_ID.",
        )

    results = []
    for item_key in request.item_keys:
        try:
            result = await import_zotero_item(
                item_key=item_key, update_if_exists=request.update_if_exists, db=db
            )
            results.append(result)
        except HTTPException as e:
            # Add error result for this item
            results.append(
                ZoteroImportResponse(
                    document_id=uuid.uuid4(),  # Dummy ID for failed import
                    item_key=item_key,
                    status="failed",
                    message=e.detail,
                )
            )
        except Exception as e:
            results.append(
                ZoteroImportResponse(
                    document_id=uuid.uuid4(),
                    item_key=item_key,
                    status="failed",
                    message=str(e),
                )
            )

    return results


@app.post("/zotero/import/{item_key}", response_model=ZoteroImportResponse)
async def import_zotero_item(
    item_key: str, update_if_exists: bool = False, db: Session = Depends(get_db)
):
    """Import a Zotero item into VeriStack."""
    if not zotero_service:
        raise HTTPException(
            status_code=503,
            detail="Zotero service not configured. Please set ZOTERO_API_KEY and ZOTERO_LIBRARY_ID.",
        )

    try:
        # Check if already exists
        existing_doc = (
            db.query(Document).filter(Document.zotero_key == item_key).first()
        )

        if existing_doc and not update_if_exists:
            return ZoteroImportResponse(
                document_id=existing_doc.id,
                item_key=item_key,
                status="already_exists",
                message="Document already exists in VeriStack. Set update_if_exists=true to update metadata.",
            )

        # Get item metadata
        item = zotero_service.get_item(item_key)
        if not item:
            raise HTTPException(
                status_code=404, detail="Item not found in Zotero library"
            )

        # Download PDF
        pdf_content = zotero_service.download_pdf(item_key)
        if not pdf_content:
            raise HTTPException(
                status_code=404, detail="No PDF attachment found for this item"
            )

        if existing_doc and update_if_exists:
            # Update existing document metadata
            existing_doc.title = item.get("title")
            existing_doc.authors = item.get("authors", [])
            existing_doc.venue = item.get("venue")
            existing_doc.publication_year = item.get("year")
            existing_doc.doi = item.get("doi")
            existing_doc.abstract = item.get("abstract")
            existing_doc.item_type = item.get("item_type")
            existing_doc.tags = item.get("tags", [])
            existing_doc.zotero_version = item.get("version")
            db.commit()

            # Update Qdrant payload
            document_service.update_qdrant_payload_for_document(
                existing_doc.id, existing_doc, db
            )

            return ZoteroImportResponse(
                document_id=existing_doc.id,
                item_key=item_key,
                status="updated",
                message="Document metadata updated from Zotero",
            )

        # Create new document
        file_id = str(uuid.uuid4())
        file_path = f"{file_id}.pdf"
        full_path = os.path.join(settings.PDF_STORAGE_PATH, file_path)

        # Ensure directory exists
        os.makedirs(settings.PDF_STORAGE_PATH, exist_ok=True)

        # Save PDF file
        with open(full_path, "wb") as f:
            f.write(pdf_content)

        file_size = len(pdf_content)

        # Create document record with Zotero metadata
        filename = f"{item.get('title', 'untitled')[:100]}.pdf"
        document = Document(
            filename=filename,
            file_path=file_path,
            file_size=file_size,
            status="pending",
            title=item.get("title"),
            authors=item.get("authors", []),
            venue=item.get("venue"),
            publication_year=item.get("year"),
            doi=item.get("doi"),
            abstract=item.get("abstract"),
            item_type=item.get("item_type"),
            tags=item.get("tags", []),
            zotero_key=item_key,
            zotero_library_id=settings.ZOTERO_LIBRARY_ID,
            zotero_version=item.get("version"),
        )
        db.add(document)
        db.flush()

        # Create ingestion job
        job = IngestionJob(document_id=document.id, status="pending")
        db.add(job)
        db.commit()
        db.refresh(document)

        logger.info(f"Zotero item imported: {item_key} -> document {document.id}")

        return ZoteroImportResponse(
            document_id=document.id,
            item_key=item_key,
            status="imported",
            message="Document imported successfully and queued for processing",
        )

    except HTTPException:
        raise
    except Exception as e:
        db.rollback()
        logger.error(f"Failed to import Zotero item {item_key}: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/chat")
async def chat(message: ChatMessage):
    """Chat endpoint with RAG."""
    if not message.message:
        raise HTTPException(status_code=400, detail="Message cannot be empty")

    try:
        return StreamingResponse(
            chat_service.stream_simple_chat(message.message), media_type="text/plain"
        )
    except Exception as e:
        logger.error(f"Chat error: {e}")
        raise HTTPException(status_code=500, detail=f"Retrieval error: {str(e)}")


@app.post("/chat/stream")
async def chat_stream(message: ChatMessage):
    """Chat endpoint with streaming response and sources."""
    if not message.message:
        raise HTTPException(status_code=400, detail="Message cannot be empty")

    try:
        return StreamingResponse(
            chat_service.stream_chat_with_sources(
                message.message, conversation_history=message.conversation_history
            ),
            media_type="text/plain",
        )
    except Exception as e:
        logger.error(f"Chat stream error: {e}")
        raise HTTPException(status_code=500, detail=f"Retrieval error: {str(e)}")


@app.post("/chat/agentic")
async def chat_agentic(message: ChatMessage):
    """Agentic RAG chat endpoint with query planning and iterative retrieval."""
    if not message.message:
        raise HTTPException(status_code=400, detail="Message cannot be empty")

    async def generate():
        sources = []
        last_yielded_was_text = (
            False  # Track if last yield was plain text (synthesis content)
        )

        try:
            async for event_type, data in agentic_rag.process_query(
                message.message, conversation_history=message.conversation_history
            ):
                if event_type == "planning":
                    if isinstance(data, dict) and "status" in data:
                        yield (
                            json.dumps({"type": "planning", "status": data["status"]})
                            + "\n"
                        )
                    else:
                        yield json.dumps({"type": "planning", "data": data}) + "\n"

                elif event_type == "retrieval":
                    if isinstance(data, dict) and "status" in data:
                        yield (
                            json.dumps(
                                {
                                    "type": "retrieval",
                                    "status": data.get("status"),
                                    "query": data.get("query"),
                                    "iteration": data.get("iteration"),
                                }
                            )
                            + "\n"
                        )
                    elif isinstance(data, dict) and "chunks" in data:
                        yield (
                            json.dumps(
                                {
                                    "type": "retrieval",
                                    "chunks_count": len(data.get("chunks", [])),
                                    "query": data.get("query"),
                                    "iteration": data.get("iteration"),
                                }
                            )
                            + "\n"
                        )

                elif event_type == "decision":
                    yield json.dumps({"type": "decision", "data": data}) + "\n"

                elif event_type == "thinking":
                    yield json.dumps({"type": "thinking", "content": data}) + "\n"

                elif event_type == "synthesis":
                    if isinstance(data, dict) and "status" in data:
                        yield (
                            json.dumps({"type": "synthesis", "status": data["status"]})
                            + "\n"
                        )
                        last_yielded_was_text = False
                    else:
                        # Synthesis content is plain text - yield as-is
                        # Note: The frontend expects plain text chunks for synthesis content
                        # Each chunk is processed as it arrives, so no newline needed between chunks
                        yield data
                        last_yielded_was_text = True

                elif event_type == "sources":
                    if isinstance(data, dict) and "sources" in data:
                        # Ensure sources is always a list
                        extracted_sources = data["sources"]
                        if isinstance(extracted_sources, list):
                            sources = extracted_sources
                        else:
                            sources = []

            # Send sources at the end (always send, even if empty)
            # This ensures the frontend always receives a valid sources array
            # Ensure sources is always a list before serialization
            if not isinstance(sources, list):
                sources = []

            # Always send sources as valid JSON with type field for agentic mode
            # Frontend expects {"type": "sources", "sources": [...]} in agentic mode
            # Ensure sources JSON is on its own line by adding newline if last content was text
            try:
                sources_dict = {"type": "sources", "sources": sources}
                sources_json = json.dumps(sources_dict) + "\n"
                # If last yield was plain text (synthesis), ensure sources starts on new line
                if last_yielded_was_text:
                    # Add a newline before sources JSON to ensure it's on its own line
                    yield "\n"
                yield sources_json
            except Exception as e:
                logger.error(f"Failed to serialize sources: {e}")
                # Fallback: send empty sources
                yield json.dumps({"type": "sources", "sources": []}) + "\n"
        except Exception as e:
            logger.error(f"Agentic chat error: {e}")
            yield json.dumps({"type": "error", "message": str(e)}) + "\n"

    return StreamingResponse(generate(), media_type="text/plain")


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host="0.0.0.0", port=8000)

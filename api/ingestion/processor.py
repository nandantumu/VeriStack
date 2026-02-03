"""PDF ingestion processor."""

import os
import uuid
from datetime import datetime
from typing import Dict
from sqlalchemy.orm import Session
from qdrant_client import QdrantClient
from qdrant_client.models import Distance, VectorParams, PointStruct
import httpx

from models.database import Document, Chunk, IngestionJob
from ingestion.pdf_extractor import PDFExtractor
from ingestion.chunker import Chunker


class IngestionProcessor:
    """Process PDF ingestion jobs."""
    
    def __init__(
        self,
        db: Session,
        qdrant_client: QdrantClient,
        embed_url: str,
        pdf_storage_path: str,
        collection_name: str = "documents"
    ):
        self.db = db
        self.qdrant = qdrant_client
        self.embed_url = embed_url
        self.pdf_storage_path = pdf_storage_path
        self.collection_name = collection_name
        self.extractor = PDFExtractor()
        self.chunker = Chunker(chunk_size=512, overlap=50)
        
        # Ensure collection exists
        self._ensure_collection()
    
    def _ensure_collection(self):
        """Ensure Qdrant collection exists with correct configuration."""
        try:
            collections = self.qdrant.get_collections().collections
            collection_names = [c.name for c in collections]
            
            if self.collection_name not in collection_names:
                # Create collection (dimension will be set after first embedding)
                # We'll use 384 as default for bge-small-en-v1.5
                self.qdrant.create_collection(
                    collection_name=self.collection_name,
                    vectors_config=VectorParams(size=384, distance=Distance.COSINE)
                )
        except Exception as e:
            print(f"Warning: Could not ensure collection exists: {e}")
    
    def _get_embedding_dimension(self) -> int:
        """Get embedding dimension from embed service."""
        import asyncio
        try:
            async def fetch():
                async with httpx.AsyncClient() as client:
                    response = await client.post(
                        f"{self.embed_url}/embed",
                        json={"texts": ["test"]},
                        timeout=30.0
                    )
                    if response.status_code == 200:
                        data = response.json()
                        return data["dimension"]
                    return 384
            return asyncio.run(fetch())
        except Exception as e:
            print(f"Warning: Could not get embedding dimension: {e}")
        return 384  # Default for bge-small-en-v1.5
    
    def _embed_texts(self, texts: list) -> list:
        """Get embeddings for a list of texts."""
        import asyncio
        try:
            async def fetch():
                async with httpx.AsyncClient() as client:
                    response = await client.post(
                        f"{self.embed_url}/embed",
                        json={"texts": texts},
                        timeout=300.0
                    )
                    response.raise_for_status()
                    return response.json()["embeddings"]
            
            return asyncio.run(fetch())
        except Exception as e:
            raise Exception(f"Failed to get embeddings: {e}")
    
    def process_document(self, document_id: uuid.UUID) -> Dict:
        """
        Process a document: extract, chunk, embed, and store.
        
        Returns:
            {"success": bool, "chunks_created": int, "error": str}
        """
        # Get document
        document = self.db.query(Document).filter(Document.id == document_id).first()
        if not document:
            raise ValueError(f"Document {document_id} not found")
        
        # Get or create job
        job = self.db.query(IngestionJob).filter(
            IngestionJob.document_id == document_id
        ).first()
        
        if not job:
            job = IngestionJob(document_id=document_id, status="pending")
            self.db.add(job)
            self.db.commit()
        
        job.status = "processing"
        job.started_at = datetime.utcnow()
        self.db.commit()
        
        try:
            # Extract PDF
            pdf_path = os.path.join(self.pdf_storage_path, document.file_path)
            extraction_result = self.extractor.extract(pdf_path)
            
            # Update document with page count
            document.page_count = extraction_result["page_count"]
            self.db.commit()
            
            # Chunk text
            chunks = self.chunker.chunk(
                extraction_result["text"],
                extraction_result["pages"]
            )
            
            if not chunks:
                raise ValueError("No chunks created from document")
            
            # Get embeddings for all chunks
            chunk_texts = [chunk["text"] for chunk in chunks]
            embeddings = self._embed_texts(chunk_texts)
            
            # Store chunks in metadata DB
            chunk_uuids = []
            for i, chunk in enumerate(chunks):
                chunk_obj = Chunk(
                    document_id=document_id,
                    chunk_index=chunk["chunk_index"],
                    page_start=chunk["page_start"],
                    page_end=chunk["page_end"],
                    text_preview=chunk["text"][:500],  # Store preview
                    text_length=len(chunk["text"])
                )
                self.db.add(chunk_obj)
                self.db.flush()  # Get the UUID
                chunk_uuids.append(chunk_obj.id)
            
            self.db.commit()
            
            # Store vectors in Qdrant
            points = []
            for i, (chunk, embedding, chunk_uuid) in enumerate(zip(chunks, embeddings, chunk_uuids)):
                payload = {
                    "document_id": str(document_id),
                    "chunk_index": chunk["chunk_index"],
                    "page_start": chunk["page_start"],
                    "page_end": chunk["page_end"],
                    "text": chunk["text"],
                    "filename": document.filename
                }
                
                # Add document metadata to payload if available
                if document.title:
                    payload["title"] = document.title
                if document.authors:
                    payload["authors"] = document.authors
                if document.venue:
                    payload["venue"] = document.venue
                if document.publication_month:
                    payload["publication_month"] = document.publication_month
                if document.publication_year:
                    payload["publication_year"] = document.publication_year
                if document.tags:
                    payload["tags"] = document.tags
                
                points.append(
                    PointStruct(
                        id=str(chunk_uuid),
                        vector=embedding,
                        payload=payload
                    )
                )
            
            # Batch upload to Qdrant
            self.qdrant.upsert(
                collection_name=self.collection_name,
                points=points
            )
            
            # Update document and job status
            document.status = "indexed"
            job.status = "completed"
            job.completed_at = datetime.utcnow()
            self.db.commit()
            
            return {
                "success": True,
                "chunks_created": len(chunks),
                "error": None
            }
            
        except Exception as e:
            # Update status to failed
            document.status = "failed"
            job.status = "failed"
            job.error_message = str(e)
            self.db.commit()
            
            return {
                "success": False,
                "chunks_created": 0,
                "error": str(e)
            }

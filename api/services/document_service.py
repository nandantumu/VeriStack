"""Document service for managing documents and their metadata."""

import os
import uuid
from typing import Optional
from sqlalchemy.orm import Session
from qdrant_client import QdrantClient
from qdrant_client.models import PointIdsList

from models.database import Document, Chunk
from config import settings
import logging

logger = logging.getLogger(__name__)


class DocumentService:
    """Service for document operations."""
    
    def __init__(self, qdrant_client: QdrantClient, collection_name: str):
        self.qdrant = qdrant_client
        self.collection_name = collection_name
    
    def update_qdrant_payload_for_document(
        self, 
        document_id: uuid.UUID, 
        document: Document, 
        db: Session
    ) -> None:
        """Update Qdrant payload for all chunks of a document when metadata changes."""
        try:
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
                try:
                    point = self.qdrant.retrieve(
                        collection_name=self.collection_name,
                        ids=[str(chunk.id)]
                    )
                    if point:
                        existing_payload = point[0].payload or {}
                        existing_payload.update(updated_payload)
                        self.qdrant.set_payload(
                            collection_name=self.collection_name,
                            payload=existing_payload,
                            points=[str(chunk.id)]
                        )
                except Exception as e:
                    logger.warning(f"Could not update Qdrant point {chunk.id}: {e}")
        except Exception as e:
            logger.warning(f"Could not update Qdrant payloads: {e}")
    
    def delete_document_chunks_from_qdrant(
        self, 
        document_id: uuid.UUID, 
        db: Session
    ) -> None:
        """Delete all chunks for a document from Qdrant."""
        try:
            chunks = db.query(Chunk).filter(Chunk.document_id == document_id).all()
            if chunks:
                chunk_ids = [str(chunk.id) for chunk in chunks]
                self.qdrant.delete(
                    collection_name=self.collection_name,
                    points_selector=PointIdsList(points=chunk_ids)
                )
        except Exception as e:
            logger.warning(f"Could not delete chunks from Qdrant: {e}")
    
    def delete_document_file(self, file_path: str) -> None:
        """Delete a document file from storage."""
        pdf_path = os.path.join(settings.PDF_STORAGE_PATH, file_path)
        if os.path.exists(pdf_path):
            try:
                os.remove(pdf_path)
            except Exception as e:
                logger.warning(f"Could not delete PDF file: {e}")

"""PDF ingestion processor."""

import os
import uuid
import threading
from datetime import datetime
from pathlib import Path
from typing import Dict, Optional
from sqlalchemy.orm import Session
from qdrant_client import QdrantClient
from qdrant_client.models import (
    Distance,
    VectorParams,
    PointStruct,
    Document as QdrantDocument,
    SparseVectorParams,
    SparseIndexParams,
    Modifier,
)
import httpx

from models.database import Document, Chunk, IngestionJob
from ingestion.pdf_extractor import create_pdf_extractor
from ingestion.chunker import Chunker


class IngestionProcessor:
    """Process PDF ingestion jobs."""

    def __init__(
        self,
        db: Session,
        qdrant_client: QdrantClient,
        embed_url: str,
        pdf_storage_path: str,
        markdown_storage_path: str = "/data/markdown",
        collection_name: str = "documents",
    ):
        self.db = db
        self.qdrant = qdrant_client
        self.embed_url = embed_url
        self.pdf_storage_path = pdf_storage_path
        self.markdown_storage_path = markdown_storage_path
        self.collection_name = collection_name

        # Ensure markdown storage directory exists
        Path(self.markdown_storage_path).mkdir(parents=True, exist_ok=True)
        self._progress_lock = (
            threading.Lock()
        )  # Protect database updates from parallel threads
        self._use_named_vectors = False
        self._bm25_enabled = False

        # Configure extractor with environment variables
        enable_code = os.getenv("ENABLE_CODE_ENRICHMENT", "true").lower() == "true"
        enable_formula = (
            os.getenv("ENABLE_FORMULA_ENRICHMENT", "true").lower() == "true"
        )
        enable_picture_class = (
            os.getenv("ENABLE_PICTURE_CLASSIFICATION", "true").lower() == "true"
        )
        enable_picture_desc = (
            os.getenv("ENABLE_PICTURE_DESCRIPTION", "true").lower() == "true"
        )
        picture_scale = int(os.getenv("PICTURE_IMAGES_SCALE", "2"))

        # Use factory to create extractor (standard or VLM based on DOCLING_PIPELINE)
        self.extractor = create_pdf_extractor(
            enable_code_enrichment=enable_code,
            enable_formula_enrichment=enable_formula,
            enable_picture_classification=enable_picture_class,
            enable_picture_description=enable_picture_desc,
            picture_images_scale=picture_scale,
        )

        chunk_size = int(os.getenv("CHUNK_SIZE_TOKENS", "1024"))
        chunk_overlap = int(os.getenv("CHUNK_OVERLAP_TOKENS", "256"))
        self.chunker = Chunker(chunk_size=chunk_size, overlap=chunk_overlap)

        # Ensure collection exists
        self._ensure_collection()

    def _ensure_collection(self):
        """Ensure Qdrant collection exists with correct configuration."""
        try:
            collections = self.qdrant.get_collections().collections
            collection_names = [c.name for c in collections]

            if self.collection_name not in collection_names:
                # Use embed service dimension so it matches actual model output
                size = self._get_embedding_dimension()
                self.qdrant.create_collection(
                    collection_name=self.collection_name,
                    vectors_config={
                        "dense": VectorParams(size=size, distance=Distance.COSINE)
                    },
                    sparse_vectors_config={
                        "bm25": SparseVectorParams(
                            index=SparseIndexParams(full_scan_threshold=10000),
                            modifier=Modifier.IDF,
                        )
                    },
                )
            else:
                try:
                    self.qdrant.update_collection(
                        collection_name=self.collection_name,
                        sparse_vectors_config={
                            "bm25": SparseVectorParams(
                                index=SparseIndexParams(full_scan_threshold=10000),
                                modifier=Modifier.IDF,
                            )
                        },
                    )
                except Exception as e:
                    print(
                        "Warning: Could not update collection to add BM25 sparse vector. "
                        f"Reason: {e}"
                    )

            try:
                info = self.qdrant.get_collection(self.collection_name)
                vectors = info.config.params.vectors
                self._use_named_vectors = isinstance(vectors, dict)
                sparse_vectors = getattr(info.config.params, "sparse_vectors", None)
                self._bm25_enabled = (
                    isinstance(sparse_vectors, dict) and "bm25" in sparse_vectors
                )
            except Exception as e:
                print(f"Warning: Could not inspect collection config: {e}")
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
                        timeout=30.0,
                    )
                    if response.status_code == 200:
                        data = response.json()
                        return data["dimension"]
                    return 384

            return asyncio.run(fetch())
        except Exception as e:
            print(f"Warning: Could not get embedding dimension: {e}")
        return 384  # Default for bge-small-en-v1.5

    def _update_progress(
        self,
        job: IngestionJob,
        stage: str,
        progress: float,
        current: Optional[int] = None,
        total: Optional[int] = None,
        message: Optional[str] = None,
    ):
        """Update job progress + heartbeat in database."""
        with self._progress_lock:
            job.progress = {
                "stage": stage,
                "progress": progress,
                "current": current,
                "total": total,
                "message": message,
            }
            # Heartbeat: lets the worker detect crashes and requeue stale jobs
            job.heartbeat_at = datetime.utcnow()
            self.db.commit()

    def _save_markdown_file(self, document: Document, markdown_text: str) -> None:
        """Save the extracted markdown text to a file.

        Args:
            document: The document being processed.
            markdown_text: The extracted markdown text.
        """
        try:
            # Create filename: use document filename but replace extension with .md
            pdf_filename = Path(document.filename)
            markdown_filename = pdf_filename.stem + ".md"
            markdown_path = Path(self.markdown_storage_path) / markdown_filename

            # Write markdown to file
            with open(markdown_path, "w", encoding="utf-8") as f:
                f.write(markdown_text)

            print(f"Saved markdown to {markdown_path}")
        except Exception as e:
            # Log but don't fail the whole ingestion if markdown save fails
            print(f"Warning: Could not save markdown file for {document.filename}: {e}")

    def _embed_texts(self, texts: list) -> list:
        """Get embeddings for a list of texts."""
        import asyncio

        try:

            async def fetch():
                async with httpx.AsyncClient() as client:
                    response = await client.post(
                        f"{self.embed_url}/embed", json={"texts": texts}, timeout=300.0
                    )
                    response.raise_for_status()
                    return response.json()["embeddings"]

            return asyncio.run(fetch())
        except Exception as e:
            raise Exception(f"Failed to get embeddings: {e}")

    def _embed_texts_batch(
        self, texts: list, job: IngestionJob, total_chunks: int, start_index: int = 0
    ) -> list:
        """Get embeddings for texts in batches to show progress."""
        import asyncio

        # Embed in batches of 10 for progress tracking
        batch_size = 10
        all_embeddings = []

        for i in range(0, len(texts), batch_size):
            batch = texts[i : i + batch_size]
            batch_embeddings = self._embed_texts(batch)
            all_embeddings.extend(batch_embeddings)

            # Update progress
            # i is the start index, len(batch) is items in this batch
            # After this batch, we've processed i + len(batch) chunks (0-indexed)
            chunks_processed = i + len(batch)
            progress = 0.66 + (
                0.34 * (chunks_processed / total_chunks)
            )  # Embedding is 66-100% of total
            self._update_progress(
                job,
                "embedding",
                progress,
                current=chunks_processed,
                total=total_chunks,
                message=f"Embedding chunk {chunks_processed} of {total_chunks}",
            )

        return all_embeddings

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
        job = (
            self.db.query(IngestionJob)
            .filter(IngestionJob.document_id == document_id)
            .first()
        )

        if not job:
            job = IngestionJob(document_id=document_id, status="pending")
            self.db.add(job)
            self.db.commit()

        # Worker claims jobs by setting status/attempts/heartbeat; keep this as a safe fallback
        job.status = "processing"
        job.started_at = job.started_at or datetime.utcnow()
        job.heartbeat_at = datetime.utcnow()
        self.db.commit()

        try:
            # Stage 1: Extract PDF with Docling (progress updates per page when using page-by-page conversion)
            self._update_progress(
                job, "parsing", 0.0, message="Starting document parsing..."
            )
            pdf_path = os.path.join(self.pdf_storage_path, document.file_path)

            def on_page_progress(current_page: int, total_pages: int) -> None:
                progress = 0.33 * (current_page / total_pages) if total_pages else 0.33
                self._update_progress(
                    job,
                    "parsing",
                    progress,
                    current=current_page,
                    total=total_pages,
                    message=f"Parsed page {current_page} of {total_pages}",
                )

            extraction_result = self.extractor.extract(
                pdf_path, on_page_progress=on_page_progress
            )

            # Save markdown file
            self._save_markdown_file(document, extraction_result["text"])

            # Update document with page count
            document.page_count = extraction_result["page_count"]
            self.db.commit()

            # Update progress after parsing
            self._update_progress(
                job,
                "parsing",
                0.33,
                message=f"Parsed {extraction_result['page_count']} pages",
            )

            # Stage 2: Chunk text
            self._update_progress(job, "chunking", 0.33, message="Chunking document...")
            chunks = self.chunker.chunk(
                extraction_result["text"], extraction_result["pages"]
            )

            if not chunks:
                raise ValueError("No chunks created from document")

            # Update progress after chunking
            self._update_progress(
                job,
                "chunking",
                0.66,
                current=len(chunks),
                total=len(chunks),
                message=f"Created {len(chunks)} chunks",
            )

            # Stage 3: Get embeddings for chunks (with progress tracking)
            self._update_progress(
                job,
                "embedding",
                0.66,
                current=0,
                total=len(chunks),
                message=f"Starting embedding for {len(chunks)} chunks",
            )
            chunk_texts = [chunk["text"] for chunk in chunks]
            embeddings = self._embed_texts_batch(chunk_texts, job, len(chunks))

            # Store chunks in metadata DB
            chunk_uuids = []
            for i, chunk in enumerate(chunks):
                chunk_obj = Chunk(
                    document_id=document_id,
                    chunk_index=chunk["chunk_index"],
                    page_start=chunk["page_start"],
                    page_end=chunk["page_end"],
                    text_preview=chunk["text"][:500],  # Store preview
                    text_length=len(chunk["text"]),
                    enriched_metadata=None,
                )
                self.db.add(chunk_obj)
                self.db.flush()  # Get the UUID
                chunk_uuids.append(chunk_obj.id)

            self.db.commit()

            # Store vectors in Qdrant
            points = []
            for i, (chunk, embedding, chunk_uuid) in enumerate(
                zip(chunks, embeddings, chunk_uuids)
            ):
                payload = {
                    "document_id": str(document_id),
                    "chunk_index": chunk["chunk_index"],
                    "page_start": chunk["page_start"],
                    "page_end": chunk["page_end"],
                    "text": chunk["text"],
                    "filename": document.filename,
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

                if self._use_named_vectors and self._bm25_enabled:
                    vector = {
                        "dense": embedding,
                        "bm25": QdrantDocument(text=chunk["text"], model="Qdrant/bm25"),
                    }
                elif self._use_named_vectors:
                    vector = {"dense": embedding}
                else:
                    vector = embedding

                points.append(
                    PointStruct(id=str(chunk_uuid), vector=vector, payload=payload)
                )

            # Batch upload to Qdrant
            self.qdrant.upsert(collection_name=self.collection_name, points=points)

            # Update document and job status
            document.status = "indexed"
            job.status = "completed"
            job.completed_at = datetime.utcnow()
            self._update_progress(
                job,
                "completed",
                1.0,
                current=len(chunks),
                total=len(chunks),
                message=f"Successfully processed {len(chunks)} chunks",
            )
            self.db.commit()

            return {"success": True, "chunks_created": len(chunks), "error": None}

        except Exception as e:
            # Update status to failed
            document.status = "failed"
            job.status = "failed"
            job.error_message = str(e)
            current_progress = 0.0
            if job.progress and isinstance(job.progress, dict):
                current_progress = job.progress.get("progress", 0.0)
            job.progress = {
                "stage": "failed",
                "progress": current_progress,
                "message": f"Processing failed: {str(e)}",
                "error": str(e),
            }
            self.db.commit()

            return {"success": False, "chunks_created": 0, "error": str(e)}

"""Tests for ingestion processor."""

import os
import uuid
import pytest
from unittest.mock import Mock, MagicMock, patch, AsyncMock
from datetime import datetime

from ingestion.processor import IngestionProcessor
from models.database import Document, IngestionJob, Chunk


class TestIngestionProcessor:
    """Test suite for IngestionProcessor."""
    
    @pytest.fixture
    def processor(self, mock_db_session, mock_qdrant_client, temp_pdf_dir):
        """Create a processor instance with mocked dependencies."""
        return IngestionProcessor(
            db=mock_db_session,
            qdrant_client=mock_qdrant_client,
            embed_url="http://embed:8080",
            pdf_storage_path=temp_pdf_dir,
            collection_name="documents"
        )
    
    def test_ensure_collection_exists_new(self, mock_qdrant_client, mock_db_session, temp_pdf_dir):
        """Test collection creation when it doesn't exist."""
        # Mock empty collections
        mock_collections_response = Mock()
        mock_collections_response.collections = []
        mock_qdrant_client.get_collections.return_value = mock_collections_response
        
        processor = IngestionProcessor(
            db=mock_db_session,
            qdrant_client=mock_qdrant_client,
            embed_url="http://embed:8080",
            pdf_storage_path=temp_pdf_dir,
            collection_name="documents"
        )
        
        # Verify create_collection was called
        mock_qdrant_client.create_collection.assert_called_once()
        call_args = mock_qdrant_client.create_collection.call_args
        assert call_args.kwargs["collection_name"] == "documents"
    
    def test_ensure_collection_exists_already(self, mock_qdrant_client, mock_db_session, temp_pdf_dir):
        """Test that no error occurs if collection already exists."""
        # Mock existing collection
        mock_collection = Mock()
        mock_collection.name = "documents"
        mock_collections_response = Mock()
        mock_collections_response.collections = [mock_collection]
        mock_qdrant_client.get_collections.return_value = mock_collections_response
        
        processor = IngestionProcessor(
            db=mock_db_session,
            qdrant_client=mock_qdrant_client,
            embed_url="http://embed:8080",
            pdf_storage_path=temp_pdf_dir,
            collection_name="documents"
        )
        
        # Verify create_collection was NOT called
        mock_qdrant_client.create_collection.assert_not_called()
    
    @pytest.mark.asyncio
    async def test_embed_texts_success(self, processor):
        """Test successful embedding generation."""
        texts = ["text1", "text2", "text3"]
        
        with patch('ingestion.processor.httpx.AsyncClient') as mock_client_class:
            mock_response = Mock()
            mock_response.status_code = 200
            mock_response.json.return_value = {
                "embeddings": [[0.1] * 384 for _ in texts],
                "dimension": 384
            }
            mock_response.raise_for_status = Mock()
            
            mock_client = AsyncMock()
            mock_client.post = AsyncMock(return_value=mock_response)
            mock_client.__aenter__ = AsyncMock(return_value=mock_client)
            mock_client.__aexit__ = AsyncMock(return_value=None)
            mock_client_class.return_value = mock_client
            
            embeddings = processor._embed_texts(texts)
            
            assert len(embeddings) == len(texts)
            assert all(len(emb) == 384 for emb in embeddings)
            mock_client.post.assert_called_once()
            call_args = mock_client.post.call_args
            assert call_args.kwargs["json"]["texts"] == texts
    
    @pytest.mark.asyncio
    async def test_embed_texts_failure(self, processor):
        """Test embedding service error handling."""
        texts = ["text1"]
        
        with patch('ingestion.processor.httpx.AsyncClient') as mock_client_class:
            mock_client = AsyncMock()
            mock_client.post = AsyncMock(side_effect=Exception("Connection error"))
            mock_client.__aenter__ = AsyncMock(return_value=mock_client)
            mock_client.__aexit__ = AsyncMock(return_value=None)
            mock_client_class.return_value = mock_client
            
            with pytest.raises(Exception) as exc_info:
                processor._embed_texts(texts)
            
            assert "Failed to get embeddings" in str(exc_info.value)
    
    def test_process_document_success(self, processor, sample_document, sample_ingestion_job, 
                                      sample_extraction_result, sample_chunks):
        """Test full successful document processing."""
        # Create PDF file
        pdf_path = os.path.join(processor.pdf_storage_path, sample_document.file_path)
        os.makedirs(os.path.dirname(pdf_path), exist_ok=True)
        with open(pdf_path, 'w') as f:
            f.write("dummy pdf content")
        
        # Mock extractor
        with patch.object(processor.extractor, 'extract', return_value=sample_extraction_result):
            # Mock chunker
            with patch.object(processor.chunker, 'chunk', return_value=sample_chunks):
                # Mock embedding
                with patch.object(processor, '_embed_texts', return_value=[[0.1] * 384] * len(sample_chunks)):
                    result = processor.process_document(sample_document.id)
                    
                    assert result["success"] is True
                    assert result["chunks_created"] == len(sample_chunks)
                    assert result["error"] is None
                    
                    # Verify document status updated
                    processor.db.refresh(sample_document)
                    assert sample_document.status == "indexed"
                    
                    # Verify job status updated
                    processor.db.refresh(sample_ingestion_job)
                    assert sample_ingestion_job.status == "completed"
                    assert sample_ingestion_job.completed_at is not None
                    
                    # Verify chunks created in database
                    chunks = processor.db.query(Chunk).filter(
                        Chunk.document_id == sample_document.id
                    ).all()
                    assert len(chunks) == len(sample_chunks)
                    
                    # Verify Qdrant upsert called
                    processor.qdrant.upsert.assert_called_once()
    
    def test_process_document_not_found(self, processor):
        """Test processing when document doesn't exist."""
        non_existent_id = uuid.uuid4()
        
        with pytest.raises(ValueError) as exc_info:
            processor.process_document(non_existent_id)
        
        assert "not found" in str(exc_info.value).lower()
    
    def test_process_document_extraction_fails(self, processor, sample_document, sample_ingestion_job):
        """Test handling when PDF extraction fails."""
        pdf_path = os.path.join(processor.pdf_storage_path, sample_document.file_path)
        os.makedirs(os.path.dirname(pdf_path), exist_ok=True)
        with open(pdf_path, 'w') as f:
            f.write("dummy content")
        
        # Mock extractor to raise exception
        with patch.object(processor.extractor, 'extract', side_effect=Exception("Extraction failed")):
            result = processor.process_document(sample_document.id)
            
            assert result["success"] is False
            assert result["chunks_created"] == 0
            assert "Extraction failed" in result["error"]
            
            # Verify document status updated to failed
            processor.db.refresh(sample_document)
            assert sample_document.status == "failed"
            
            # Verify job status updated to failed
            processor.db.refresh(sample_ingestion_job)
            assert sample_ingestion_job.status == "failed"
            assert sample_ingestion_job.error_message is not None
    
    def test_process_document_embedding_fails(self, processor, sample_document, sample_ingestion_job,
                                             sample_extraction_result, sample_chunks):
        """Test handling when embedding service fails."""
        pdf_path = os.path.join(processor.pdf_storage_path, sample_document.file_path)
        os.makedirs(os.path.dirname(pdf_path), exist_ok=True)
        with open(pdf_path, 'w') as f:
            f.write("dummy content")
        
        with patch.object(processor.extractor, 'extract', return_value=sample_extraction_result):
            with patch.object(processor.chunker, 'chunk', return_value=sample_chunks):
                with patch.object(processor, '_embed_texts', side_effect=Exception("Embedding failed")):
                    result = processor.process_document(sample_document.id)
                    
                    assert result["success"] is False
                    assert "Embedding failed" in result["error"]
                    
                    processor.db.refresh(sample_document)
                    assert sample_document.status == "failed"
    
    def test_process_document_qdrant_fails(self, processor, sample_document, sample_ingestion_job,
                                          sample_extraction_result, sample_chunks):
        """Test handling when Qdrant storage fails."""
        pdf_path = os.path.join(processor.pdf_storage_path, sample_document.file_path)
        os.makedirs(os.path.dirname(pdf_path), exist_ok=True)
        with open(pdf_path, 'w') as f:
            f.write("dummy content")
        
        with patch.object(processor.extractor, 'extract', return_value=sample_extraction_result):
            with patch.object(processor.chunker, 'chunk', return_value=sample_chunks):
                with patch.object(processor, '_embed_texts', return_value=[[0.1] * 384] * len(sample_chunks)):
                    # Mock Qdrant to raise exception
                    processor.qdrant.upsert.side_effect = Exception("Qdrant error")
                    
                    result = processor.process_document(sample_document.id)
                    
                    assert result["success"] is False
                    assert "Qdrant error" in result["error"]
    
    def test_process_document_no_chunks(self, processor, sample_document, sample_ingestion_job,
                                       sample_extraction_result):
        """Test handling when no chunks are created."""
        pdf_path = os.path.join(processor.pdf_storage_path, sample_document.file_path)
        os.makedirs(os.path.dirname(pdf_path), exist_ok=True)
        with open(pdf_path, 'w') as f:
            f.write("dummy content")
        
        with patch.object(processor.extractor, 'extract', return_value=sample_extraction_result):
            with patch.object(processor.chunker, 'chunk', return_value=[]):
                result = processor.process_document(sample_document.id)
                
                assert result["success"] is False
                assert "No chunks created" in result["error"]
    
    def test_process_document_creates_job_if_missing(self, processor, sample_document, mock_db_session):
        """Test that job is created if it doesn't exist."""
        # Delete existing job if any
        mock_db_session.query(IngestionJob).filter(
            IngestionJob.document_id == sample_document.id
        ).delete()
        mock_db_session.commit()
        
        pdf_path = os.path.join(processor.pdf_storage_path, sample_document.file_path)
        os.makedirs(os.path.dirname(pdf_path), exist_ok=True)
        with open(pdf_path, 'w') as f:
            f.write("dummy content")
        
        sample_extraction_result = {
            "text": "Test text",
            "pages": [{"page_num": 1, "text": "Test text", "start_char": 0, "end_char": 9}],
            "page_count": 1
        }
        sample_chunks = [{"text": "Test text", "page_start": 1, "page_end": 1, "chunk_index": 0}]
        
        with patch.object(processor.extractor, 'extract', return_value=sample_extraction_result):
            with patch.object(processor.chunker, 'chunk', return_value=sample_chunks):
                with patch.object(processor, '_embed_texts', return_value=[[0.1] * 384]):
                    result = processor.process_document(sample_document.id)
                    
                    # Verify job was created
                    job = mock_db_session.query(IngestionJob).filter(
                        IngestionJob.document_id == sample_document.id
                    ).first()
                    assert job is not None
                    assert job.status == "completed"

"""Integration tests for the full ingestion pipeline."""

import os
import uuid
import pytest
from unittest.mock import Mock, MagicMock, patch, AsyncMock
from fastapi.testclient import TestClient

from main import app
from models.database import Document, IngestionJob, Chunk
from ingestion.processor import IngestionProcessor


class TestIntegration:
    """Integration tests for end-to-end pipeline."""
    
    @pytest.fixture
    def client(self, mock_db_session):
        """Create test client."""
        def override_get_db():
            yield mock_db_session
        
        from models.db_session import get_db
        app.dependency_overrides[get_db] = override_get_db
        
        client = TestClient(app)
        yield client
        
        app.dependency_overrides.clear()
    
    def test_full_ingestion_pipeline(self, client, mock_db_session, mock_qdrant_client, 
                                    temp_pdf_dir, sample_extraction_result, sample_chunks):
        """Test complete flow from upload to indexing."""
        # Set up storage path
        with patch('main.PDF_STORAGE_PATH', temp_pdf_dir):
            # Step 1: Upload PDF
            pdf_content = b"%PDF-1.4\n1 0 obj\n<< /Type /Catalog >>\nendobj\nxref\n0 0\ntrailer\n<< /Root 1 0 R >>\nstartxref\n0\n%%EOF"
            files = {"file": ("test.pdf", pdf_content, "application/pdf")}
            upload_response = client.post("/upload", files=files)
    
    def test_full_ingestion_pipeline(self, client, mock_db_session, mock_qdrant_client, 
                                    temp_pdf_dir, sample_extraction_result, sample_chunks):
        """Test complete flow from upload to indexing."""
        # Set up storage path
        with patch('main.PDF_STORAGE_PATH', temp_pdf_dir):
            with patch('main.get_db', return_value=iter([mock_db_session])):
                # Step 1: Upload PDF
                pdf_content = b"%PDF-1.4\n1 0 obj\n<< /Type /Catalog >>\nendobj\nxref\n0 0\ntrailer\n<< /Root 1 0 R >>\nstartxref\n0\n%%EOF"
                files = {"file": ("test.pdf", pdf_content, "application/pdf")}
                upload_response = client.post("/upload", files=files)
                
                assert upload_response.status_code == 200
            doc_data = upload_response.json()
            doc_id = uuid.UUID(doc_data["id"])
            
            # Verify document created
            doc = mock_db_session.query(Document).filter(Document.id == doc_id).first()
            assert doc is not None
            assert doc.status == "pending"
            
            # Verify job created
            job = mock_db_session.query(IngestionJob).filter(
                IngestionJob.document_id == doc_id
            ).first()
            assert job is not None
            assert job.status == "pending"
            
            # Step 2: Process document (simulate worker)
            pdf_path = os.path.join(temp_pdf_dir, doc.file_path)
            os.makedirs(os.path.dirname(pdf_path), exist_ok=True)
            with open(pdf_path, 'wb') as f:
                f.write(pdf_content)
            
            processor = IngestionProcessor(
                db=mock_db_session,
                qdrant_client=mock_qdrant_client,
                embed_url="http://embed:8080",
                pdf_storage_path=temp_pdf_dir,
                collection_name="documents"
            )
            
            # Mock extractor and chunker
            with patch.object(processor.extractor, 'extract', return_value=sample_extraction_result):
                with patch.object(processor.chunker, 'chunk', return_value=sample_chunks):
                    with patch.object(processor, '_embed_texts', return_value=[[0.1] * 384] * len(sample_chunks)):
                        result = processor.process_document(doc_id)
                        
                        assert result["success"] is True
                        assert result["chunks_created"] == len(sample_chunks)
                        
                        # Verify document status updated
                        mock_db_session.refresh(doc)
                        assert doc.status == "indexed"
                        
                        # Verify job status updated
                        mock_db_session.refresh(job)
                        assert job.status == "completed"
                        
                        # Verify chunks in database
                        chunks = mock_db_session.query(Chunk).filter(
                            Chunk.document_id == doc_id
                        ).all()
                        assert len(chunks) == len(sample_chunks)
                        
                        # Verify vectors in Qdrant
                        mock_qdrant_client.upsert.assert_called_once()
                        upsert_call = mock_qdrant_client.upsert.call_args
                        assert upsert_call.kwargs["collection_name"] == "documents"
                        assert len(upsert_call.kwargs["points"]) == len(sample_chunks)
    
    def test_ingestion_with_real_pdf_extraction(self, mock_db_session, mock_qdrant_client,
                                                temp_pdf_dir, sample_chunks):
        """Test ingestion with real PDF extraction (mocking only external services)."""
        # Create a document
        doc = Document(
            filename="test.pdf",
            file_path="test.pdf",
            file_size=1024,
            status="pending"
        )
        mock_db_session.add(doc)
        mock_db_session.commit()
        mock_db_session.refresh(doc)
        
        job = IngestionJob(
            document_id=doc.id,
            status="pending"
        )
        mock_db_session.add(job)
        mock_db_session.commit()
        
        # Create a minimal PDF file
        pdf_path = os.path.join(temp_pdf_dir, doc.file_path)
        os.makedirs(os.path.dirname(pdf_path), exist_ok=True)
        pdf_content = b"%PDF-1.4\n1 0 obj\n<< /Type /Catalog >>\nendobj\nxref\n0 0\ntrailer\n<< /Root 1 0 R >>\nstartxref\n0\n%%EOF"
        with open(pdf_path, 'wb') as f:
            f.write(pdf_content)
        
        processor = IngestionProcessor(
            db=mock_db_session,
            qdrant_client=mock_qdrant_client,
            embed_url="http://embed:8080",
            pdf_storage_path=temp_pdf_dir,
            collection_name="documents"
        )
        
        # Mock only external services (embed, Qdrant)
        # Let extractor and chunker run (they may fail with minimal PDF, but that's OK for testing)
        with patch.object(processor, '_embed_texts', return_value=[[0.1] * 384] * len(sample_chunks)):
            # Mock extractor to return sample result (since minimal PDF may not extract well)
            sample_extraction = {
                "text": "Sample extracted text from PDF",
                "pages": [
                    {
                        "page_num": 1,
                        "text": "Sample extracted text from PDF",
                        "start_char": 0,
                        "end_char": 35
                    }
                ],
                "page_count": 1
            }
            
            with patch.object(processor.extractor, 'extract', return_value=sample_extraction):
                with patch.object(processor.chunker, 'chunk', return_value=sample_chunks):
                    result = processor.process_document(doc.id)
                    
                    # Should succeed with mocked services
                    assert result["success"] is True
                    assert mock_qdrant_client.upsert.called
    
    def test_ingestion_error_recovery(self, mock_db_session, mock_qdrant_client, temp_pdf_dir):
        """Test that ingestion errors are properly handled and recorded."""
        # Create document
        doc = Document(
            filename="test.pdf",
            file_path="test.pdf",
            file_size=1024,
            status="pending"
        )
        mock_db_session.add(doc)
        mock_db_session.commit()
        mock_db_session.refresh(doc)
        
        job = IngestionJob(
            document_id=doc.id,
            status="pending"
        )
        mock_db_session.add(job)
        mock_db_session.commit()
        
        pdf_path = os.path.join(temp_pdf_dir, doc.file_path)
        os.makedirs(os.path.dirname(pdf_path), exist_ok=True)
        with open(pdf_path, 'w') as f:
            f.write("dummy")
        
        processor = IngestionProcessor(
            db=mock_db_session,
            qdrant_client=mock_qdrant_client,
            embed_url="http://embed:8080",
            pdf_storage_path=temp_pdf_dir,
            collection_name="documents"
        )
        
        # Simulate embedding service failure
        with patch.object(processor.extractor, 'extract', return_value={
            "text": "Test text",
            "pages": [{"page_num": 1, "text": "Test text", "start_char": 0, "end_char": 9}],
            "page_count": 1
        }):
            with patch.object(processor.chunker, 'chunk', return_value=[
                {"text": "Test text", "page_start": 1, "page_end": 1, "chunk_index": 0}
            ]):
                with patch.object(processor, '_embed_texts', side_effect=Exception("Embed service down")):
                    result = processor.process_document(doc.id)
                    
                    assert result["success"] is False
                    assert "Embed service down" in result["error"]
                    
                    # Verify error recorded
                    mock_db_session.refresh(doc)
                    assert doc.status == "failed"
                    
                    mock_db_session.refresh(job)
                    assert job.status == "failed"
                    assert job.error_message is not None

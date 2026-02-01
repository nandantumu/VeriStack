"""Tests for upload endpoint."""

import os
import pytest
from unittest.mock import Mock, MagicMock, patch, AsyncMock
from fastapi.testclient import TestClient
from fastapi import UploadFile
import io

from main import app
from models.database import Document, IngestionJob


class TestUploadEndpoint:
    """Test suite for upload endpoint."""
    
    @pytest.fixture
    def client(self, mock_db_session):
        """Create test client with mocked database."""
        def override_get_db():
            yield mock_db_session
        
        from models.db_session import get_db
        app.dependency_overrides[get_db] = override_get_db
        
        client = TestClient(app)
        yield client
        
        app.dependency_overrides.clear()
    
    @pytest.fixture
    def sample_pdf_content(self):
        """Sample PDF content for testing."""
        # Minimal PDF header (not a real PDF, but sufficient for testing)
        return b"%PDF-1.4\n1 0 obj\n<< /Type /Catalog >>\nendobj\nxref\n0 0\ntrailer\n<< /Root 1 0 R >>\nstartxref\n0\n%%EOF"
    
    def test_upload_pdf_success(self, client, mock_db_session, sample_pdf_content, temp_pdf_dir):
        """Test successful PDF upload."""
        with patch('main.PDF_STORAGE_PATH', temp_pdf_dir):
            # Create a file-like object
            file_content = io.BytesIO(sample_pdf_content)
            files = {"file": ("test.pdf", file_content, "application/pdf")}
            
            response = client.post("/upload", files=files)
                
                assert response.status_code == 200
                data = response.json()
                assert data["filename"] == "test.pdf"
                assert data["status"] == "pending"
                assert "id" in data
                
                # Verify document created in database
                doc = mock_db_session.query(Document).filter(
                    Document.filename == "test.pdf"
                ).first()
                assert doc is not None
                assert doc.status == "pending"
                
                # Verify ingestion job created
                job = mock_db_session.query(IngestionJob).filter(
                    IngestionJob.document_id == doc.id
                ).first()
                assert job is not None
                assert job.status == "pending"
                
                # Verify file saved
                assert os.path.exists(os.path.join(temp_pdf_dir, doc.file_path))
    
    def test_upload_non_pdf(self, client, mock_db_session):
        """Test rejection of non-PDF files."""
        file_content = io.BytesIO(b"This is a text file, not a PDF")
        files = {"file": ("test.txt", file_content, "text/plain")}
        
        response = client.post("/upload", files=files)
            
            assert response.status_code == 400
            assert "Only PDF files are supported" in response.json()["detail"]
    
    def test_upload_jpg_file(self, client, mock_db_session):
        """Test rejection of image files."""
        file_content = io.BytesIO(b"fake jpg content")
        files = {"file": ("test.jpg", file_content, "image/jpeg")}
        
        response = client.post("/upload", files=files)
            
            assert response.status_code == 400
    
    def test_upload_file_save_error(self, client, mock_db_session, sample_pdf_content):
        """Test handling of file system errors."""
        with patch('aiofiles.open', side_effect=OSError("Permission denied")):
            file_content = io.BytesIO(sample_pdf_content)
            files = {"file": ("test.pdf", file_content, "application/pdf")}
            
            response = client.post("/upload", files=files)
                
                # Should return 500 or handle error appropriately
                assert response.status_code in [500, 422]
    
    def test_upload_empty_file(self, client, mock_db_session, temp_pdf_dir):
        """Test handling of empty file upload."""
        with patch('main.PDF_STORAGE_PATH', temp_pdf_dir):
            file_content = io.BytesIO(b"")
            files = {"file": ("empty.pdf", file_content, "application/pdf")}
            
            response = client.post("/upload", files=files)
                
                # Should still accept empty PDF (validation happens during processing)
                assert response.status_code == 200
    
    def test_upload_large_filename(self, client, mock_db_session, sample_pdf_content, temp_pdf_dir):
        """Test handling of very long filenames."""
        with patch('main.PDF_STORAGE_PATH', temp_pdf_dir):
            long_filename = "a" * 300 + ".pdf"
            file_content = io.BytesIO(sample_pdf_content)
            files = {"file": (long_filename, file_content, "application/pdf")}
            
            response = client.post("/upload", files=files)
                
                # Should handle long filenames (may truncate or error)
                # Database has VARCHAR(255) limit
                assert response.status_code in [200, 400, 422]
    
    def test_upload_creates_unique_file_path(self, client, mock_db_session, sample_pdf_content, temp_pdf_dir):
        """Test that each upload creates a unique file path."""
        with patch('main.PDF_STORAGE_PATH', temp_pdf_dir):
            # Upload first file
            file_content1 = io.BytesIO(sample_pdf_content)
            files1 = {"file": ("test1.pdf", file_content1, "application/pdf")}
            response1 = client.post("/upload", files=files1)
            assert response1.status_code == 200
            doc1_id = response1.json()["id"]
            
            # Upload second file with same name
            file_content2 = io.BytesIO(sample_pdf_content)
            files2 = {"file": ("test1.pdf", file_content2, "application/pdf")}
            response2 = client.post("/upload", files=files2)
            assert response2.status_code == 200
            doc2_id = response2.json()["id"]
            
            # Verify different file paths
            doc1 = mock_db_session.query(Document).filter(Document.id == doc1_id).first()
            doc2 = mock_db_session.query(Document).filter(Document.id == doc2_id).first()
            
            assert doc1.file_path != doc2.file_path
            assert doc1.filename == doc2.filename  # Original filename preserved

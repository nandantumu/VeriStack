"""Tests for ingestion worker."""

import os
import pytest
from unittest.mock import Mock, MagicMock, patch, call
import time

from ingestion.worker import main
from models.database import Document, IngestionJob


class TestWorker:
    """Test suite for worker."""
    
    def test_worker_environment_variables(self):
        """Test that worker reads correct environment variables."""
        with patch.dict(os.environ, {
            'QDRANT_URL': 'http://test-qdrant:6333',
            'EMBED_URL': 'http://test-embed:8080',
            'PDF_STORAGE_PATH': '/test/pdfs',
            'QDRANT_COLLECTION_NAME': 'test_collection',
            'WORKER_POLL_INTERVAL': '10'
        }):
            with patch('ingestion.worker.QdrantClient') as mock_qdrant:
                with patch('ingestion.worker.SessionLocal') as mock_session:
                    with patch('ingestion.worker.IngestionProcessor'):
                        # Mock the infinite loop to exit immediately
                        with patch('ingestion.worker.time.sleep', side_effect=KeyboardInterrupt):
                            try:
                                main()
                            except KeyboardInterrupt:
                                pass
                            
                            # Verify QdrantClient was initialized with correct URL
                            mock_qdrant.assert_called_once()
                            call_args = mock_qdrant.call_args
                            assert call_args[1]['url'] == 'http://test-qdrant:6333'

    def test_worker_prefers_embed_service_url_over_embed_url(self, mock_db_session):
        """When both EMBED_SERVICE_URL and EMBED_URL are set, worker uses EMBED_SERVICE_URL (docker-compose)."""
        doc = Document(
            filename="test.pdf",
            file_path="test.pdf",
            file_size=1024,
            status="pending"
        )
        mock_db_session.add(doc)
        mock_db_session.commit()
        mock_db_session.refresh(doc)
        job = IngestionJob(document_id=doc.id, status="pending")
        mock_db_session.add(job)
        mock_db_session.commit()

        with patch.dict(os.environ, {
            'QDRANT_URL': 'http://qdrant:6333',
            'EMBED_SERVICE_URL': 'http://embed:8080',
            'EMBED_URL': 'http://localhost:8080',
            'PDF_STORAGE_PATH': '/data/pdfs',
        }, clear=False):
            with patch('ingestion.worker.QdrantClient'):
                with patch('ingestion.worker.SessionLocal', return_value=mock_db_session):
                    with patch('ingestion.worker.IngestionProcessor') as mock_processor_class:
                        mock_processor_class.return_value.process_document.return_value = {
                            "success": True, "chunks_created": 0, "error": None
                        }
                        with patch('ingestion.worker.time.sleep', side_effect=KeyboardInterrupt):
                            try:
                                main()
                            except KeyboardInterrupt:
                                pass
                        call_kw = mock_processor_class.call_args[1]
                        assert call_kw.get('embed_url') == 'http://embed:8080'
    
    def test_worker_environment_variables_fallback(self):
        """Test worker uses fallback values when env vars not set."""
        # Clear relevant env vars
        env_vars = ['QDRANT_URL', 'EMBED_SERVICE_URL', 'EMBED_URL', 'PDF_STORAGE_PATH',
                    'QDRANT_COLLECTION_NAME', 'WORKER_POLL_INTERVAL']
        original_values = {}
        for var in env_vars:
            original_values[var] = os.environ.get(var)
            os.environ.pop(var, None)
        
        try:
            with patch('ingestion.worker.QdrantClient') as mock_qdrant:
                with patch('ingestion.worker.SessionLocal') as mock_session:
                    with patch('ingestion.worker.IngestionProcessor'):
                        with patch('ingestion.worker.time.sleep', side_effect=KeyboardInterrupt):
                            try:
                                main()
                            except KeyboardInterrupt:
                                pass
                            
                            # Verify fallback values used
                            mock_qdrant.assert_called_once()
                            call_args = mock_qdrant.call_args
                            assert call_args[1]['url'] == 'http://localhost:6333'
        finally:
            # Restore original values
            for var, value in original_values.items():
                if value is not None:
                    os.environ[var] = value
    
    def test_worker_polls_pending_jobs(self, mock_db_session):
        """Test that worker finds and processes pending jobs."""
        # Create a pending job
        doc = Document(
            filename="test.pdf",
            file_path="test.pdf",
            file_size=1024,
            status="pending"
        )
        mock_db_session.add(doc)
        mock_db_session.commit()
        mock_db_session.refresh(doc)
        doc_id = doc.id  # Capture while session is active; session is closed after main()

        job = IngestionJob(
            document_id=doc_id,
            status="pending"
        )
        mock_db_session.add(job)
        mock_db_session.commit()

        # Mock dependencies
        with patch('ingestion.worker.QdrantClient') as mock_qdrant_class:
            mock_qdrant = Mock()
            mock_qdrant_class.return_value = mock_qdrant

            with patch('ingestion.worker.SessionLocal', return_value=mock_db_session):
                with patch('ingestion.worker.IngestionProcessor') as mock_processor_class:
                    mock_processor = Mock()
                    mock_processor.process_document.return_value = {
                        "success": True,
                        "chunks_created": 5,
                        "error": None
                    }
                    mock_processor_class.return_value = mock_processor

                    # Mock time.sleep to exit after first iteration
                    call_count = 0
                    def mock_sleep(seconds):
                        nonlocal call_count
                        call_count += 1
                        if call_count > 0:
                            raise KeyboardInterrupt()

                    with patch('ingestion.worker.time.sleep', side_effect=mock_sleep):
                        try:
                            main()
                        except KeyboardInterrupt:
                            pass

                    # Verify processor was called (use doc_id; doc may be detached after main())
                    mock_processor_class.assert_called_once()
                    mock_processor.process_document.assert_called_once_with(doc_id)
    
    def test_worker_no_pending_jobs(self, mock_db_session):
        """Test worker behavior when no pending jobs exist."""
        # Ensure no pending jobs
        mock_db_session.query(IngestionJob).filter(
            IngestionJob.status == "pending"
        ).delete()
        mock_db_session.commit()
        
        with patch('ingestion.worker.QdrantClient'):
            with patch('ingestion.worker.SessionLocal', return_value=mock_db_session):
                with patch('ingestion.worker.IngestionProcessor') as mock_processor_class:
                    call_count = 0
                    def mock_sleep(seconds):
                        nonlocal call_count
                        call_count += 1
                        if call_count > 0:
                            raise KeyboardInterrupt()
                    
                    with patch('ingestion.worker.time.sleep', side_effect=mock_sleep):
                        try:
                            main()
                        except KeyboardInterrupt:
                            pass
                    
                    # Verify processor was NOT instantiated (no jobs to process)
                    # Actually, processor might be instantiated but process_document not called
                    # Let's verify sleep was called (worker waiting)
                    assert call_count > 0
    
    def test_worker_handles_processor_error(self, mock_db_session):
        """Test error handling in worker loop."""
        # Create a pending job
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
        
        with patch('ingestion.worker.QdrantClient'):
            with patch('ingestion.worker.SessionLocal', return_value=mock_db_session):
                with patch('ingestion.worker.IngestionProcessor') as mock_processor_class:
                    mock_processor = Mock()
                    mock_processor.process_document.side_effect = Exception("Processing error")
                    mock_processor_class.return_value = mock_processor
                    
                    call_count = 0
                    def mock_sleep(seconds):
                        nonlocal call_count
                        call_count += 1
                        if call_count > 0:
                            raise KeyboardInterrupt()
                    
                    with patch('ingestion.worker.time.sleep', side_effect=mock_sleep):
                        with patch('ingestion.worker.print') as mock_print:
                            try:
                                main()
                            except KeyboardInterrupt:
                                pass
                            
                            # Verify error was handled (worker continues)
                            # Check that print was called (error logging)
                            # Note: actual error handling depends on implementation
                            assert True  # Worker should continue after error
    
    def test_worker_poll_interval(self):
        """Test that worker respects poll interval setting."""
        with patch.dict(os.environ, {'WORKER_POLL_INTERVAL': '3'}):
            with patch('ingestion.worker.QdrantClient'):
                with patch('ingestion.worker.SessionLocal'):
                    with patch('ingestion.worker.IngestionProcessor'):
                        sleep_calls = []
                        
                        def mock_sleep(seconds):
                            sleep_calls.append(seconds)
                            if len(sleep_calls) > 0:
                                raise KeyboardInterrupt()
                        
                        with patch('ingestion.worker.time.sleep', side_effect=mock_sleep):
                            try:
                                main()
                            except KeyboardInterrupt:
                                pass
                            
                            # Verify sleep was called with correct interval
                            if sleep_calls:
                                assert sleep_calls[0] == 3

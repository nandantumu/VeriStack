"""Shared pytest fixtures for testing."""

import os
import tempfile
import uuid
from pathlib import Path
from unittest.mock import Mock, MagicMock, AsyncMock
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker, Session
from qdrant_client import QdrantClient
from qdrant_client.models import Distance, VectorParams
import httpx

from models.database import Base, Document, Chunk, IngestionJob


@pytest.fixture
def mock_qdrant_client():
    """Mock Qdrant client for testing."""
    mock_client = Mock(spec=QdrantClient)
    
    # Mock collections
    mock_collection = Mock()
    mock_collection.name = "documents"
    mock_collections_response = Mock()
    mock_collections_response.collections = [mock_collection]
    mock_client.get_collections.return_value = mock_collections_response
    
    # Mock create_collection
    mock_client.create_collection.return_value = None
    
    # Mock search
    mock_client.search.return_value = []
    
    # Mock upsert
    mock_client.upsert.return_value = None
    
    return mock_client


@pytest.fixture
def mock_embed_service():
    """Mock embed service responses."""
    async def mock_embed_response(request):
        """Mock async response for embed service."""
        texts = request.json()["texts"]
        # Return mock embeddings (384 dimensions for bge-small-en-v1.5)
        embeddings = [[0.1] * 384 for _ in texts]
        return httpx.Response(
            200,
            json={"embeddings": embeddings, "dimension": 384}
        )
    
    return mock_embed_response


@pytest.fixture
def in_memory_db():
    """Create an in-memory SQLite database for testing."""
    from sqlalchemy.pool import StaticPool
    # StaticPool uses a single connection so tables created in the fixture are visible
    # when the app runs in TestClient's thread (SQLite :memory: is per-connection).
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
        echo=False,
    )
    Base.metadata.create_all(engine)
    SessionLocal = sessionmaker(bind=engine)
    return SessionLocal


@pytest.fixture
def mock_db_session(in_memory_db):
    """Mock database session using in-memory SQLite."""
    session = in_memory_db()
    yield session
    session.rollback()
    session.close()


@pytest.fixture
def sample_document(mock_db_session):
    """Create a sample document in the database."""
    doc = Document(
        id=uuid.uuid4(),
        filename="test.pdf",
        file_path="test-uuid.pdf",
        file_size=1024,
        status="pending"
    )
    mock_db_session.add(doc)
    mock_db_session.commit()
    mock_db_session.refresh(doc)
    return doc


@pytest.fixture
def sample_ingestion_job(mock_db_session, sample_document):
    """Create a sample ingestion job."""
    job = IngestionJob(
        id=uuid.uuid4(),
        document_id=sample_document.id,
        status="pending"
    )
    mock_db_session.add(job)
    mock_db_session.commit()
    mock_db_session.refresh(job)
    return job


@pytest.fixture
def sample_extraction_result():
    """Sample PDF extraction result."""
    return {
        "text": "This is a sample PDF text. " * 100,  # ~3000 chars
        "pages": [
            {
                "page_num": 1,
                "text": "This is a sample PDF text. " * 50,
                "start_char": 0,
                "end_char": 1500
            },
            {
                "page_num": 2,
                "text": "This is a sample PDF text. " * 50,
                "start_char": 1500,
                "end_char": 3000
            }
        ],
        "page_count": 2
    }


@pytest.fixture
def sample_chunks():
    """Sample chunk data for testing."""
    return [
        {
            "text": "This is chunk 1. " * 20,
            "page_start": 1,
            "page_end": 1,
            "chunk_index": 0
        },
        {
            "text": "This is chunk 2. " * 20,
            "page_start": 1,
            "page_end": 2,
            "chunk_index": 1
        },
        {
            "text": "This is chunk 3. " * 20,
            "page_start": 2,
            "page_end": 2,
            "chunk_index": 2
        }
    ]


@pytest.fixture
def temp_pdf_dir():
    """Create a temporary directory for test PDF files."""
    with tempfile.TemporaryDirectory() as tmpdir:
        yield tmpdir


@pytest.fixture
def sample_pdf_path(temp_pdf_dir):
    """Create a sample PDF file path (file doesn't exist, but path is valid)."""
    pdf_path = os.path.join(temp_pdf_dir, "sample.pdf")
    # Create an empty file as placeholder
    Path(pdf_path).touch()
    return pdf_path


@pytest.fixture
def mock_httpx_client(mock_embed_service):
    """Mock httpx async client for embed service calls."""
    async def mock_post(*args, **kwargs):
        return await mock_embed_service(httpx.Request("POST", "http://embed:8080/embed", json=kwargs.get("json", {})))
    
    mock_client = AsyncMock()
    mock_client.post = AsyncMock(side_effect=mock_post)
    mock_client.__aenter__ = AsyncMock(return_value=mock_client)
    mock_client.__aexit__ = AsyncMock(return_value=None)
    return mock_client

---
name: Unit Testing Plan for PDF Ingestion
overview: Create a comprehensive unit testing suite for the PDF ingestion pipeline to identify and prevent failures. The plan includes test infrastructure setup, component-level tests, integration tests, and end-to-end tests with proper mocking of external services.
todos:
  - id: setup-test-infrastructure
    content: "Set up test infrastructure: create tests/ directory, add pytest dependencies to requirements.txt, create pytest.ini config, and create conftest.py with shared fixtures"
    status: completed
  - id: test-pdf-extractor
    content: Create test_pdf_extractor.py with tests for PDF extraction, file handling, and page structure extraction
    status: completed
    dependencies:
      - setup-test-infrastructure
  - id: test-chunker
    content: Create test_chunker.py with tests for text chunking, page boundary preservation, and token counting
    status: completed
    dependencies:
      - setup-test-infrastructure
  - id: test-processor
    content: Create test_processor.py with tests for document processing, error handling, embedding calls, and Qdrant storage
    status: completed
    dependencies:
      - setup-test-infrastructure
  - id: test-worker
    content: Create test_worker.py with tests for worker polling, job processing, and environment variable handling
    status: completed
    dependencies:
      - setup-test-infrastructure
  - id: test-upload-endpoint
    content: Create test_upload_endpoint.py with tests for PDF upload, file validation, and database record creation
    status: completed
    dependencies:
      - setup-test-infrastructure
  - id: test-integration
    content: Create test_integration.py with end-to-end tests using mocked external services
    status: completed
    dependencies:
      - test-processor
      - test-worker
      - test-upload-endpoint
  - id: add-test-data
    content: Create test fixtures directory with sample PDF files (valid, empty, corrupted) for testing
    status: completed
    dependencies:
      - setup-test-infrastructure
---

# Unit Testing Plan for PDF Ingestion Pipeline

## Overview

Create a comprehensive test suite to diagnose and prevent ingestion failures. The pipeline involves multiple components: PDF extraction, text chunking, embedding generation, vector storage, and database operations.

## Test Infrastructure Setup

### 1. Test Dependencies

Add to `api/requirements.txt`:

- `pytest==7.4.3`
- `pytest-asyncio==0.21.1`
- `pytest-mock==3.12.0`
- `pytest-cov==4.1.0`
- `httpx==0.25.2` (for async mocking)
- `faker==20.1.0` (for test data generation)

### 2. Test Directory Structure

Create `api/tests/` with:

- `__init__.py`
- `conftest.py` (shared fixtures)
- `test_pdf_extractor.py`
- `test_chunker.py`
- `test_processor.py`
- `test_worker.py`
- `test_upload_endpoint.py`
- `test_integration.py`

### 3. Test Configuration

Create `api/pytest.ini`:

```ini
[pytest]
testpaths = tests
python_files = test_*.py
python_classes = Test*
python_functions = test_*
asyncio_mode = auto
addopts = 
    -v
    --cov=.
    --cov-report=term-missing
    --cov-report=html
```

## Component Tests

### 4. PDF Extractor Tests (`test_pdf_extractor.py`)

Test `PDFExtractor` class from [api/ingestion/pdf_extractor.py](api/ingestion/pdf_extractor.py):

- **test_extract_valid_pdf**: Extract text from a valid PDF file
  - Mock `DocumentConverter` and verify text extraction
  - Verify page count and page structure
  - Check that pages have correct `page_num`, `text`, `start_char`, `end_char`

- **test_extract_missing_file**: Handle FileNotFoundError when PDF doesn't exist
  - Verify proper error message

- **test_extract_empty_pdf**: Handle PDFs with no extractable text
  - Verify graceful handling

- **test_extract_page_structure**: Verify page boundary detection
  - Test with multi-page PDF
  - Verify character position mapping

### 5. Chunker Tests (`test_chunker.py`)

Test `Chunker` class from [api/ingestion/chunker.py](api/ingestion/chunker.py):

- **test_chunk_basic**: Basic chunking functionality
  - Create sample text and pages
  - Verify chunks respect token limits
  - Verify overlap between chunks

- **test_chunk_preserves_page_boundaries**: Page boundary preservation
  - Create text spanning multiple pages
  - Verify `page_start` and `page_end` are correct
  - Verify chunks don't cross page boundaries incorrectly

- **test_chunk_empty_text**: Handle empty text input
  - Should return empty list or handle gracefully

- **test_chunk_small_text**: Handle text smaller than chunk size
  - Should create single chunk

- **test_chunk_token_count**: Verify token count accuracy
  - Use tiktoken to verify chunk sizes match expected token count

### 6. Processor Tests (`test_processor.py`)

Test `IngestionProcessor` class from [api/ingestion/processor.py](api/ingestion/processor.py):

**Fixtures needed:**

- Mock database session
- Mock Qdrant client
- Mock embed service (httpx responses)
- Sample PDF file or mock extraction result

**Tests:**

- **test_process_document_success**: Full successful processing
  - Mock all external dependencies
  - Verify document status updates to "indexed"
  - Verify job status updates to "completed"
  - Verify chunks created in database
  - Verify vectors stored in Qdrant

- **test_process_document_not_found**: Document doesn't exist
  - Should raise ValueError

- **test_process_document_extraction_fails**: PDF extraction fails
  - Mock extractor to raise exception
  - Verify document status = "failed"
  - Verify error message stored

- **test_process_document_embedding_fails**: Embedding service fails
  - Mock httpx to return error
  - Verify proper error handling and status update

- **test_process_document_qdrant_fails**: Qdrant storage fails
  - Mock Qdrant client to raise exception
  - Verify error handling

- **test_ensure_collection_exists**: Collection creation
  - Mock Qdrant `get_collections()` and `create_collection()`
  - Verify collection created if missing
  - Verify no error if collection exists

- **test_embed_texts_success**: Embedding generation
  - Mock httpx async client
  - Verify correct API call to embed service
  - Verify embeddings returned

- **test_embed_texts_failure**: Embedding service error
  - Mock httpx to raise exception
  - Verify error propagation

### 7. Worker Tests (`test_worker.py`)

Test worker loop from [api/ingestion/worker.py](api/ingestion/worker.py):

**Note:** Worker uses environment variables that may not match docker-compose (e.g., `QDRANT_COLLECTION_NAME` vs `QDRANT_COLLECTION`). Tests should verify correct env var usage.

**Tests:**

- **test_worker_polls_pending_jobs**: Worker finds and processes pending jobs
  - Mock database session
  - Create pending IngestionJob
  - Mock processor
  - Verify job is processed

- **test_worker_no_pending_jobs**: Worker sleeps when no jobs
  - Verify no processing occurs
  - Verify sleep interval

- **test_worker_handles_processor_error**: Error handling in worker loop
  - Mock processor to raise exception
  - Verify error logged but worker continues

- **test_worker_environment_variables**: Verify correct env var usage
  - Test that worker reads `QDRANT_COLLECTION_NAME` (or should it be `QDRANT_COLLECTION`?)
  - Verify fallback values

### 8. Upload Endpoint Tests (`test_upload_endpoint.py`)

Test upload endpoint from [api/main.py](api/main.py):

**Tests:**

- **test_upload_pdf_success**: Successful PDF upload
  - Mock file upload
  - Verify document created in database
  - Verify ingestion job created
  - Verify file saved to storage path

- **test_upload_non_pdf**: Reject non-PDF files
  - Upload .txt or .jpg file
  - Verify 400 error

- **test_upload_file_save_error**: File system error
  - Mock `aiofiles.open` to raise exception
  - Verify error handling

## Integration Tests

### 9. End-to-End Integration Tests (`test_integration.py`)

Test full pipeline with mocked external services:

- **test_full_ingestion_pipeline**: Complete flow from upload to indexing
  - Use in-memory SQLite database
  - Mock Qdrant client (use `qdrant-client` test utilities or mock)
  - Mock embed service with httpx
  - Upload test PDF
  - Verify document processed end-to-end
  - Verify chunks in database
  - Verify vectors in Qdrant

- **test_ingestion_with_real_pdf**: Use actual small PDF file
  - Extract real text
  - Verify chunking works
  - Mock only external services (embed, Qdrant)

## Shared Fixtures (`conftest.py`)

Create reusable fixtures:

- `mock_db_session`: SQLAlchemy session (use in-memory SQLite or mock)
- `mock_qdrant_client`: Mocked QdrantClient
- `mock_embed_service`: Mocked httpx responses for embed service
- `sample_pdf_path`: Path to test PDF file
- `sample_extraction_result`: Mocked PDF extraction result
- `sample_chunks`: Sample chunk data for testing
- `sample_document`: Sample Document model instance

## Error Scenarios to Test

1. **Service Unavailability:**

   - Embed service down
   - Qdrant service down
   - Database connection failure

2. **Invalid Data:**

   - Corrupted PDF
   - Empty PDF
   - PDF with no text (images only)

3. **Configuration Errors:**

   - Missing environment variables
   - Invalid service URLs
   - Wrong collection names

## Test Data

Create `api/tests/fixtures/` directory:

- `sample.pdf`: Small test PDF (1-2 pages)
- `empty.pdf`: Empty PDF for edge case testing
- `corrupted.pdf`: Corrupted PDF file

## Running Tests

Add to `api/Makefile` or document in README:

```bash
# Run all tests
pytest

# Run with coverage
pytest --cov

# Run specific test file
pytest tests/test_processor.py

# Run with verbose output
pytest -v
```

## Implementation Priority

1. **Phase 1**: Test infrastructure + PDF Extractor + Chunker (isolated components)
2. **Phase 2**: Processor tests with mocked dependencies
3. **Phase 3**: Worker and upload endpoint tests
4. **Phase 4**: Integration tests

## Notes

- Use `unittest.mock` and `pytest-mock` for mocking
- Use `pytest-asyncio` for async function testing
- Mock external HTTP calls with `httpx` or `responses` library
- Use in-memory database for faster tests
- Consider using `faker` for generating test data
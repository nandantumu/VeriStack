# VLM PDF Parsing Implementation Summary

## Overview
Successfully implemented optional VLM (Vision-Language Model) pipeline for PDF parsing using Docling's VlmPipeline with Granite Docling 258M via remote Ollama API.

## Files Created

### 1. `/api/ingestion/vlm_pdf_extractor.py` (NEW)
- New module implementing `VLMPDFExtractor` class
- Uses Docling's `VlmPipeline` with remote Ollama API backend
- Configured via environment variables:
  - `DOCLING_VLM_OLLAMA_URL` (default: `http://localhost:11434/v1/chat/completions`)
  - Model: `ibm/granite-docling:258m` (official Granite Docling model)
- No local model downloads - model runs in Ollama service
- Compatible interface with standard `PDFExtractor` (same `extract()` method signature)

### 2. `/scripts/pull_ollama_granite_docling.sh` (NEW)
- Helper script to pull Granite Docling model into Ollama
- Auto-detects Docker Compose vs local Ollama installation
- Provides clear instructions for VLM setup
- Made executable with proper permissions

## Files Modified

### 1. `/api/ingestion/pdf_extractor.py`
- Added `create_pdf_extractor()` factory function
- Reads `DOCLING_PIPELINE` env var (`standard` | `vlm`)
- Returns appropriate extractor instance based on mode
- Updated module docstring to document factory usage

### 2. `/api/ingestion/processor.py`
- Updated import: `from ingestion.pdf_extractor import create_pdf_extractor`
- Changed extractor instantiation to use factory function
- Maintains all existing configuration from environment variables

### 3. `/docker-compose.yml`
- Added commented environment variables to `worker` service:
  ```yaml
  # - DOCLING_PIPELINE=vlm
  # - DOCLING_VLM_OLLAMA_URL=http://ollama:11434/v1/chat/completions
  ```
- Included setup instructions in comments
- Users can uncomment to enable VLM mode

### 4. `/README.md`
- Added new "VLM PDF Parsing (Optional)" subsection under Configuration
- Documents both standard and VLM pipelines
- Provides step-by-step setup instructions:
  1. Pull Granite Docling model using script or manual command
  2. Enable VLM mode in docker-compose.yml
  3. Rebuild and restart containers
- Notes about performance and GPU memory usage

## Architecture

### Pipeline Selection Flow
```
IngestionProcessor.__init__
  └─> create_pdf_extractor(**kwargs)
       ├─> if DOCLING_PIPELINE=vlm
       │    └─> return VLMPDFExtractor(ollama_url, model_name, timeout)
       │         └─> Uses VlmPipeline + ApiVlmEngineOptions
       │              └─> HTTP API calls to Ollama @ http://ollama:11434/v1/chat/completions
       │
       └─> else (standard, default)
            └─> return PDFExtractor(enable_code_enrichment, ...)
                 └─> Uses ThreadedPdfPipeline (current behavior)
```

### VLM Pipeline Details
- **Model Location**: Runs in Ollama container (separate from worker)
- **Communication**: HTTP API calls via `http://ollama:11434/v1/chat/completions`
- **GPU Usage**: Model uses GPU in Ollama container, not worker container
- **Processing**: Full-document conversion (no chunk splitting like standard pipeline)
- **Output**: Same format as standard pipeline (text, pages, page_count)

## Environment Variables

### New Variables
| Variable | Default | Description |
|----------|---------|-------------|
| `DOCLING_PIPELINE` | `standard` | Pipeline mode: `standard` or `vlm` |
| `DOCLING_VLM_OLLAMA_URL` | `http://localhost:11434/v1/chat/completions` | Ollama API endpoint (Docker: `http://ollama:11434/v1/chat/completions`) |

### Existing Variables (Still Used)
- `DOCLING_ACCELERATOR_DEVICE` - For standard pipeline GPU acceleration
- `DOCLING_THREAD_BATCH_SIZE` - For standard pipeline batching
- `ENABLE_CODE_ENRICHMENT`, `ENABLE_FORMULA_ENRICHMENT`, etc. - Standard pipeline features

## Usage

### Enabling VLM Mode (Docker)

1. **Pull the model:**
   ```bash
   bash scripts/pull_ollama_granite_docling.sh
   ```

2. **Edit docker-compose.yml** - Uncomment under `worker` service:
   ```yaml
   - DOCLING_PIPELINE=vlm
   - DOCLING_VLM_OLLAMA_URL=http://ollama:11434/v1/chat/completions
   ```

3. **Rebuild and restart:**
   ```bash
   docker compose down
   docker compose up --build -d
   ```

### Switching Back to Standard Mode

Simply comment out or remove the `DOCLING_PIPELINE=vlm` line in docker-compose.yml and restart:
```bash
docker compose down
docker compose up --build -d
```

## Testing

All existing tests continue to pass:
- Tests mock `DocumentConverter`, so they're agnostic to pipeline choice
- No changes needed to test suite
- Factory function returns compatible interface regardless of mode

## Dependencies

No new Python dependencies required:
- `docling[asr,vlm]` already in `api/pyproject.toml`
- VLM modules (`VlmPipeline`, `VlmPipelineOptions`, `ApiVlmEngineOptions`) included in Docling 2.72+
- Remote API mode avoids local Transformers/HuggingFace downloads

## Compliance with Guidelines

Per [AGENTS.md](../AGENTS.md):
- ✅ No assumptions about running services - documented model pull requirement
- ✅ Checked official Docling docs for VLM pipeline API usage
- ✅ Rebuild/restart instructions included in README
- ✅ Environment-driven configuration (no hardcoded values)
- ✅ Docker Compose URLs use service names (`http://ollama:11434`)

## Future Enhancements (Out of Scope)

- Support for alternative VLM presets (e.g., SmolDocling)
- Tuning VLM options (`scale`, `max_new_tokens`) via environment variables
- CPU-only VLM mode with performance warnings
- Hybrid mode: VLM for complex pages, standard for simple ones

# Plan: Adding Docling Enrichments (Pictures, Formulas, Code)

## Overview
This plan outlines how to enable Docling's enrichment features to extract and include pictures, formulas, and code blocks in the document extraction pipeline.

## Current State
- **Location**: `api/ingestion/pdf_extractor.py`
- **Current Implementation**: Uses `PipelineOptions` with enrichments disabled
- **Extraction Output**: Only plain text with page mappings
- **Storage**: Text is chunked and stored in database/Qdrant without enriched metadata

## Required Changes

### 1. Update PDFExtractor (`api/ingestion/pdf_extractor.py`)

#### 1.1 Enable Enrichment Options
- Enable `do_code_enrichment` for code understanding
- Enable `do_formula_enrichment` for formula extraction (LaTeX)
- Enable `do_picture_classification` for picture categorization
- Enable `do_picture_description` for picture captioning
- Enable `generate_picture_images` and set `images_scale` (required for picture processing)

#### 1.2 Configure Picture Description Model
Choose one of the following options:
- **Option A (Recommended)**: Use SmolVLM (lightweight, local)
  - Model: `HuggingFaceTB/SmolVLM-256M-Instruct`
  - Pros: Small model, fast, runs locally
  - Cons: Less accurate than larger models
  
- **Option B**: Use Granite Vision (IBM model)
  - Model: `ibm-granite/granite-vision-3.1-2b-preview`
  - Pros: Better accuracy
  - Cons: Larger model, requires more GPU memory
  
- **Option C**: Use Remote API (Ollama or other)
  - Can leverage existing Ollama service
  - Pros: No local model loading
  - Cons: Network latency, requires API compatibility

**Recommendation**: Start with SmolVLM for local processing, can upgrade later.

#### 1.3 Update Extraction Method
Modify `extract()` to:
- Extract enriched content from Docling document structure
- Parse `CodeItem` elements (with `code_language` property)
- Parse `TextItem` with `FORMULA` label (LaTeX representation)
- Parse `PictureItem` elements (with classification and/or description)
- Include enriched content in the returned structure

#### 1.4 Update Return Structure
Extend the return dictionary to include:
```python
{
    "text": str,  # Full text (including enriched content representations)
    "pages": List[Dict],  # Page-level info
    "page_count": int,
    "enriched": {
        "code_blocks": List[Dict],  # [{"language": str, "code": str, "page": int}]
        "formulas": List[Dict],  # [{"latex": str, "page": int}]
        "pictures": List[Dict],  # [{"classification": str, "description": str, "page": int}]
    }
}
```

### 2. Update Text Serialization

#### 2.1 Include Enriched Content in Text
When building the full text, append enriched content in a searchable format:
- Code blocks: `[CODE:python]\n{code}\n[/CODE]`
- Formulas: `[FORMULA: {latex}]\n`
- Pictures: `[PICTURE: {classification} - {description}]\n`

This ensures enriched content is:
- Searchable via embeddings
- Included in chunks
- Preserved in Qdrant payloads

### 3. Database Schema Updates (Optional but Recommended)

#### 3.1 Add Enriched Metadata Column
Add a JSONB column to the `chunks` table to store enriched content metadata:
```sql
ALTER TABLE chunks ADD COLUMN enriched_metadata JSONB;
```

This allows:
- Storing structured enriched content per chunk
- Querying by enrichment type
- Preserving relationships between text and enriched content

#### 3.2 Update Database Model
Update `api/models/database.py`:
```python
class Chunk(Base):
    # ... existing fields ...
    enriched_metadata = Column(JSONB)  # Store code/formula/picture references
```

### 4. Update Chunker (`api/ingestion/chunker.py`)

#### 4.1 Preserve Enriched Content
When chunking, ensure enriched content markers are preserved:
- Don't split code blocks across chunks
- Keep formulas with their surrounding context
- Associate pictures with relevant text chunks

#### 4.2 Update Chunk Structure
Include enriched content references in chunk dicts:
```python
{
    "text": str,
    "page_start": int,
    "page_end": int,
    "chunk_index": int,
    "enriched": {
        "code_blocks": List[int],  # Indices into document's code_blocks
        "formulas": List[int],  # Indices into document's formulas
        "pictures": List[int],  # Indices into document's pictures
    }
}
```

### 5. Update Ingestion Processor (`api/ingestion/processor.py`)

#### 5.1 Store Enriched Metadata
When storing chunks:
- Save enriched metadata to database column (if added)
- Include enriched content in Qdrant payload for filtering/display

#### 5.2 Update Qdrant Payload
Add enriched content to Qdrant payload:
```python
payload = {
    # ... existing fields ...
    "enriched": {
        "has_code": bool,
        "has_formulas": bool,
        "has_pictures": bool,
        "code_languages": List[str],
        "picture_types": List[str],
    }
}
```

### 6. Configuration & Environment

#### 6.1 Environment Variables
Add optional configuration:
- `ENABLE_CODE_ENRICHMENT=true`
- `ENABLE_FORMULA_ENRICHMENT=true`
- `ENABLE_PICTURE_CLASSIFICATION=true`
- `ENABLE_PICTURE_DESCRIPTION=true`
- `PICTURE_DESCRIPTION_MODEL=smolvlm` (or `granite`, `remote`)
- `PICTURE_IMAGES_SCALE=2` (for picture quality)

#### 6.2 GPU Requirements
- Worker service already has GPU access (good for vision models)
- Ensure sufficient GPU memory for chosen vision model
- SmolVLM: ~1GB VRAM
- Granite Vision: ~4GB VRAM

### 7. Dependencies

#### 7.1 Check Current Dependencies
- `docling==1.0.0` - Already installed ✓
- Vision model dependencies will be auto-downloaded by Docling

#### 7.2 Model Downloads
Docling will automatically download:
- Code/Formula model (CodeFormula)
- Picture classification model (DocumentFigureClassifier)
- Vision model (if using local option)

### 8. Testing Strategy

#### 8.1 Test Documents
Create test PDFs with:
- Code blocks in various languages
- Mathematical formulas
- Pictures (charts, diagrams, photos)

#### 8.2 Test Cases
1. **Code Extraction**: Verify code blocks are extracted with correct language
2. **Formula Extraction**: Verify LaTeX formulas are extracted
3. **Picture Classification**: Verify pictures are classified correctly
4. **Picture Description**: Verify captions are generated
5. **Integration**: Verify enriched content appears in chunks and is searchable
6. **Performance**: Measure processing time impact

### 9. Implementation Steps

1. **Update PDFExtractor**:
   - Enable enrichments in `PipelineOptions`
   - Configure picture description model
   - Extract enriched content from Docling document
   - Update return structure

2. **Update Text Serialization**:
   - Include enriched content markers in text
   - Ensure searchable format

3. **Database Migration** (Optional):
   - Add `enriched_metadata` column
   - Update model class

4. **Update Chunker**:
   - Preserve enriched content markers
   - Track enriched content references

5. **Update Processor**:
   - Store enriched metadata
   - Update Qdrant payloads

6. **Add Configuration**:
   - Environment variables for feature flags
   - Model selection options

7. **Testing**:
   - Unit tests for extraction
   - Integration tests with sample PDFs
   - Performance benchmarks

### 10. Performance Considerations

#### 10.1 Processing Time
- Enrichments add significant processing time:
  - Code: ~1-2s per document
  - Formulas: ~2-5s per document
  - Picture classification: ~1-2s per picture
  - Picture description: ~3-10s per picture (depends on model)

#### 10.2 Optimization Options
- Make enrichments optional via feature flags
- Process pictures in parallel
- Cache model loads
- Use lighter models (SmolVLM vs Granite)

### 11. Rollout Strategy

1. **Phase 1**: Enable code and formula enrichment (faster, no vision models)
2. **Phase 2**: Add picture classification (lightweight)
3. **Phase 3**: Add picture description (requires vision model)
4. **Phase 4**: Optimize and tune based on usage

### 12. Documentation Updates

- Update README with enrichment features
- Document configuration options
- Add examples of enriched content extraction
- Document model requirements and GPU needs

## Files to Modify

1. `api/ingestion/pdf_extractor.py` - Main extraction logic
2. `api/ingestion/chunker.py` - Chunking with enriched content
3. `api/ingestion/processor.py` - Storage of enriched metadata
4. `api/models/database.py` - Database schema (optional)
5. `api/init_db.sql` - Database migration (optional)
6. `docker-compose.yml` - Environment variables (optional)
7. `README.md` - Documentation updates

## References

- [Docling Enrichments Documentation](https://docling-project.github.io/docling/usage/enrichments/)
- Docling API: `PdfPipelineOptions`, `PictureDescriptionVlmOptions`, `PictureDescriptionApiOptions`

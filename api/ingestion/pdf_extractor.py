"""PDF text extraction using Docling."""

from typing import List, Dict
from docling.document_converter import DocumentConverter
from docling.datamodel.base_models import PipelineOptions
from docling.datamodel.document import DocumentConversionInput
from docling.pipeline.base_model_pipeline import BaseModelPipeline
from docling.models.easyocr_model import EasyOcrModel
from docling.models.table_structure_model import TableStructureModel
from pathlib import Path
import os


class SimpleModelPipeline(BaseModelPipeline):
    """Custom pipeline without LayoutModel to avoid ONNX dependency."""
    
    _table_model_path = "model_artifacts/tableformer"
    
    def __init__(self, artifacts_path: Path, pipeline_options: PipelineOptions):
        super().__init__(artifacts_path, pipeline_options)
        
        # Only include models that don't require ONNX layout files
        self.model_pipe = [
            EasyOcrModel(
                config={
                    "lang": ["en"],
                    "enabled": pipeline_options.do_ocr,
                }
            ),
            TableStructureModel(
                config={
                    "artifacts_path": artifacts_path / SimpleModelPipeline._table_model_path,
                    "enabled": pipeline_options.do_table_structure,
                    "do_cell_matching": pipeline_options.table_structure_options.do_cell_matching,
                }
            ),
        ]


class PDFExtractor:
    """Extract text and page mappings from PDF files."""
    
    def __init__(self):
        # Use custom pipeline without LayoutModel to avoid ONNX file requirement
        # This still provides good text extraction without layout detection
        pipeline_options = PipelineOptions(
            do_table_structure=False,  # Disable table structure
            do_ocr=False  # Disable OCR for faster processing
        )
        self.converter = DocumentConverter(
            pipeline_options=pipeline_options,
            pipeline_cls=SimpleModelPipeline
        )
    
    def extract(self, pdf_path: str) -> Dict:
        """
        Extract text and page information from a PDF.
        
        Returns:
            {
                "text": str,  # Full text
                "pages": List[Dict],  # [{"page_num": int, "text": str, "start_char": int, "end_char": int}]
                "page_count": int
            }
        """
        if not os.path.exists(pdf_path):
            raise FileNotFoundError(f"PDF file not found: {pdf_path}")
        
        # Create DocumentConversionInput from file path
        conversion_input = DocumentConversionInput.from_paths([Path(pdf_path)])
        
        # Convert PDF to document - convert() returns an iterable
        converted_docs = list(self.converter.convert(conversion_input))
        if not converted_docs:
            raise ValueError(f"No document was converted from {pdf_path}")
        
        # Get the first (and typically only) converted document
        doc = converted_docs[0]
        
        # Extract full text from output document or pages
        if doc.output:
            # Use the output DsDocument if available
            full_text = doc.output.export_to_text() if hasattr(doc.output, 'export_to_text') else str(doc.output)
        else:
            # Fallback: extract text from pages
            full_text = "\n\n".join([page.export_to_text() if hasattr(page, 'export_to_text') else str(page) for page in doc.pages])
        
        # Extract page-level information
        pages = []
        current_char = 0
        
        # Get page count from ConvertedDocument
        page_count = len(doc.pages) if doc.pages else 0
        
        # If we can't get page structure, estimate from text length
        if page_count == 0:
            # Rough estimate: assume ~2000 chars per page
            estimated_pages = max(1, len(full_text) // 2000)
            # Split text roughly by page
            chars_per_page = len(full_text) // estimated_pages if estimated_pages > 0 else len(full_text)
            
            for i in range(estimated_pages):
                start = i * chars_per_page
                end = (i + 1) * chars_per_page if i < estimated_pages - 1 else len(full_text)
                pages.append({
                    "page_num": i + 1,
                    "text": full_text[start:end],
                    "start_char": start,
                    "end_char": end
                })
            page_count = estimated_pages
        else:
            # Use actual page structure from ConvertedDocument.pages
            for i, page in enumerate(doc.pages):
                page_text = page.export_to_text() if hasattr(page, 'export_to_text') else str(page)
                pages.append({
                    "page_num": getattr(page, 'page_no', i + 1),
                    "text": page_text,
                    "start_char": current_char,
                    "end_char": current_char + len(page_text)
                })
                current_char += len(page_text)
        
        return {
            "text": full_text,
            "pages": pages,
            "page_count": page_count
        }

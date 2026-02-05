"""PDF text extraction using Docling."""

import logging
import os
from pathlib import Path
from typing import Any

from docling.datamodel.accelerator_options import AcceleratorDevice, AcceleratorOptions
from docling.datamodel.base_models import InputFormat
from docling.datamodel.pipeline_options import (
    ThreadedPdfPipelineOptions,
    granite_picture_description,
)
from docling.document_converter import DocumentConverter, PdfFormatOption

_log = logging.getLogger(__name__)


def _page_no_from_item(item: Any) -> int:
    """Get page number from a document item's provenance if available."""
    prov = getattr(item, "prov", None)
    if prov is None:
        return 1
    refs = getattr(prov, "page_refs", None) or getattr(prov, "refs", None) or []
    if not refs:
        return 1
    first = refs[0]
    return getattr(first, "page_no", getattr(first, "page", 1))


class PDFExtractor:
    """Extract text and page mappings from PDF files using Docling."""

    def __init__(
        self,
        enable_code_enrichment: bool = True,
        enable_formula_enrichment: bool = True,
        enable_picture_classification: bool = True,
        enable_picture_description: bool = True,
        picture_images_scale: float = 2.0,
        accelerator_device: str | None = None,
        batch_size: int | None = None,
    ):
        """Initialize the PDF extractor with optional enrichments.

        Args:
            enable_code_enrichment: Extract code blocks with language detection.
            enable_formula_enrichment: Extract formulas as LaTeX.
            enable_picture_classification: Classify pictures (diagram, chart, etc.).
            enable_picture_description: Generate picture descriptions (requires VLM).
            picture_images_scale: Scale factor for picture image generation.
            accelerator_device: Docling accelerator device ("cuda", "auto", "cpu", ...). Defaults to env DOCLING_ACCELERATOR_DEVICE or "cuda".
            batch_size: Threaded pipeline batch size for OCR/layout/table. Defaults to env DOCLING_THREAD_BATCH_SIZE or 8.
        """
        accelerator_device = (
            accelerator_device
            or os.getenv("DOCLING_ACCELERATOR_DEVICE", "cuda")
        )
        batch_size = batch_size or int(os.getenv("DOCLING_THREAD_BATCH_SIZE", "8"))

        device_enum = AcceleratorDevice.AUTO
        try:
            device_enum = AcceleratorDevice(accelerator_device.lower())
        except Exception:
            _log.warning(
                "Unknown DOCLING_ACCELERATOR_DEVICE=%r; falling back to 'auto'",
                accelerator_device,
            )
            device_enum = AcceleratorDevice.AUTO

        pipeline_options = ThreadedPdfPipelineOptions(
            accelerator_options=AcceleratorOptions(device=device_enum),
            do_table_structure=False,
            do_ocr=False,
            do_code_enrichment=enable_code_enrichment,
            do_formula_enrichment=enable_formula_enrichment,
            do_picture_classification=enable_picture_classification,
            do_picture_description=enable_picture_description,
            generate_picture_images=enable_picture_description,
            images_scale=picture_images_scale,
            # GPU batching knobs (even if OCR is disabled, layout stage benefits)
            ocr_batch_size=batch_size,
            layout_batch_size=batch_size,
            table_batch_size=batch_size,
        )
        if enable_picture_description and granite_picture_description is not None:
            pipeline_options.picture_description_options = granite_picture_description

        format_options = {
            InputFormat.PDF: PdfFormatOption(pipeline_options=pipeline_options),
        }
        self._converter = DocumentConverter(format_options=format_options)

    def extract(self, pdf_path: str) -> dict:
        """Extract text, page boundaries, and enriched content from a PDF.

        Args:
            pdf_path: Path to the PDF file.

        Returns:
            Dict with:
                - text: Full document text (markdown).
                - pages: List of {"page_num", "text", "start_char", "end_char"}.
                - page_count: Number of pages.
                - enriched: {"code_blocks", "formulas", "pictures"}.
        """
        path = Path(pdf_path)
        if not path.exists():
            raise FileNotFoundError(f"PDF file not found: {pdf_path}")

        result = self._converter.convert(path)
        doc = result.document
        pages_meta = result.pages

        full_text = doc.export_to_markdown()
        code_blocks, formulas, pictures = self._extract_enriched(doc)

        # Build page list with character offsets
        page_count = len(pages_meta)
        pages = []
        current_char = 0

        if page_count > 0:
            for page in pages_meta:
                page_no = getattr(page, "page_no", len(pages) + 1)
                try:
                    page_text = doc.export_to_markdown(page_no=page_no)
                except Exception:
                    page_text = ""
                start = current_char
                current_char += len(page_text)
                pages.append({
                    "page_num": page_no,
                    "text": page_text,
                    "start_char": start,
                    "end_char": current_char,
                })
        else:
            # No page structure: treat whole text as one page
            pages = [{
                "page_num": 1,
                "text": full_text,
                "start_char": 0,
                "end_char": len(full_text),
            }]
            page_count = 1

        # full_text from export_to_markdown() already includes code, formulas, and
        # pictures inline in document order (body tree). Do not append them again.

        return {
            "text": full_text,
            "pages": pages,
            "page_count": page_count,
            "enriched": {
                "code_blocks": code_blocks,
                "formulas": formulas,
                "pictures": pictures,
            },
        }

    def _extract_enriched(self, doc) -> tuple[list, list, list]:
        """Extract code blocks, formulas, and pictures from a DoclingDocument."""
        code_blocks = []
        formulas = []
        pictures = []

        # Code and formula items live in doc.texts (CodeItem, FormulaItem)
        texts = getattr(doc, "texts", None)
        if not isinstance(texts, (list, tuple)):
            texts = []
        for item in texts:
            label = getattr(item, "label", None)
            if label is None:
                continue
            label_str = str(label).upper() if hasattr(label, "upper") else str(label)
            page_no = _page_no_from_item(item)

            if "CODE" in label_str:
                code_blocks.append({
                    "language": getattr(item, "code_language", "unknown"),
                    "code": getattr(item, "text", ""),
                    "page": page_no,
                })
            elif "FORMULA" in label_str:
                formulas.append({
                    "latex": getattr(item, "text", ""),
                    "page": page_no,
                })

        # Picture items
        pictures_attr = getattr(doc, "pictures", None)
        if not isinstance(pictures_attr, (list, tuple)):
            pictures_attr = []
        for item in pictures_attr:
            page_no = _page_no_from_item(item)
            classification = "unknown"
            description = ""
            meta = getattr(item, "meta", None)
            if meta:
                cls_field = getattr(meta, "classification", None)
                if cls_field and hasattr(cls_field, "get_main_prediction"):
                    try:
                        classification = cls_field.get_main_prediction().class_name
                    except Exception:
                        pass
                desc_field = getattr(meta, "description", None)
                if desc_field and hasattr(desc_field, "text"):
                    description = desc_field.text or ""
            pictures.append({
                "classification": classification,
                "description": description,
                "page": page_no,
            })

        return code_blocks, formulas, pictures

"""PDF text extraction using Docling.

Factory function `create_pdf_extractor` selects between standard and VLM pipelines
based on the DOCLING_PIPELINE environment variable.
"""

import logging
import os
import gc

try:
    import torch
except ImportError:
    torch = None
import subprocess
import tempfile
from pathlib import Path
from typing import Any, Callable

# Optional callback (current_page_1based, total_pages) -> None, called after each page is parsed
OnPageProgress = Callable[[int, int], None]

import pypdfium2 as pdfium
from docling.datamodel.accelerator_options import AcceleratorDevice, AcceleratorOptions
from docling.datamodel.base_models import InputFormat, ConversionStatus
from docling.datamodel.pipeline_options import (
    ThreadedPdfPipelineOptions,
    granite_picture_description,
)
from docling.document_converter import DocumentConverter, PdfFormatOption

_log = logging.getLogger(__name__)

# When per-page conversion fails, fall back to full-document only if page count is below this (avoids very long runs).
# Set PDF_EXTRACTOR_MAX_PAGES_FULL_FALLBACK in env to allow fallback for larger docs (e.g. 1000).
_MAX_PAGES_FULL_FALLBACK = int(
    os.environ.get("PDF_EXTRACTOR_MAX_PAGES_FULL_FALLBACK", "200")
)
# Number of pages to process per conversion call (chunk size)
_PAGES_PER_CHUNK = int(os.environ.get("PDF_EXTRACTOR_PAGES_PER_CHUNK", "10"))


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


def _get_pdf_page_count(pdf_path: Path) -> int | None:
    """Return number of pages in the PDF, or None if unavailable (e.g. encrypted/corrupt)."""
    try:
        doc = pdfium.PdfDocument(str(pdf_path))
        try:
            return len(doc)
        finally:
            doc.close()
    except Exception:
        return None


def _normalize_pdf_with_ghostscript(input_path: Path) -> Path | None:
    """Re-distill PDF with Ghostscript so every page has explicit MediaBox/dimensions.

    Fixes "could not find the page-dimensions" for PDFs that rely on inherited /MediaBox.
    Returns path to a temporary normalized PDF, or None if gs fails/unavailable.
    Caller must unlink the returned path when done.
    """
    try:
        fd, out_path = tempfile.mkstemp(suffix=".pdf")
        os.close(fd)
        out_path = Path(out_path)
    except OSError:
        return None
    try:
        result = subprocess.run(
            [
                "gs",
                "-dNOPAUSE",
                "-dBATCH",
                "-dSAFER",
                "-q",
                "-sDEVICE=pdfwrite",
                "-dPDFSETTINGS=/prepress",
                f"-sOutputFile={out_path}",
                str(input_path),
            ],
            capture_output=True,
            timeout=600,
            check=False,
        )
        if (
            result.returncode != 0
            or not out_path.exists()
            or out_path.stat().st_size == 0
        ):
            out_path.unlink(missing_ok=True)
            return None
        return out_path
    except (subprocess.TimeoutExpired, FileNotFoundError, OSError):
        out_path.unlink(missing_ok=True)
        return None


def _split_pdf_into_chunks(
    pdf_path: Path, page_count: int, chunk_size: int
) -> list[tuple[Path, int, int]]:
    """Split a PDF into one file per chunk of pages using qpdf (CLI).

    Returns a list of (chunk_file_path, start_page_1based, end_page_1based).
    Caller must unlink each chunk path when done.
    Uses: qpdf --empty --pages input.pdf start-end -- output.pdf
    """
    chunks: list[tuple[Path, int, int]] = []
    for chunk_start in range(1, page_count + 1, chunk_size):
        chunk_end = min(chunk_start + chunk_size - 1, page_count)
        try:
            fd, out_path_str = tempfile.mkstemp(suffix=".pdf")
            os.close(fd)
            out_path = Path(out_path_str)
        except OSError as e:
            _log.warning("qpdf split: could not create temp file: %s", e)
            for p, _, _ in chunks:
                p.unlink(missing_ok=True)
            return []
        page_range = f"{chunk_start}-{chunk_end}"
        try:
            result = subprocess.run(
                [
                    "qpdf",
                    "--empty",
                    "--pages",
                    str(pdf_path),
                    page_range,
                    "--",
                    str(out_path),
                ],
                capture_output=True,
                timeout=120,
                check=False,
            )
            if (
                result.returncode != 0
                or not out_path.exists()
                or out_path.stat().st_size == 0
            ):
                stderr = (
                    (result.stderr or b"").decode("utf-8", errors="replace").strip()
                )
                _log.warning(
                    "qpdf failed to write chunk %d-%d: %s",
                    chunk_start,
                    chunk_end,
                    stderr or f"exit code {result.returncode}",
                )
                out_path.unlink(missing_ok=True)
                for p, _, _ in chunks:
                    p.unlink(missing_ok=True)
                return []
            chunks.append((out_path, chunk_start, chunk_end))
        except FileNotFoundError:
            _log.warning("qpdf not found; install qpdf for PDF chunk splitting")
            out_path.unlink(missing_ok=True)
            for p, _, _ in chunks:
                p.unlink(missing_ok=True)
            return []
        except subprocess.TimeoutExpired:
            _log.warning("qpdf timed out writing chunk %d-%d", chunk_start, chunk_end)
            out_path.unlink(missing_ok=True)
            for p, _, _ in chunks:
                p.unlink(missing_ok=True)
            return []
        except Exception as e:
            _log.warning("qpdf failed for chunk %d-%d: %s", chunk_start, chunk_end, e)
            out_path.unlink(missing_ok=True)
            for p, _, _ in chunks:
                p.unlink(missing_ok=True)
            return []
    return chunks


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
        accelerator_device = accelerator_device or os.getenv(
            "DOCLING_ACCELERATOR_DEVICE", "cuda"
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
            generate_picture_images=False,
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

    def extract(
        self,
        pdf_path: str,
        on_page_progress: OnPageProgress | None = None,
    ) -> dict:
        """Extract text and page boundaries from a PDF.

        Long documents are split into chunk PDFs (qpdf) and each chunk is
        converted with Docling independently for better speed and memory use.
        Extracted markdown already includes code, formulas, and pictures inline.

        Args:
            pdf_path: Path to the PDF file.
            on_page_progress: Optional callback(current_page_1based, total_pages)
                invoked after each page is parsed. Use for progress bars.

        Returns:
            Dict with: text (full markdown), pages (list with page_num, text, start_char, end_char), page_count.
        """
        path = Path(pdf_path)
        if not path.exists():
            raise FileNotFoundError(f"PDF file not found: {pdf_path}")

        _log.info("Starting PDF parsing: %s", path.name)
        # Normalize with Ghostscript so pages have explicit MediaBox (fixes page-dimensions errors)
        normalized_path = _normalize_pdf_with_ghostscript(path)
        if normalized_path is not None:
            _log.info("PDF normalized with Ghostscript for extraction: %s", path.name)
        work_path = normalized_path if normalized_path is not None else path
        try:
            return self._extract_impl(
                work_path, on_page_progress, source_name=path.name
            )
        finally:
            if normalized_path is not None:
                try:
                    normalized_path.unlink(missing_ok=True)
                except OSError:
                    pass

    def _extract_impl(
        self,
        path: Path,
        on_page_progress: OnPageProgress | None = None,
        source_name: str | None = None,
    ) -> dict:
        """Internal extraction using path (may be normalized temp file).

        Splits the PDF into chunk files of _PAGES_PER_CHUNK pages with qpdf,
        runs Docling on each chunk PDF, then combines results.
        """
        name = source_name or path.name
        page_count = _get_pdf_page_count(path)
        if page_count is None or page_count <= 0:
            _log.info("Parsing full document (page count unknown): %s", name)
            return self._extract_full(
                path, on_page_progress=on_page_progress, source_name=name
            )

        chunk_size = _PAGES_PER_CHUNK
        _log.info(
            "Parsing PDF %s: %d pages (chunk size %d)", name, page_count, chunk_size
        )
        chunk_files = _split_pdf_into_chunks(path, page_count, chunk_size)
        if not chunk_files:
            _log.warning(
                "PDF split failed or produced no chunks, falling back to full-document conversion"
            )
            return self._extract_full(
                path, on_page_progress=on_page_progress, source_name=name
            )

        num_chunks = len(chunk_files)
        _log.info("Split %s into %d chunk(s)", name, num_chunks)
        all_pages: list[dict] = []
        full_parts: list[str] = []
        current_char = 0

        try:
            for chunk_index, (chunk_path, chunk_start, chunk_end) in enumerate(
                chunk_files, start=1
            ):
                _log.info(
                    "Parsing chunk %d/%d (pages %d-%d): %s",
                    chunk_index,
                    num_chunks,
                    chunk_start,
                    chunk_end,
                    name,
                )
                result = self._converter.convert(chunk_path, raises_on_error=False)

                if result.status != ConversionStatus.SUCCESS:
                    if page_count > _MAX_PAGES_FULL_FALLBACK:
                        for cp, _, _ in chunk_files:
                            cp.unlink(missing_ok=True)
                        error_detail = getattr(result, "errors", None) or str(
                            result.status
                        )
                        raise RuntimeError(
                            f"Chunk conversion failed (pages {chunk_start}-{chunk_end}) and full-document fallback is skipped for large documents ({page_count} pages > {_MAX_PAGES_FULL_FALLBACK}). Error: {error_detail}"
                        )
                    _log.warning(
                        "Chunk %d-%d conversion failed (status=%s), falling back to full-document conversion",
                        chunk_start,
                        chunk_end,
                        result.status,
                    )
                    return self._extract_full(
                        path, on_page_progress=on_page_progress, source_name=name
                    )

                doc = result.document
                # Chunk PDF has pages 1..(chunk_end - chunk_start + 1) in Docling
                for local_one_based in range(1, chunk_end - chunk_start + 2):
                    page_one_indexed = chunk_start + (local_one_based - 1)
                    try:
                        page_text = doc.export_to_markdown(page_no=local_one_based)
                    except Exception:
                        page_text = ""

                    start = current_char
                    end = current_char + len(page_text)
                    all_pages.append(
                        {
                            "page_num": page_one_indexed,
                            "text": page_text,
                            "start_char": start,
                            "end_char": end,
                        }
                    )
                    full_parts.append(page_text)
                    current_char = end + (2 if page_one_indexed < page_count else 0)
                    if on_page_progress is not None:
                        on_page_progress(page_one_indexed, page_count)

                gc.collect()
                if torch is not None and torch.cuda.is_available():
                    torch.cuda.empty_cache()
        finally:
            for chunk_path, _, _ in chunk_files:
                try:
                    chunk_path.unlink(missing_ok=True)
                except OSError:
                    pass

        full_text = "\n\n".join(full_parts)
        _log.info("Parsing complete: %s (%d pages)", name, page_count)
        return {
            "text": full_text,
            "pages": all_pages,
            "page_count": page_count,
        }

    def _extract_full(
        self,
        path: Path,
        on_page_progress: OnPageProgress | None = None,
        source_name: str | None = None,
    ) -> dict:
        """Single full-document conversion (fallback when page count is unknown)."""
        name = source_name or path.name
        _log.info("Parsing full document: %s", name)
        result = self._converter.convert(path, raises_on_error=False)

        # Check conversion status
        if result.status != ConversionStatus.SUCCESS:
            error_msg = f"PDF conversion failed with status: {result.status}"
            if hasattr(result, "errors") and result.errors:
                error_msg += f". Errors: {result.errors}"
            raise RuntimeError(error_msg)

        doc = result.document
        pages_meta = result.pages

        full_text = doc.export_to_markdown()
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
                pages.append(
                    {
                        "page_num": page_no,
                        "text": page_text,
                        "start_char": start,
                        "end_char": current_char,
                    }
                )
        else:
            pages = [
                {
                    "page_num": 1,
                    "text": full_text,
                    "start_char": 0,
                    "end_char": len(full_text),
                }
            ]
            page_count = 1

        if on_page_progress is not None:
            on_page_progress(page_count, page_count)

        _log.info("Parsing complete: %s (%d pages)", name, page_count)
        return {
            "text": full_text,
            "pages": pages,
            "page_count": page_count,
        }


def create_pdf_extractor(**kwargs) -> PDFExtractor:
    """Factory function to create a PDF extractor based on DOCLING_PIPELINE env var.

    Selects between standard (ThreadedPdfPipeline) and VLM (VlmPipeline) modes.

    Environment variables:
        DOCLING_PIPELINE: "standard" (default) or "vlm"
        DOCLING_VLM_OLLAMA_URL: Ollama API URL for VLM mode (default: http://localhost:11434/v1/chat/completions)

    Args:
        **kwargs: Passed to the selected extractor's __init__.
            For standard: enable_code_enrichment, enable_formula_enrichment, etc.
            For VLM: ollama_url, model_name, timeout

    Returns:
        PDFExtractor or VLMPDFExtractor instance.
    """
    pipeline_mode = os.getenv("DOCLING_PIPELINE", "standard").lower()

    if pipeline_mode == "vlm":
        from .vlm_pdf_extractor import VLMPDFExtractor

        _log.info("Using VLM PDF pipeline (Granite Docling via Ollama)")
        # VLM-specific kwargs: ollama_url, model_name, timeout
        # Filter out standard-pipeline-specific kwargs
        vlm_kwargs = {
            k: v
            for k, v in kwargs.items()
            if k in ("ollama_url", "model_name", "timeout")
        }
        return VLMPDFExtractor(**vlm_kwargs)
    else:
        _log.info("Using standard PDF pipeline (ThreadedPdfPipeline)")
        # Standard-pipeline-specific kwargs
        standard_kwargs = {
            k: v
            for k, v in kwargs.items()
            if k
            in (
                "enable_code_enrichment",
                "enable_formula_enrichment",
                "enable_picture_classification",
                "enable_picture_description",
                "picture_images_scale",
                "accelerator_device",
                "batch_size",
            )
        }
        return PDFExtractor(**standard_kwargs)

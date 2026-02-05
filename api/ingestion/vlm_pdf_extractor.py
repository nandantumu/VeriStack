"""PDF text extraction using Docling VLM pipeline with remote Ollama model."""

import logging
import os
import gc
import subprocess
import tempfile
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import Any, Callable

try:
    import torch
except ImportError:
    torch = None

# Optional callback (current_page_1based, total_pages) -> None, called after each page is parsed
OnPageProgress = Callable[[int, int], None]

import pypdfium2 as pdfium
from docling.datamodel.base_models import InputFormat, ConversionStatus
from docling.datamodel.pipeline_options import (
    VlmPipelineOptions,
    granite_vision_vlm_ollama_conversion_options,
)
from docling.document_converter import DocumentConverter, PdfFormatOption
from docling.pipeline.vlm_pipeline import VlmPipeline

_log = logging.getLogger(__name__)

# Default chunk size for VLM processing (pages per chunk)
_VLM_CHUNK_SIZE = int(os.environ.get("VLM_CHUNK_SIZE", "10"))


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


class VLMPDFExtractor:
    """Extract text and page mappings from PDF files using Docling VLM pipeline.

    Uses Granite Docling model via remote Ollama API for vision-language-based
    PDF parsing. The model runs in Ollama (not in this process), so no local
    Transformers or HuggingFace downloads.
    """

    def __init__(
        self,
        ollama_url: str | None = None,
        model_name: str = "ibm/granite-docling:258m",
        timeout: int = 90,
    ):
        """Initialize the VLM PDF extractor.

        Args:
            ollama_url: Ollama API endpoint URL. Defaults to env DOCLING_VLM_OLLAMA_URL
                or http://localhost:11434/v1/chat/completions (use http://ollama:11434/v1/chat/completions in Docker).
            model_name: Model name in Ollama. Default: ibm/granite-docling:258m.
            timeout: API request timeout in seconds. Default: 90.
        """
        ollama_url = ollama_url or os.getenv(
            "DOCLING_VLM_OLLAMA_URL", "http://localhost:11434/v1/chat/completions"
        )

        _log.info(
            "Initializing VLM PDF extractor with Ollama URL=%s, model=%s",
            ollama_url,
            model_name,
        )

        # Use the granite_vision_vlm_ollama_conversion_options preset
        # This is already configured for Ollama API with granite-docling model
        # We customize the URL and model name using model_copy
        vlm_options = granite_vision_vlm_ollama_conversion_options.model_copy(
            update={
                "url": ollama_url,
                "params": {"model": model_name},
                "timeout": float(timeout),
            }
        )

        pipeline_options = VlmPipelineOptions(
            vlm_options=vlm_options,
            enable_remote_services=True,  # Required for API runtimes
        )

        format_options = {
            InputFormat.PDF: PdfFormatOption(
                pipeline_cls=VlmPipeline, pipeline_options=pipeline_options
            ),
        }
        self._converter = DocumentConverter(format_options=format_options)

    def extract(
        self,
        pdf_path: str,
        on_page_progress: OnPageProgress | None = None,
    ) -> dict:
        """Extract text and page boundaries from a PDF using VLM pipeline.

        VLM pipeline processes the document in chunks (default 10 pages per chunk)
        to enable progress callbacks. Each page is analyzed by the vision-language
        model via Ollama API.

        Args:
            pdf_path: Path to the PDF file.
            on_page_progress: Optional callback(current_page_1based, total_pages)
                invoked after each chunk is processed.

        Returns:
            Dict with: text (full markdown), pages (list with page_num, text, start_char, end_char), page_count.
        """
        path = Path(pdf_path)
        if not path.exists():
            raise FileNotFoundError(f"PDF file not found: {pdf_path}")

        _log.info("Starting VLM PDF parsing: %s", path.name)
        page_count = _get_pdf_page_count(path)

        if page_count is None or page_count <= 0:
            _log.info("Parsing PDF %s (VLM pipeline, page count unknown)", path.name)
            return self._extract_full(path, on_page_progress=on_page_progress)

        _log.info(
            "Parsing PDF %s: %d pages (VLM pipeline, chunk size %d)",
            path.name,
            page_count,
            _VLM_CHUNK_SIZE,
        )

        # Use chunked processing for progress updates
        return self._extract_chunked(
            path, page_count, on_page_progress=on_page_progress
        )

    def _process_chunk(
        self,
        chunk_path: Path,
        chunk_start: int,
        chunk_end: int,
        chunk_index: int,
        num_chunks: int,
        pdf_name: str,
        on_page_progress: OnPageProgress | None = None,
        page_count: int = 0,
    ) -> tuple[int, list[dict[str, Any]], list[str]] | None:
        """Process a single PDF chunk and return (chunk_start, pages, text_parts).

        Returns None if conversion fails.
        """
        _log.info(
            "VLM processing chunk %d/%d (pages %d-%d): %s",
            chunk_index,
            num_chunks,
            chunk_start,
            chunk_end,
            pdf_name,
        )

        result = self._converter.convert(chunk_path, raises_on_error=False)

        if result.status != ConversionStatus.SUCCESS:
            _log.warning(
                "Chunk %d-%d conversion failed (status=%s)",
                chunk_start,
                chunk_end,
                result.status,
            )
            return None

        doc = result.document
        chunk_pages: list[dict[str, Any]] = []
        chunk_texts: list[str] = []

        # Chunk PDF has pages 1..(chunk_end - chunk_start + 1) in Docling
        for local_one_based in range(1, chunk_end - chunk_start + 2):
            page_one_indexed = chunk_start + (local_one_based - 1)
            try:
                page_text = doc.export_to_markdown(page_no=local_one_based)
            except Exception:
                page_text = ""

            # Store page data without char positions (will be computed during aggregation)
            chunk_pages.append(
                {
                    "page_num": page_one_indexed,
                    "text": page_text,
                }
            )
            chunk_texts.append(page_text)

            # Fire progress callback immediately after each page is processed
            if on_page_progress is not None and page_count > 0:
                on_page_progress(page_one_indexed, page_count)

        # Clean up GPU memory after each chunk
        gc.collect()
        if torch is not None and torch.cuda.is_available():
            torch.cuda.empty_cache()

        return (chunk_start, chunk_pages, chunk_texts)

    def _extract_chunked(
        self,
        path: Path,
        page_count: int,
        on_page_progress: OnPageProgress | None = None,
    ) -> dict:
        """Convert PDF in chunks with progress updates.

        Splits the PDF into chunks, processes up to 4 in parallel, and combines results.
        """
        chunk_size = _VLM_CHUNK_SIZE
        chunk_files = _split_pdf_into_chunks(path, page_count, chunk_size)

        if not chunk_files:
            _log.warning(
                "PDF chunk splitting failed, falling back to full-document conversion"
            )
            return self._extract_full(path, on_page_progress=on_page_progress)

        num_chunks = len(chunk_files)
        _log.info(
            "Split %s into %d chunk(s) for parallel VLM processing (max 4 concurrent)",
            path.name,
            num_chunks,
        )

        # Process chunks in parallel with up to 4 workers
        chunk_results: dict[int, tuple[list[dict[str, Any]], list[str]]] = {}

        try:
            with ThreadPoolExecutor(max_workers=4) as executor:
                # Submit all chunk processing tasks
                future_to_chunk = {
                    executor.submit(
                        self._process_chunk,
                        chunk_path,
                        chunk_start,
                        chunk_end,
                        chunk_index,
                        num_chunks,
                        path.name,
                        on_page_progress,  # Pass callback to worker
                        page_count,  # Pass total page count
                    ): (chunk_start, chunk_path)
                    for chunk_index, (chunk_path, chunk_start, chunk_end) in enumerate(
                        chunk_files, start=1
                    )
                }

                # Collect results as they complete
                for future in as_completed(future_to_chunk):
                    chunk_start, chunk_path = future_to_chunk[future]
                    try:
                        result = future.result()
                        if result is None:
                            # Chunk conversion failed
                            _log.warning(
                                "Chunk starting at page %d failed, falling back to full-document",
                                chunk_start,
                            )
                            for cp, _, _ in chunk_files:
                                cp.unlink(missing_ok=True)
                            return self._extract_full(
                                path, on_page_progress=on_page_progress
                            )

                        _, pages, texts = result
                        chunk_results[chunk_start] = (pages, texts)
                        # Progress callbacks already fired in _process_chunk

                    except Exception as e:
                        _log.warning(
                            "Exception processing chunk at page %d: %s, falling back to full-document",
                            chunk_start,
                            e,
                        )
                        for cp, _, _ in chunk_files:
                            cp.unlink(missing_ok=True)
                        return self._extract_full(
                            path, on_page_progress=on_page_progress
                        )

            # Aggregate results in correct page order
            all_pages: list[dict] = []
            full_parts: list[str] = []
            current_char = 0

            # Sort by chunk_start to ensure correct page order
            for chunk_start in sorted(chunk_results.keys()):
                pages, texts = chunk_results[chunk_start]
                for page_data, page_text in zip(pages, texts):
                    page_num = page_data["page_num"]
                    start = current_char
                    end = current_char + len(page_text)
                    all_pages.append(
                        {
                            "page_num": page_num,
                            "text": page_text,
                            "start_char": start,
                            "end_char": end,
                        }
                    )
                    full_parts.append(page_text)
                    current_char = end + (2 if page_num < page_count else 0)

        finally:
            for chunk_path, _, _ in chunk_files:
                try:
                    chunk_path.unlink(missing_ok=True)
                except OSError:
                    pass

        full_text = "\n\n".join(full_parts)
        _log.info("VLM parsing complete: %s (%d pages)", path.name, page_count)
        return {
            "text": full_text,
            "pages": all_pages,
            "page_count": page_count,
        }

    def _extract_full(
        self,
        path: Path,
        on_page_progress: OnPageProgress | None = None,
    ) -> dict:
        """Convert the full PDF using VLM pipeline (fallback when chunking unavailable).

        Note: Progress callback will only fire after conversion completes.
        """
        _log.info("VLM parsing (full-document mode): %s", path.name)
        result = self._converter.convert(path, raises_on_error=False)

        # Check conversion status
        if result.status != ConversionStatus.SUCCESS:
            error_msg = f"VLM PDF conversion failed with status: {result.status}"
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
                if on_page_progress is not None:
                    on_page_progress(page_no, page_count)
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
                on_page_progress(1, 1)

        # Clean up GPU memory if available
        gc.collect()
        if torch is not None and torch.cuda.is_available():
            torch.cuda.empty_cache()

        _log.info("VLM parsing complete: %s (%d pages)", path.name, page_count)
        return {
            "text": full_text,
            "pages": pages,
            "page_count": page_count,
        }

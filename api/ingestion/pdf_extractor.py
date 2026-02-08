"""PDF text extraction using PyMuPDF4LLM."""

import logging
import os
import math
import concurrent.futures
from pathlib import Path
from typing import Callable, Any

import pymupdf4llm
import pymupdf

# Optional callback (current_page_1based, total_pages) -> None, called after each page is processed
OnPageProgress = Callable[[int, int], None]

_log = logging.getLogger(__name__)


def _process_pages(pdf_path: str, pages: list[int]) -> list[dict]:
    """Worker function to process a subset of pages.

    Args:
        pdf_path: Path to PDF file
        pages: List of 0-based page indices to process

    Returns:
        List of page dictionaries from pymupdf4llm
    """
    # Open a local handle for this process
    try:
        doc = pymupdf.open(pdf_path)
        return pymupdf4llm.to_markdown(
            doc, pages=pages, page_chunks=True, show_progress=False
        )
    except Exception as e:
        # Re-raise to be caught by the executor
        raise RuntimeError(f"Failed to process pages {pages}: {e}")
    finally:
        if "doc" in locals():
            doc.close()


class PDFExtractor:
    """Extract text and page mappings from PDF files using PyMuPDF4LLM.

    PyMuPDF4LLM provides high-quality markdown extraction optimized for LLM/RAG applications.
    It supports multi-column layouts, tables, images, and proper text ordering.
    """

    def __init__(self, **kwargs: Any):
        """Initialize the PyMuPDF4LLM extractor.

        Args:
            **kwargs: Ignored arguments for backwards compatibility with Docling API.
        """
        _log.info("Initializing PDFExtractor (PyMuPDF4LLM)")

    def extract(
        self,
        pdf_path: str,
        on_page_progress: OnPageProgress | None = None,
    ) -> dict:
        """Extract text and page boundaries from a PDF using PyMuPDF4LLM.

        Supports multiprocessing for large documents.

        Args:
            pdf_path: Path to the PDF file.
            on_page_progress: Optional callback(current_page_1based, total_pages)
                invoked after each page is processed.

        Returns:
            Dict with: text (full markdown), pages (list with page_num, text, start_char, end_char), page_count.
        """
        path = Path(pdf_path)
        if not path.exists():
            raise FileNotFoundError(f"PDF file not found: {pdf_path}")

        _log.info("Starting PyMuPDF4LLM parsing: %s", path.name)

        try:
            # Check page count first
            with pymupdf.open(str(path)) as doc:
                page_count = len(doc)

            _log.info("Parsing PDF %s: %d pages", path.name, page_count)

            page_chunks = []

            # Use multiprocessing for documents > 10 pages
            if page_count > 10:
                # determine workers (leave one core free if possible, but min 2 if we have them)
                cpu_count = os.cpu_count() or 1
                max_workers = max(1, cpu_count - 1) if cpu_count > 2 else cpu_count

                # Split pages into chunks
                chunk_size = 10
                page_indices_chunks = []
                for i in range(0, page_count, chunk_size):
                    end = min(i + chunk_size, page_count)
                    page_indices_chunks.append(list(range(i, end)))

                _log.info(
                    f"Using multiprocessing: {len(page_indices_chunks)} chunks, {max_workers} workers"
                )

                futures_map = {}
                results = [None] * len(page_indices_chunks)

                with concurrent.futures.ProcessPoolExecutor(
                    max_workers=max_workers
                ) as executor:
                    for idx, indices in enumerate(page_indices_chunks):
                        fut = executor.submit(_process_pages, str(path), indices)
                        futures_map[fut] = idx

                    pages_processed = 0
                    for future in concurrent.futures.as_completed(futures_map):
                        idx = futures_map[future]
                        chunk_result = future.result()
                        results[idx] = chunk_result

                        pages_processed += len(chunk_result)
                        if on_page_progress:
                            # This is an approximation as chunks finish out of order
                            on_page_progress(
                                min(pages_processed, page_count), page_count
                            )

                # Flatten results
                for r in results:
                    if r:
                        page_chunks.extend(r)

            else:
                # Serial processing for small docs
                with pymupdf.open(str(path)) as doc:
                    page_chunks = pymupdf4llm.to_markdown(
                        doc,
                        page_chunks=True,
                        show_progress=False,
                    )
                    if on_page_progress:
                        on_page_progress(page_count, page_count)

            # Build result structure
            all_pages: list[dict] = []
            full_parts: list[str] = []
            current_char = 0

            for chunk in page_chunks:
                page_text = chunk.get("text", "")
                page_num = chunk["metadata"]["page"]  # 1-based page number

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
                # Add separator length (2 newlines) to current char count for next page, but not after last page
                current_char = end + (2 if page_num < page_count else 0)

            full_text = "\n\n".join(full_parts)
            _log.info("Parsing complete: %s (%d pages)", path.name, page_count)

            return {
                "text": full_text,
                "pages": all_pages,
                "page_count": page_count,
            }

        except Exception as e:
            _log.error("Failed to extract PDF %s: %s", path.name, str(e))
            raise


def create_pdf_extractor(**kwargs: Any) -> PDFExtractor:
    """Factory function to create a PDF extractor.

    Returns the unified PDFExtractor (PyMuPDF4LLM) regardless of arguments.
    """
    return PDFExtractor(**kwargs)

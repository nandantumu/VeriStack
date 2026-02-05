"""Tests for PDF extractor."""

import os
import tempfile
import pytest
from unittest.mock import Mock, patch
from pathlib import Path

from docling.datamodel.base_models import ConversionStatus
from ingestion.pdf_extractor import PDFExtractor


def _make_result(document, pages, status=ConversionStatus.SUCCESS):
    """Build a mock ConversionResult with .document, .pages, and .status."""
    result = Mock()
    result.document = document
    result.pages = pages
    result.status = status
    return result


class TestPDFExtractor:
    """Test suite for PDFExtractor."""

    @pytest.fixture(autouse=True)
    def _disable_gs_normalize(self):
        """So tests use the original path (no Ghostscript temp file)."""
        with patch("ingestion.pdf_extractor._normalize_pdf_with_ghostscript", return_value=None):
            yield

    def test_extract_valid_pdf(self, temp_pdf_dir):
        """Test extracting text from a valid PDF file."""
        pdf_path = os.path.join(temp_pdf_dir, "test.pdf")
        Path(pdf_path).touch()

        mock_page1 = Mock()
        mock_page1.page_no = 1
        mock_page2 = Mock()
        mock_page2.page_no = 2

        mock_doc = Mock()
        mock_doc.export_to_markdown.side_effect = lambda page_no=None: (
            "Page 1 content\n\nPage 2 content" if page_no is None else (
                "Page 1 content" if page_no == 1 else "Page 2 content"
            )
        )
        mock_doc.texts = []
        mock_doc.pictures = []

        with patch("ingestion.pdf_extractor.DocumentConverter") as mock_converter_class:
            mock_converter = Mock()
            mock_converter_class.return_value = mock_converter
            mock_converter.convert.return_value = _make_result(
                mock_doc, [mock_page1, mock_page2]
            )

            extractor = PDFExtractor()
            result = extractor.extract(pdf_path)

            assert result["page_count"] == 2
            assert len(result["pages"]) == 2
            assert result["pages"][0]["page_num"] == 1
            assert result["pages"][1]["page_num"] == 2
            assert "Page 1 content" in result["text"]
            assert "Page 2 content" in result["text"]
            assert result["pages"][0]["start_char"] == 0
            assert result["pages"][1]["start_char"] > 0

    def test_extract_missing_file(self, temp_pdf_dir):
        """Test handling of missing PDF file."""
        pdf_path = os.path.join(temp_pdf_dir, "nonexistent.pdf")

        extractor = PDFExtractor()

        with pytest.raises(FileNotFoundError) as exc_info:
            extractor.extract(pdf_path)

        assert "PDF file not found" in str(exc_info.value)
        assert pdf_path in str(exc_info.value)

    def test_extract_empty_pdf(self, temp_pdf_dir):
        """Test handling of PDF with no pages (empty or failed structure)."""
        pdf_path = os.path.join(temp_pdf_dir, "empty.pdf")
        Path(pdf_path).touch()

        mock_doc = Mock()
        mock_doc.export_to_markdown.return_value = ""
        mock_doc.texts = []
        mock_doc.pictures = []

        with patch("ingestion.pdf_extractor.DocumentConverter") as mock_converter_class:
            mock_converter = Mock()
            mock_converter_class.return_value = mock_converter
            mock_converter.convert.return_value = _make_result(mock_doc, [])

            extractor = PDFExtractor()
            result = extractor.extract(pdf_path)

            assert result["page_count"] == 1
            assert "text" in result
            assert "pages" in result
            assert len(result["pages"]) == 1

    def test_extract_page_structure(self, temp_pdf_dir):
        """Test page boundary detection and structure."""
        pdf_path = os.path.join(temp_pdf_dir, "multipage.pdf")
        Path(pdf_path).touch()

        texts = ["Page 1 text", "Page 2 text", "Page 3 text"]
        mock_pages = [Mock(page_no=i + 1) for i in range(3)]

        mock_doc = Mock()
        def export_md(page_no=None):
            if page_no is None:
                return "\n\n".join(texts)
            return texts[page_no - 1] if 1 <= page_no <= 3 else ""

        mock_doc.export_to_markdown.side_effect = export_md
        mock_doc.texts = []
        mock_doc.pictures = []

        with patch("ingestion.pdf_extractor.DocumentConverter") as mock_converter_class:
            mock_converter = Mock()
            mock_converter_class.return_value = mock_converter
            mock_converter.convert.return_value = _make_result(mock_doc, mock_pages)

            extractor = PDFExtractor()
            result = extractor.extract(pdf_path)

            assert result["page_count"] == 3
            assert len(result["pages"]) == 3
            for i, page in enumerate(result["pages"]):
                assert page["page_num"] == i + 1
                assert page["start_char"] >= 0
                assert page["end_char"] > page["start_char"]
                assert page["text"] == texts[i]
            assert result["pages"][1]["start_char"] == result["pages"][0]["end_char"]
            assert result["pages"][2]["start_char"] == result["pages"][1]["end_char"]

    def test_extract_with_document_text(self, temp_pdf_dir):
        """Test extraction uses document export_to_markdown for full text."""
        pdf_path = os.path.join(temp_pdf_dir, "test.pdf")
        Path(pdf_path).touch()

        mock_page = Mock(page_no=1)
        mock_doc = Mock()
        mock_doc.export_to_markdown.side_effect = lambda page_no=None: (
            "Full document text" if page_no is None else "Page text"
        )
        mock_doc.texts = []
        mock_doc.pictures = []

        with patch("ingestion.pdf_extractor.DocumentConverter") as mock_converter_class:
            mock_converter = Mock()
            mock_converter_class.return_value = mock_converter
            mock_converter.convert.return_value = _make_result(mock_doc, [mock_page])

            extractor = PDFExtractor()
            result = extractor.extract(pdf_path)

            assert "Full document text" in result["text"]
            assert result["page_count"] == 1

    def test_extract_per_page_path(self, temp_pdf_dir):
        """Test split-PDF chunk flow: PDF split into chunk file(s), Docling run per chunk."""
        pdf_path = os.path.join(temp_pdf_dir, "multipage.pdf")
        Path(pdf_path).touch()

        fd, chunk_path_str = tempfile.mkstemp(suffix=".pdf")
        os.close(fd)
        chunk_path = Path(chunk_path_str)

        def make_chunk_result(texts):
            mock_doc = Mock()
            def export_md(page_no=None):
                if page_no is None:
                    return "\n\n".join(texts)
                return texts[page_no - 1] if 1 <= page_no <= len(texts) else ""
            mock_doc.export_to_markdown.side_effect = export_md
            mock_doc.texts = []
            mock_doc.pictures = []
            return _make_result(mock_doc, [Mock(page_no=i) for i in range(1, len(texts) + 1)])

        with patch("ingestion.pdf_extractor._get_pdf_page_count", return_value=2):
            with patch("ingestion.pdf_extractor._split_pdf_into_chunks", return_value=[(chunk_path, 1, 2)]):
                with patch("ingestion.pdf_extractor.DocumentConverter") as mock_converter_class:
                    mock_converter = Mock()
                    mock_converter.convert.side_effect = [
                        make_chunk_result(["Page 1 content", "Page 2 content"]),
                    ]
                    mock_converter_class.return_value = mock_converter

                    extractor = PDFExtractor()
                    result = extractor.extract(pdf_path)

        assert result["page_count"] == 2
        assert len(result["pages"]) == 2
        assert result["pages"][0]["page_num"] == 1
        assert result["pages"][0]["text"] == "Page 1 content"
        assert result["pages"][1]["page_num"] == 2
        assert result["pages"][1]["text"] == "Page 2 content"
        assert "Page 1 content" in result["text"] and "Page 2 content" in result["text"]
        assert mock_converter.convert.call_count == 1
        assert mock_converter.convert.call_args[0][0] == chunk_path

    def test_extract_fallback_on_chunk_failure(self, temp_pdf_dir):
        """Test fallback to full-document conversion when a chunk conversion fails."""
        pdf_path = os.path.join(temp_pdf_dir, "multipage.pdf")
        path = Path(pdf_path)
        path.touch()

        fd, chunk_path_str = tempfile.mkstemp(suffix=".pdf")
        os.close(fd)
        chunk_path = Path(chunk_path_str)

        mock_page1 = Mock(page_no=1)
        mock_page2 = Mock(page_no=2)
        mock_doc = Mock()
        mock_doc.export_to_markdown.side_effect = lambda page_no=None: (
            "Full document text" if page_no is None else (
                "Page 1 text" if page_no == 1 else "Page 2 text"
            )
        )
        mock_doc.texts = []
        mock_doc.pictures = []

        with patch("ingestion.pdf_extractor._get_pdf_page_count", return_value=2):
            with patch("ingestion.pdf_extractor._split_pdf_into_chunks", return_value=[(chunk_path, 1, 2)]):
                with patch("ingestion.pdf_extractor.DocumentConverter") as mock_converter_class:
                    mock_converter = Mock()
                    mock_converter.convert.side_effect = [
                        _make_result(None, [], status=ConversionStatus.FAILURE),
                        _make_result(mock_doc, [mock_page1, mock_page2]),
                    ]
                    mock_converter_class.return_value = mock_converter

                    extractor = PDFExtractor()
                    result = extractor.extract(pdf_path)

                assert result["page_count"] == 2
                assert "Full document text" in result["text"]
                assert mock_converter.convert.call_count == 2
                calls = mock_converter.convert.call_args_list
                assert calls[0][0][0] == chunk_path
                assert calls[1][0][0] == path

    def test_extract_multiple_chunks(self, temp_pdf_dir):
        """Test that documents with >10 pages are split into multiple chunk PDFs and processed."""
        pdf_path = os.path.join(temp_pdf_dir, "large.pdf")
        Path(pdf_path).touch()

        def make_chunk_result(chunk_start, chunk_end):
            mock_doc = Mock()
            def export_md(page_no=None):
                if page_no is None:
                    return "\n\n".join([f"Page {i} text" for i in range(chunk_start, chunk_end + 1)])
                return f"Page {chunk_start + page_no - 1} text"
            mock_doc.export_to_markdown.side_effect = export_md
            mock_doc.texts = []
            mock_doc.pictures = []
            return _make_result(mock_doc, [Mock(page_no=i) for i in range(chunk_start, chunk_end + 1)])

        chunk_paths = []
        for _ in range(3):
            fd, p = tempfile.mkstemp(suffix=".pdf")
            os.close(fd)
            chunk_paths.append(Path(p))
        split_return = [(chunk_paths[0], 1, 10), (chunk_paths[1], 11, 20), (chunk_paths[2], 21, 25)]

        with patch("ingestion.pdf_extractor._get_pdf_page_count", return_value=25):
            with patch("ingestion.pdf_extractor._split_pdf_into_chunks", return_value=split_return):
                with patch("ingestion.pdf_extractor.DocumentConverter") as mock_converter_class:
                    mock_converter = Mock()
                    mock_converter.convert.side_effect = [
                        make_chunk_result(1, 10),
                        make_chunk_result(11, 20),
                        make_chunk_result(21, 25),
                    ]
                    mock_converter_class.return_value = mock_converter

                    extractor = PDFExtractor()
                    result = extractor.extract(pdf_path)

                assert result["page_count"] == 25
                assert len(result["pages"]) == 25
                assert result["pages"][0]["page_num"] == 1
                assert result["pages"][0]["text"] == "Page 1 text"
                assert result["pages"][9]["page_num"] == 10
                assert result["pages"][10]["page_num"] == 11
                assert result["pages"][24]["page_num"] == 25
                assert mock_converter.convert.call_count == 3
                calls = mock_converter.convert.call_args_list
                assert calls[0][0][0] == chunk_paths[0]
                assert calls[1][0][0] == chunk_paths[1]
                assert calls[2][0][0] == chunk_paths[2]

    def test_extract_fallback_when_split_returns_empty(self, temp_pdf_dir):
        """When _split_pdf_into_chunks returns [], fall back to full-document conversion."""
        pdf_path = os.path.join(temp_pdf_dir, "multipage.pdf")
        Path(pdf_path).touch()

        mock_doc = Mock()
        mock_doc.export_to_markdown.side_effect = lambda page_no=None: "Full doc text"
        mock_doc.texts = []
        mock_doc.pictures = []

        with patch("ingestion.pdf_extractor._get_pdf_page_count", return_value=2):
            with patch("ingestion.pdf_extractor._split_pdf_into_chunks", return_value=[]):
                with patch("ingestion.pdf_extractor.DocumentConverter") as mock_converter_class:
                    mock_converter = Mock()
                    mock_converter.convert.return_value = _make_result(
                        mock_doc, [Mock(page_no=1), Mock(page_no=2)]
                    )
                    mock_converter_class.return_value = mock_converter

                    extractor = PDFExtractor()
                    result = extractor.extract(pdf_path)

                assert result["page_count"] == 2
                assert "Full doc text" in result["text"]
                assert mock_converter.convert.call_count == 1
                assert mock_converter.convert.call_args[0][0] == Path(pdf_path)

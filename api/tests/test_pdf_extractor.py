"""Tests for PDF extractor."""

import os
import pytest
from unittest.mock import Mock, patch
from pathlib import Path

from ingestion.pdf_extractor import PDFExtractor


def _make_result(document, pages):
    """Build a mock ConversionResult with .document and .pages."""
    result = Mock()
    result.document = document
    result.pages = pages
    return result


class TestPDFExtractor:
    """Test suite for PDFExtractor."""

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

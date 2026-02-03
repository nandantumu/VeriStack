"""Tests for PDF extractor."""

import os
import pytest
from unittest.mock import Mock, MagicMock, patch
from pathlib import Path

from ingestion.pdf_extractor import PDFExtractor, SimpleModelPipeline


class TestPDFExtractor:
    """Test suite for PDFExtractor."""
    
    def test_extract_valid_pdf(self, temp_pdf_dir):
        """Test extracting text from a valid PDF file."""
        pdf_path = os.path.join(temp_pdf_dir, "test.pdf")
        Path(pdf_path).touch()

        # Create a mock document with pages
        mock_page1 = Mock()
        mock_page1.export_to_text.return_value = "Page 1 content"
        mock_page1.page_no = 1
        
        mock_page2 = Mock()
        mock_page2.export_to_text.return_value = "Page 2 content"
        mock_page2.page_no = 2
        
        mock_doc = Mock()
        mock_doc.pages = [mock_page1, mock_page2]
        mock_doc.output = None
        
        # Mock DocumentConverter
        with patch('ingestion.pdf_extractor.DocumentConverter') as mock_converter_class:
            mock_converter = Mock()
            mock_converter_class.return_value = mock_converter
            
            # Mock conversion result
            mock_converted_doc = Mock()
            mock_converted_doc.pages = [mock_page1, mock_page2]
            mock_converted_doc.output = None
            mock_converter.convert.return_value = [mock_converted_doc]
            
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
        """Test handling of PDF with no extractable text."""
        pdf_path = os.path.join(temp_pdf_dir, "empty.pdf")
        Path(pdf_path).touch()
        
        # Mock empty document
        mock_doc = Mock()
        mock_doc.pages = []
        mock_doc.output = None
        
        with patch('ingestion.pdf_extractor.DocumentConverter') as mock_converter_class:
            mock_converter = Mock()
            mock_converter_class.return_value = mock_converter
            mock_converted_doc = Mock()
            mock_converted_doc.pages = []
            mock_converted_doc.output = None
            mock_converter.convert.return_value = [mock_converted_doc]
            
            extractor = PDFExtractor()
            result = extractor.extract(pdf_path)
            
            # Should handle gracefully - estimate pages from text length
            assert result["page_count"] >= 0
            assert "text" in result
            assert "pages" in result
    
    def test_extract_no_converted_docs(self, temp_pdf_dir):
        """Test handling when conversion returns no documents."""
        pdf_path = os.path.join(temp_pdf_dir, "test.pdf")
        Path(pdf_path).touch()
        
        with patch('ingestion.pdf_extractor.DocumentConverter') as mock_converter_class:
            mock_converter = Mock()
            mock_converter_class.return_value = mock_converter
            mock_converter.convert.return_value = []
            
            extractor = PDFExtractor()
            
            with pytest.raises(ValueError) as exc_info:
                extractor.extract(pdf_path)
            
            assert "No document was converted" in str(exc_info.value)
    
    def test_extract_page_structure(self, temp_pdf_dir):
        """Test page boundary detection and structure."""
        pdf_path = os.path.join(temp_pdf_dir, "multipage.pdf")
        Path(pdf_path).touch()

        # Create mock pages with specific text
        mock_pages = []
        texts = ["Page 1 text", "Page 2 text", "Page 3 text"]
        
        for i, text in enumerate(texts):
            mock_page = Mock()
            mock_page.export_to_text.return_value = text
            mock_page.page_no = i + 1
            mock_pages.append(mock_page)
        
        mock_doc = Mock()
        mock_doc.pages = mock_pages
        mock_doc.output = None
        
        with patch('ingestion.pdf_extractor.DocumentConverter') as mock_converter_class:
            mock_converter = Mock()
            mock_converter_class.return_value = mock_converter
            mock_converted_doc = Mock()
            mock_converted_doc.pages = mock_pages
            mock_converted_doc.output = None
            mock_converter.convert.return_value = [mock_converted_doc]
            
            extractor = PDFExtractor()
            result = extractor.extract(pdf_path)
            
            assert result["page_count"] == 3
            assert len(result["pages"]) == 3
            
            # Verify character position mapping
            for i, page in enumerate(result["pages"]):
                assert page["page_num"] == i + 1
                assert page["start_char"] >= 0
                assert page["end_char"] > page["start_char"]
                assert page["text"] == texts[i]
            
            # Verify sequential character positions
            assert result["pages"][1]["start_char"] == result["pages"][0]["end_char"]
            assert result["pages"][2]["start_char"] == result["pages"][1]["end_char"]
    
    def test_extract_with_output_document(self, temp_pdf_dir):
        """Test extraction when output document is available."""
        pdf_path = os.path.join(temp_pdf_dir, "test.pdf")
        Path(pdf_path).touch()

        mock_output = Mock()
        mock_output.export_to_text.return_value = "Full document text"
        
        mock_page = Mock()
        mock_page.export_to_text.return_value = "Page text"
        mock_page.page_no = 1
        
        mock_doc = Mock()
        mock_doc.pages = [mock_page]
        mock_doc.output = mock_output
        
        with patch('ingestion.pdf_extractor.DocumentConverter') as mock_converter_class:
            mock_converter = Mock()
            mock_converter_class.return_value = mock_converter
            mock_converted_doc = Mock()
            mock_converted_doc.pages = [mock_page]
            mock_converted_doc.output = mock_output
            mock_converter.convert.return_value = [mock_converted_doc]
            
            extractor = PDFExtractor()
            result = extractor.extract(pdf_path)
            
            assert "Full document text" in result["text"]
            assert result["page_count"] == 1

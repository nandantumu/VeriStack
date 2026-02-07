"""Zotero library integration service."""

from threading import local

import logging
from typing import List, Optional, Dict, Any
from pyzotero import zotero

logger = logging.getLogger(__name__)


class ZoteroService:
    """Service for interacting with Zotero library."""

    def __init__(
        self,
        library_id: str,
        library_type: str,
        api_key: str,
        library_local: bool = True,
    ):
        """
        Initialize Zotero service.

        Args:
            library_id: Zotero library ID (user ID or group ID)
            library_type: 'user' or 'group'
            api_key: Zotero API key for authentication
        """
        if not library_id or not api_key:
            raise ValueError("Zotero library_id and api_key are required")

        self.library_id = library_id
        self.library_type = library_type
        self.api_key = api_key
        self.zot = zotero.Zotero(library_id, library_type, api_key, local=library_local)

    def search_items(self, query: str, limit: int = 50) -> List[Dict[str, Any]]:
        """
        Search for items in the Zotero library.

        Args:
            query: Search query string
            limit: Maximum number of results to return

        Returns:
            List of Zotero items with metadata
        """
        try:
            # Search items by title, author, or any field
            items = self.zot.items(q=query, limit=limit, itemType="-attachment")
            return self._process_items(items)
        except Exception as e:
            logger.error(f"Failed to search Zotero library: {e}")
            raise ValueError(f"Zotero search failed: {str(e)}")

    def get_item(self, item_key: str) -> Optional[Dict[str, Any]]:
        """
        Get a specific item by its Zotero key.

        Args:
            item_key: Zotero item key

        Returns:
            Item metadata or None if not found
        """
        try:
            item = self.zot.item(item_key)
            processed = self._process_items([item])
            return processed[0] if processed else None
        except Exception as e:
            logger.error(f"Failed to get Zotero item {item_key}: {e}")
            return None

    def get_all_items(self, limit: int = 100) -> List[Dict[str, Any]]:
        """
        Get all items from the library.

        Args:
            limit: Maximum number of results to return

        Returns:
            List of Zotero items with metadata
        """
        try:
            items = self.zot.items(limit=limit, itemType="-attachment")
            return self._process_items(items)
        except Exception as e:
            logger.error(f"Failed to get Zotero items: {e}")
            raise ValueError(f"Failed to retrieve items: {str(e)}")

    def download_pdf(self, item_key: str) -> Optional[bytes]:
        """
        Download PDF attachment for a Zotero item.

        Args:
            item_key: Zotero item key

        Returns:
            PDF file content as bytes, or None if no PDF found
        """
        try:
            # Get item's children (attachments)
            children = self.zot.children(item_key)

            # Find PDF attachment
            pdf_attachment = None
            for child in children:
                if child.get("data", {}).get("contentType") == "application/pdf":
                    pdf_attachment = child
                    break

            if not pdf_attachment:
                logger.warning(f"No PDF attachment found for item {item_key}")
                return None

            # Download the PDF
            attachment_key = pdf_attachment["key"]
            pdf_content = self.zot.file(attachment_key)

            return pdf_content

        except Exception as e:
            logger.error(f"Failed to download PDF for item {item_key}: {e}")
            return None

    def has_pdf_attachment(self, item_key: str) -> bool:
        """
        Check if an item has a PDF attachment.

        Args:
            item_key: Zotero item key

        Returns:
            True if item has PDF attachment, False otherwise
        """
        try:
            children = self.zot.children(item_key)
            for child in children:
                if child.get("data", {}).get("contentType") == "application/pdf":
                    return True
            return False
        except Exception as e:
            logger.error(f"Failed to check PDF attachment for item {item_key}: {e}")
            return False

    def _process_items(self, items: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """
        Process raw Zotero items into standardized format.

        Args:
            items: Raw Zotero items from API

        Returns:
            List of processed items with extracted metadata
        """
        processed = []
        for item in items:
            data = item.get("data", {})

            # Extract creators (authors)
            creators = data.get("creators", [])
            authors = []
            for creator in creators:
                if creator.get("creatorType") in ["author", "editor"]:
                    name_parts = []
                    if creator.get("firstName"):
                        name_parts.append(creator["firstName"])
                    if creator.get("lastName"):
                        name_parts.append(creator["lastName"])
                    if name_parts:
                        authors.append(" ".join(name_parts))
                    elif creator.get("name"):
                        authors.append(creator["name"])

            # Extract publication date/year
            date_str = data.get("date", "")
            year = None
            if date_str:
                # Try to extract year from date string
                import re

                year_match = re.search(r"\b(19|20)\d{2}\b", date_str)
                if year_match:
                    year = int(year_match.group())

            # Extract venue (publication title)
            venue = (
                data.get("publicationTitle")
                or data.get("bookTitle")
                or data.get("proceedingsTitle")
            )

            # Extract tags
            tags = [tag.get("tag", "") for tag in data.get("tags", [])]

            processed_item = {
                "key": item.get("key"),
                "version": item.get("version"),
                "title": data.get("title"),
                "authors": authors,
                "venue": venue,
                "year": year,
                "doi": data.get("DOI"),
                "abstract": data.get("abstractNote"),
                "item_type": data.get("itemType"),
                "tags": tags,
            }

            processed.append(processed_item)

        return processed

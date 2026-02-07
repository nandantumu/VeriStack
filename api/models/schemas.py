"""Pydantic schemas for API requests and responses."""

from datetime import datetime
from typing import List, Optional, Dict, Any
from uuid import UUID
from pydantic import BaseModel, Field


class DocumentCreate(BaseModel):
    filename: str
    file_path: str
    file_size: Optional[int] = None


class DocumentResponse(BaseModel):
    id: UUID
    filename: str
    file_path: str
    status: str
    created_at: datetime
    updated_at: datetime
    file_size: Optional[int] = None
    page_count: Optional[int] = None
    title: Optional[str] = None
    authors: Optional[List[str]] = None
    venue: Optional[str] = None
    publication_month: Optional[int] = None
    publication_year: Optional[int] = None
    tags: List[str] = Field(default_factory=list)
    
    # Zotero integration fields
    zotero_key: Optional[str] = None
    zotero_library_id: Optional[str] = None
    zotero_version: Optional[int] = None
    
    # Enhanced metadata fields
    doi: Optional[str] = None
    abstract: Optional[str] = None
    item_type: Optional[str] = None

    class Config:
        from_attributes = True


class DocumentUpdate(BaseModel):
    title: Optional[str] = None
    authors: Optional[List[str]] = None
    venue: Optional[str] = None
    publication_month: Optional[int] = None
    publication_year: Optional[int] = None
    doi: Optional[str] = None
    abstract: Optional[str] = None
    item_type: Optional[str] = None


class TagUpdate(BaseModel):
    tags: List[str]


class ChunkResponse(BaseModel):
    id: UUID
    document_id: UUID
    chunk_index: int
    page_start: int
    page_end: int
    text_preview: Optional[str] = None
    text_length: Optional[int] = None
    created_at: datetime

    class Config:
        from_attributes = True


class ChatMessage(BaseModel):
    message: str
    conversation_id: Optional[str] = None
    conversation_history: Optional[List[dict]] = (
        None  # [{"role": "user"|"assistant", "content": "..."}]
    )


class ChatResponse(BaseModel):
    response: str
    sources: List[dict] = Field(default_factory=list)
    conversation_id: Optional[str] = None


class HealthResponse(BaseModel):
    status: str
    services: dict


class ProgressResponse(BaseModel):
    stage: str  # "parsing", "chunking", "embedding", "completed", "failed"
    progress: float  # 0.0 to 1.0
    current: Optional[int] = None  # Current chunk/page number
    total: Optional[int] = None  # Total chunks/pages
    message: Optional[str] = None  # Human-readable message
    error: Optional[str] = None  # Error message if failed


class ZoteroItemResponse(BaseModel):
    """Zotero item metadata response."""
    key: str
    version: int
    title: Optional[str] = None
    authors: List[str] = Field(default_factory=list)
    venue: Optional[str] = None
    year: Optional[int] = None
    doi: Optional[str] = None
    abstract: Optional[str] = None
    item_type: Optional[str] = None
    tags: List[str] = Field(default_factory=list)
    has_pdf: bool = False
    exists_in_veristack: bool = False
    veristack_document_id: Optional[UUID] = None


class ZoteroImportRequest(BaseModel):
    """Request to import a Zotero item."""
    item_key: str
    update_if_exists: bool = False


class ZoteroImportBatchRequest(BaseModel):
    """Request to import multiple Zotero items."""
    item_keys: List[str]
    update_if_exists: bool = False


class ZoteroImportResponse(BaseModel):
    """Response from Zotero import."""
    document_id: UUID
    item_key: str
    status: str  # "imported", "updated", "already_exists"
    message: Optional[str] = None


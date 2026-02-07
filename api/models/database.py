"""Database models using SQLAlchemy."""

from datetime import datetime
from uuid import UUID, uuid4
from sqlalchemy import Column, String, Integer, BigInteger, Text, ForeignKey, DateTime, func, UniqueConstraint
from sqlalchemy.types import TypeDecorator, CHAR, JSON
from sqlalchemy.dialects.postgresql import UUID as PGUUID, JSONB
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import relationship


class GUID(TypeDecorator):
    """Platform-independent GUID type. Uses native UUID on PostgreSQL, CHAR(32) on SQLite."""

    impl = CHAR
    cache_ok = True

    def load_dialect_impl(self, dialect):
        if dialect.name == "postgresql":
            return dialect.type_descriptor(PGUUID(as_uuid=True))
        return dialect.type_descriptor(CHAR(32))

    def process_bind_param(self, value, dialect):
        if value is None:
            return value
        if dialect.name == "postgresql":
            return value
        if isinstance(value, UUID):
            return value.hex
        return str(value).replace("-", "")

    def process_result_value(self, value, dialect):
        if value is None:
            return value
        if isinstance(value, UUID):
            return value
        return UUID(value) if len(value) == 32 else UUID(hex=value)


class JSONBCompat(TypeDecorator):
    """JSON column: JSONB on PostgreSQL, JSON on SQLite (for tests)."""

    impl = JSON
    cache_ok = True

    def load_dialect_impl(self, dialect):
        if dialect.name == "postgresql":
            return dialect.type_descriptor(JSONB())
        return dialect.type_descriptor(JSON())


Base = declarative_base()


class Document(Base):
    __tablename__ = "documents"

    id = Column(GUID(), primary_key=True, default=uuid4)
    filename = Column(String(255), nullable=False)
    file_path = Column(String(512), nullable=False)
    status = Column(String(50), nullable=False, default="pending")
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())
    file_size = Column(BigInteger)
    page_count = Column(Integer)
    title = Column(Text)
    authors = Column(JSONBCompat)
    venue = Column(String(255))
    publication_month = Column(Integer)
    publication_year = Column(Integer)
    tags = Column(JSONBCompat, default=[])
    
    # Zotero integration fields
    zotero_key = Column(String(255))
    zotero_library_id = Column(String(255))
    zotero_version = Column(Integer)
    
    # Enhanced metadata fields
    doi = Column(String(255))
    abstract = Column(Text)
    item_type = Column(String(100))

    chunks = relationship("Chunk", back_populates="document", cascade="all, delete-orphan")
    jobs = relationship("IngestionJob", back_populates="document", cascade="all, delete-orphan")


class Chunk(Base):
    __tablename__ = "chunks"

    id = Column(GUID(), primary_key=True, default=uuid4)
    document_id = Column(GUID(), ForeignKey("documents.id", ondelete="CASCADE"), nullable=False)
    chunk_index = Column(Integer, nullable=False)
    page_start = Column(Integer, nullable=False)
    page_end = Column(Integer, nullable=False)
    text_preview = Column(Text)
    text_length = Column(Integer)
    enriched_metadata = Column(JSONBCompat)  # Store enriched content metadata (code, formulas, pictures)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    document = relationship("Document", back_populates="chunks")

    __table_args__ = (
        UniqueConstraint('document_id', 'chunk_index', name='uq_chunks_document_chunk'),
    )


class IngestionJob(Base):
    __tablename__ = "ingestion_jobs"

    id = Column(GUID(), primary_key=True, default=uuid4)
    document_id = Column(GUID(), ForeignKey("documents.id", ondelete="CASCADE"), nullable=False)
    status = Column(String(50), nullable=False, default="pending")
    attempts = Column(Integer, nullable=False, default=0)
    max_attempts = Column(Integer, nullable=False, default=3)
    error_message = Column(Text)
    progress = Column(JSONBCompat)  # Store progress info: {"stage": str, "progress": float, "current": int, "total": int, "message": str}
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    started_at = Column(DateTime(timezone=True))
    heartbeat_at = Column(DateTime(timezone=True))
    completed_at = Column(DateTime(timezone=True))

    document = relationship("Document", back_populates="jobs")

"""Configuration management for the API."""

import os
from typing import Optional


class Settings:
    """Application settings loaded from environment variables."""
    
    # File storage
    PDF_STORAGE_PATH: str = os.getenv("PDF_STORAGE_PATH", "/data/pdfs")
    
    # Qdrant configuration
    QDRANT_HOST: str = os.getenv("QDRANT_HOST", "localhost")
    QDRANT_PORT: str = os.getenv("QDRANT_PORT", "6333")
    QDRANT_URL: str = ""  # Will be set after instantiation
    QDRANT_COLLECTION: str = os.getenv(
        "QDRANT_COLLECTION", 
        os.getenv("QDRANT_COLLECTION_NAME", "documents")
    )
    
    # Service URLs
    EMBED_URL: str = os.getenv(
        "EMBED_SERVICE_URL", 
        os.getenv("EMBED_URL", "http://localhost:8080")
    )
    OLLAMA_URL: str = os.getenv(
        "LLM_SERVICE_URL", 
        os.getenv("OLLAMA_URL", "http://localhost:11434")
    )
    
    # Model configuration
    LLM_MODEL: str = os.getenv("LLM_MODEL", "qwen2.5:14b")
    
    # Embedding dimension fallback
    EMBEDDING_DIMENSION: Optional[int] = None
    _embedding_dimension_str = os.getenv("EMBEDDING_DIMENSION")
    if _embedding_dimension_str:
        try:
            EMBEDDING_DIMENSION = int(_embedding_dimension_str)
        except ValueError:
            pass


settings = Settings()

# Set QDRANT_URL after Settings is instantiated
if not os.getenv("QDRANT_URL"):
    settings.QDRANT_URL = f"http://{settings.QDRANT_HOST}:{settings.QDRANT_PORT}"
else:
    settings.QDRANT_URL = os.getenv("QDRANT_URL")

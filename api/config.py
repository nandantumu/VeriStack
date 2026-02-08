"""Configuration management for the API."""

import os
from typing import Optional


def _read_secret_or_env(
    env_var: str, secret_path: Optional[str] = None
) -> Optional[str]:
    """Read from Docker secret file if it exists, otherwise from environment variable."""
    # First try to read from secret file if path is provided
    if secret_path and os.path.exists(secret_path):
        try:
            with open(secret_path, "r") as f:
                value = f.read().strip()
                if value:
                    return value
        except Exception:
            pass

    # Fallback to environment variable
    env_value = os.getenv(env_var)

    # If env value is a path to a secret file, read it
    if env_value and env_value.startswith("/run/secrets/"):
        if os.path.exists(env_value):
            try:
                with open(env_value, "r") as f:
                    return f.read().strip()
            except Exception:
                pass

    return env_value


class Settings:
    """Application settings loaded from environment variables."""

    # File storage
    PDF_STORAGE_PATH: str = os.getenv("PDF_STORAGE_PATH", "/data/pdfs")
    MARKDOWN_STORAGE_PATH: str = os.getenv("MARKDOWN_STORAGE_PATH", "/data/markdown")

    # Qdrant configuration
    QDRANT_HOST: str = os.getenv("QDRANT_HOST", "localhost")
    QDRANT_PORT: str = os.getenv("QDRANT_PORT", "6333")
    QDRANT_URL: str = ""  # Will be set after instantiation
    QDRANT_COLLECTION: str = os.getenv(
        "QDRANT_COLLECTION", os.getenv("QDRANT_COLLECTION_NAME", "documents")
    )

    # Service URLs
    EMBED_URL: str = os.getenv(
        "EMBED_SERVICE_URL", os.getenv("EMBED_URL", "http://localhost:8080")
    )
    OLLAMA_URL: str = os.getenv(
        "LLM_SERVICE_URL", os.getenv("OLLAMA_URL", "http://localhost:11434")
    )

    # Model configuration
    LLM_MODEL: str = os.getenv("LLM_MODEL", "qwen2.5:14b")

    # Zotero configuration
    ZOTERO_API_KEY: Optional[str] = _read_secret_or_env("ZOTERO_API_KEY")
    ZOTERO_LIBRARY_ID: Optional[str] = _read_secret_or_env("ZOTERO_LIBRARY_ID")
    ZOTERO_LIBRARY_TYPE: str = os.getenv("ZOTERO_LIBRARY_TYPE", "user")
    ZOTERO_LIBRARY_LOCAL: bool = os.getenv("ZOTERO_LIBRARY_LOCAL", "True").lower() in (
        "true",
        "1",
        "yes",
    )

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

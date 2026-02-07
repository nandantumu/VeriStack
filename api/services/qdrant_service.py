"""Qdrant collection management service."""

from typing import Optional
from qdrant_client import QdrantClient
from qdrant_client.models import Distance, VectorParams, SparseVectorParams, SparseIndexParams, Modifier
from config import settings
from constants import EMBED_DIMENSION_PROBE_TIMEOUT
import httpx
import logging

logger = logging.getLogger(__name__)


class QdrantService:
    """Service for Qdrant collection management."""
    
    def __init__(self, qdrant_client: QdrantClient):
        self.qdrant = qdrant_client
        self.collection_name = settings.QDRANT_COLLECTION
    
    def _resolve_embedding_dimension(self) -> Optional[int]:
        """Get embedding dimension from embed service; fallback to env or None."""
        try:
            with httpx.Client(timeout=EMBED_DIMENSION_PROBE_TIMEOUT) as client:
                response = client.post(
                    f"{settings.EMBED_URL}/embed",
                    json={"texts": ["dimension-probe"]},
                )
                if response.status_code == 200:
                    dim = response.json().get("dimension")
                    if isinstance(dim, int) and dim > 0:
                        return dim
        except Exception as e:
            logger.debug(f"Could not probe embedding dimension: {e}")
        
        return settings.EMBEDDING_DIMENSION
    
    def ensure_collection_exists(self) -> None:
        """Ensure Qdrant collection exists with correct configuration."""
        try:
            collections = self.qdrant.get_collections().collections
            collection_names = [c.name for c in collections]
            
            if self.collection_name not in collection_names:
                embedding_dim = self._resolve_embedding_dimension()
                if embedding_dim is not None:
                    self.qdrant.create_collection(
                        collection_name=self.collection_name,
                        vectors_config={
                            "dense": VectorParams(
                                size=embedding_dim,
                                distance=Distance.COSINE,
                            )
                        },
                        sparse_vectors_config={
                            "bm25": SparseVectorParams(
                                index=SparseIndexParams(
                                    full_scan_threshold=10000,
                                ),
                                modifier=Modifier.IDF,
                            )
                        },
                    )
                    logger.info(
                        f"Created Qdrant collection '{self.collection_name}' "
                        f"with dense dimension {embedding_dim} and BM25 sparse vector"
                    )
                else:
                    logger.warning(
                        f"Qdrant collection '{self.collection_name}' not created "
                        "(embed service unreachable); will be created on first ingestion"
                    )
            else:
                try:
                    self.qdrant.update_collection(
                        collection_name=self.collection_name,
                        sparse_vectors_config={
                            "bm25": SparseVectorParams(
                                index=SparseIndexParams(
                                    full_scan_threshold=10000,
                                ),
                                modifier=Modifier.IDF,
                            )
                        },
                    )
                    logger.info(
                        f"Ensured BM25 sparse vector config for '{self.collection_name}'"
                    )
                except Exception as update_error:
                    logger.warning(
                        "Could not update collection to add BM25 sparse vector. "
                        "A full re-create/re-ingest may be required. "
                        f"Reason: {update_error}"
                    )
                logger.info(f"Qdrant collection '{self.collection_name}' already exists")
        except Exception as e:
            logger.warning(f"Could not ensure collection exists: {e}")

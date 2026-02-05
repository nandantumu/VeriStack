"""Health check service for monitoring service status."""

from typing import Dict
from sqlalchemy.orm import Session
from qdrant_client import QdrantClient
from config import settings
from constants import HEALTH_CHECK_TIMEOUT
import httpx
import logging

logger = logging.getLogger(__name__)


class HealthService:
    """Service for health checks."""
    
    def __init__(self, qdrant_client: QdrantClient):
        self.qdrant = qdrant_client
    
    async def check_database(self, db: Session) -> str:
        """Check database health."""
        try:
            db.execute("SELECT 1")
            return "healthy"
        except Exception as e:
            logger.error(f"Database health check failed: {e}")
            return "unhealthy"
    
    def check_qdrant(self) -> str:
        """Check Qdrant health."""
        try:
            self.qdrant.get_collections()
            return "healthy"
        except Exception as e:
            logger.error(f"Qdrant health check failed: {e}")
            return "unhealthy"
    
    async def check_embed_service(self) -> str:
        """Check embed service health."""
        try:
            async with httpx.AsyncClient() as client:
                response = await client.get(
                    f"{settings.EMBED_URL}/health", 
                    timeout=HEALTH_CHECK_TIMEOUT
                )
                if response.status_code == 200:
                    return "healthy"
                return "unhealthy"
        except Exception as e:
            logger.error(f"Embed service health check failed: {e}")
            return "unhealthy"
    
    async def check_ollama(self) -> str:
        """Check Ollama health."""
        try:
            async with httpx.AsyncClient() as client:
                response = await client.get(
                    f"{settings.OLLAMA_URL}/api/tags", 
                    timeout=HEALTH_CHECK_TIMEOUT
                )
                if response.status_code == 200:
                    return "healthy"
                return "unhealthy"
        except Exception as e:
            logger.error(f"Ollama health check failed: {e}")
            return "unhealthy"
    
    async def check_all_services(self, db: Session) -> Dict[str, str]:
        """Check all services and return their status."""
        return {
            "database": await self.check_database(db),
            "qdrant": self.check_qdrant(),
            "embed": await self.check_embed_service(),
            "ollama": await self.check_ollama()
        }

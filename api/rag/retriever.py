"""RAG retrieval and reranking."""

import os
from typing import List, Dict
from qdrant_client import QdrantClient
from qdrant_client.models import Filter, FieldCondition, MatchValue
import httpx


class RAGRetriever:
    """Retrieve and rerank documents for RAG."""
    
    def __init__(
        self,
        qdrant_client: QdrantClient,
        embed_url: str,
        collection_name: str = "documents"
    ):
        self.qdrant = qdrant_client
        self.embed_url = embed_url
        self.collection_name = collection_name
    
    async def _embed_query(self, query: str) -> List[float]:
        """Embed a query string."""
        async with httpx.AsyncClient() as client:
            response = await client.post(
                f"{self.embed_url}/embed",
                json={"texts": [query]},
                timeout=30.0
            )
            response.raise_for_status()
            data = response.json()
            return data["embeddings"][0]
    
    async def _rerank(self, query: str, passages: List[str], top_k: int = 5) -> List[Dict]:
        """Rerank passages given a query."""
        async with httpx.AsyncClient() as client:
            response = await client.post(
                f"{self.embed_url}/rerank",
                json={
                    "query": query,
                    "passages": passages,
                    "top_k": top_k
                },
                timeout=60.0
            )
            response.raise_for_status()
            data = response.json()
            return data["results"]
    
    async def retrieve(self, query: str, top_k: int = 20, rerank_top_n: int = 5) -> List[Dict]:
        """
        Retrieve and rerank documents for a query.
        
        Args:
            query: User query
            top_k: Number of initial candidates to retrieve
            rerank_top_n: Number of top results after reranking
        
        Returns:
            List of dicts with "text", "page_start", "page_end", "filename", "score"
        """
        # Embed query
        query_vector = await self._embed_query(query)
        
        # Search in Qdrant (query_points is the correct API in qdrant-client 1.7+)
        try:
            response = self.qdrant.query_points(
                collection_name=self.collection_name,
                query=query_vector,
                limit=top_k
            )
            search_results = response.points
        except Exception as e:
            # Handle case where collection doesn't exist or other Qdrant errors
            error_msg = str(e)
            if "404" in error_msg or "not found" in error_msg.lower():
                raise ValueError(f"Collection '{self.collection_name}' does not exist in Qdrant. Please upload and process documents first.")
            raise
        
        # Extract passages and metadata
        passages = []
        passage_metadata = []
        
        for result in search_results:
            payload = result.payload
            passages.append(payload.get("text", ""))
            passage_metadata.append({
                "text": payload.get("text", ""),
                "page_start": payload.get("page_start", 0),
                "page_end": payload.get("page_end", 0),
                "filename": payload.get("filename", "unknown"),
                "score": result.score
            })
        
        if not passages:
            return []
        
        # Rerank
        rerank_results = await self._rerank(query, passages, top_k=rerank_top_n)
        
        # Map reranked results back to metadata
        final_results = []
        for rerank_result in rerank_results:
            idx = rerank_result["index"]
            if idx < len(passage_metadata):
                metadata = passage_metadata[idx].copy()
                metadata["score"] = rerank_result["score"]
                final_results.append(metadata)
        
        return final_results

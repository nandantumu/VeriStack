"""RAG retrieval and reranking."""

import logging
from typing import List, Dict, Tuple
from qdrant_client import QdrantClient
from qdrant_client.models import Document
import httpx

logger = logging.getLogger(__name__)

class RAGRetriever:
    """Retrieve and rerank documents for RAG."""
    
    def __init__(
        self,
        qdrant_client: QdrantClient,
        embed_url: str,
        collection_name: str = "documents",
        hybrid_enabled: bool = True,
        hybrid_alpha: float = 0.6,
        bm25_k1: float = 1.5,
        bm25_b: float = 0.75,
        hybrid_candidate_multiplier: int = 4,
        dense_vector_name: str = "dense",
        bm25_vector_name: str = "bm25",
        bm25_model_name: str = "Qdrant/bm25",
    ):
        self.qdrant = qdrant_client
        self.embed_url = embed_url
        self.collection_name = collection_name
        self.hybrid_enabled = hybrid_enabled
        self.hybrid_alpha = hybrid_alpha
        self.bm25_k1 = bm25_k1
        self.bm25_b = bm25_b
        self.hybrid_candidate_multiplier = max(1, hybrid_candidate_multiplier)
        self.dense_vector_name = dense_vector_name
        self.bm25_vector_name = bm25_vector_name
        self.bm25_model_name = bm25_model_name
        self._bm25_available = True
    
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

    @staticmethod
    def _normalize_scores(scores: List[float]) -> List[float]:
        if not scores:
            return []
        min_score = min(scores)
        max_score = max(scores)
        if max_score - min_score < 1e-9:
            return [0.0 for _ in scores]
        return [(score - min_score) / (max_score - min_score) for score in scores]

    def _dense_query_points(self, query_vector: List[float], limit: int):
        try:
            return self.qdrant.query_points(
                collection_name=self.collection_name,
                query=query_vector,
                using=self.dense_vector_name,
                limit=limit,
                with_payload=True,
            )
        except Exception:
            return self.qdrant.query_points(
                collection_name=self.collection_name,
                query=query_vector,
                limit=limit,
                with_payload=True,
            )

    def _bm25_query_points(self, query: str, limit: int):
        document_query = Document(text=query, model=self.bm25_model_name)
        return self.qdrant.query_points(
            collection_name=self.collection_name,
            query=document_query,
            using=self.bm25_vector_name,
            limit=limit,
            with_payload=True,
        )

    @staticmethod
    def _merge_results(
        dense_results: List[Tuple[Dict, float]],
        bm25_results: List[Tuple[Dict, float]],
        alpha: float,
        top_k: int,
    ) -> List[Dict]:
        dense_scores = [score for _, score in dense_results]
        bm25_scores = [score for _, score in bm25_results]

        norm_dense = RAGRetriever._normalize_scores(dense_scores)
        norm_bm25 = RAGRetriever._normalize_scores(bm25_scores)

        by_id = {}
        for (meta, _), dense_score in zip(dense_results, norm_dense):
            doc_id = meta.get("id")
            by_id[doc_id] = {"meta": meta, "dense": dense_score, "bm25": 0.0}

        for (meta, _), bm25_score in zip(bm25_results, norm_bm25):
            doc_id = meta.get("id")
            if doc_id in by_id:
                by_id[doc_id]["bm25"] = bm25_score
            else:
                by_id[doc_id] = {"meta": meta, "dense": 0.0, "bm25": bm25_score}

        merged = []
        for item in by_id.values():
            score = alpha * item["dense"] + (1 - alpha) * item["bm25"]
            meta = item["meta"]
            meta["hybrid_score"] = score
            merged.append(meta)

        merged.sort(key=lambda m: m.get("hybrid_score", 0.0), reverse=True)
        return merged[:top_k]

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
        # Embed query for dense retrieval
        query_vector = await self._embed_query(query)
        
        # Search in Qdrant (query_points is the correct API in qdrant-client 1.7+)
        try:
            candidate_limit = max(top_k, top_k * self.hybrid_candidate_multiplier)
            dense_response = self._dense_query_points(query_vector, candidate_limit)
            dense_results = dense_response.points
        except Exception as e:
            # Handle case where collection doesn't exist or other Qdrant errors
            error_msg = str(e)
            if "404" in error_msg or "not found" in error_msg.lower():
                raise ValueError(f"Collection '{self.collection_name}' does not exist in Qdrant. Please upload and process documents first.")
            raise
        
        def _extract(result):
            payload = result.payload or {}
            return {
                "id": str(result.id),
                "text": payload.get("text", ""),
                "page_start": payload.get("page_start", 0),
                "page_end": payload.get("page_end", 0),
                "filename": payload.get("filename", "unknown"),
                "score": result.score,
            }

        dense_meta = [(_extract(result), result.score) for result in dense_results]
        passages = [meta["text"] for meta, _ in dense_meta]
        passage_metadata = [meta for meta, _ in dense_meta]
        
        if not passages:
            return []

        if self.hybrid_enabled and self._bm25_available:
            try:
                bm25_response = self._bm25_query_points(query, candidate_limit)
                bm25_results = bm25_response.points
                bm25_meta = [(_extract(result), result.score) for result in bm25_results]

                alpha = min(max(self.hybrid_alpha, 0.0), 1.0)
                merged = self._merge_results(dense_meta, bm25_meta, alpha, top_k)
                passages = [meta["text"] for meta in merged]
                passage_metadata = merged
            except Exception as e:
                self._bm25_available = False
                logger.warning(
                    "BM25 query failed; falling back to dense-only retrieval. "
                    f"Reason: {e}"
                )
        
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

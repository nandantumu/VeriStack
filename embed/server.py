"""Embedding and reranking service."""

import os
from typing import List
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel
from sentence_transformers import SentenceTransformer, CrossEncoder
import numpy as np

app = FastAPI(title="VeriStack Embedding Service")

# Model names from environment
EMBED_MODEL_NAME = os.getenv("MODEL_NAME", "BAAI/bge-small-en-v1.5")
RERANK_MODEL_NAME = os.getenv("RERANK_MODEL_NAME", "BAAI/bge-reranker-base")

# Load models (lazy loading on first request)
embed_model = None
rerank_model = None


def get_embed_model():
    """Lazy load embedding model."""
    global embed_model
    if embed_model is None:
        print(f"Loading embedding model: {EMBED_MODEL_NAME}")
        embed_model = SentenceTransformer(EMBED_MODEL_NAME)
        print("Embedding model loaded")
    return embed_model


def get_rerank_model():
    """Lazy load reranking model."""
    global rerank_model
    if rerank_model is None:
        print(f"Loading reranking model: {RERANK_MODEL_NAME}")
        rerank_model = CrossEncoder(RERANK_MODEL_NAME)
        print("Reranking model loaded")
    return rerank_model


class EmbedRequest(BaseModel):
    texts: List[str]


class EmbedResponse(BaseModel):
    embeddings: List[List[float]]
    dimension: int


class RerankRequest(BaseModel):
    query: str
    passages: List[str]
    top_k: int = 5


class RerankResponse(BaseModel):
    results: List[dict]  # [{"index": int, "score": float, "text": str}]


@app.get("/health")
async def health():
    """Health check endpoint."""
    return {"status": "healthy"}


@app.post("/embed", response_model=EmbedResponse)
async def embed(request: EmbedRequest):
    """Embed a list of texts."""
    if not request.texts:
        raise HTTPException(status_code=400, detail="Texts list cannot be empty")
    
    try:
        model = get_embed_model()
        embeddings = model.encode(request.texts, convert_to_numpy=True, normalize_embeddings=True)
        dimension = embeddings.shape[1]
        
        return EmbedResponse(
            embeddings=embeddings.tolist(),
            dimension=dimension
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Embedding error: {str(e)}")


@app.post("/rerank", response_model=RerankResponse)
async def rerank(request: RerankRequest):
    """Rerank passages given a query."""
    if not request.query or not request.passages:
        raise HTTPException(status_code=400, detail="Query and passages cannot be empty")
    
    try:
        model = get_rerank_model()
        
        # Create query-passage pairs
        pairs = [[request.query, passage] for passage in request.passages]
        
        # Get scores
        scores = model.predict(pairs)
        
        # Get top-k indices
        top_k = min(request.top_k, len(request.passages))
        top_indices = np.argsort(scores)[::-1][:top_k]
        
        results = [
            {
                "index": int(idx),
                "score": float(scores[idx]),
                "text": request.passages[idx]
            }
            for idx in top_indices
        ]
        
        return RerankResponse(results=results)
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Reranking error: {str(e)}")


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8080)

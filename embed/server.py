"""Embedding and reranking service."""

import logging
import os
import time
from typing import List
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel
from sentence_transformers import SentenceTransformer, CrossEncoder
import numpy as np

# Configure logging: level from env, verbose by default for debugging
LOG_LEVEL = os.getenv("LOG_LEVEL", "DEBUG").upper()
logging.basicConfig(
    level=getattr(logging, LOG_LEVEL, logging.INFO),
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)
logger = logging.getLogger("embed")

app = FastAPI(title="VeriStack Embedding Service")

# Model names from environment
EMBED_MODEL_NAME = os.getenv("EMBEDDING_MODEL", "BAAI/bge-small-en-v1.5")
RERANK_MODEL_NAME = os.getenv("RERANKER_MODEL", "BAAI/bge-reranker-base")

# Cache directory from environment (defaults to /cache/huggingface for Docker volume)
# This ensures models are cached in the persistent volume
CACHE_DIR = os.getenv("HF_HOME", os.getenv("TRANSFORMERS_CACHE", "/cache/huggingface"))

# Ensure cache directory exists
os.makedirs(CACHE_DIR, exist_ok=True)
logger.info("Using cache directory: %s", CACHE_DIR)

# Load models (lazy loading on first request)
embed_model = None
rerank_model = None


def get_embed_model():
    """Lazy load embedding model."""
    global embed_model
    if embed_model is None:
        logger.info("Loading embedding model: %s (cache_dir=%s)", EMBED_MODEL_NAME, CACHE_DIR)
        t0 = time.perf_counter()
        # Explicitly set cache_folder to ensure models are cached in the volume
        embed_model = SentenceTransformer(EMBED_MODEL_NAME, cache_folder=CACHE_DIR)
        logger.info("Embedding model loaded in %.2fs", time.perf_counter() - t0)
    return embed_model


def get_rerank_model():
    """Lazy load reranking model."""
    global rerank_model
    if rerank_model is None:
        logger.info("Loading reranking model: %s (cache_dir=%s)", RERANK_MODEL_NAME, CACHE_DIR)
        t0 = time.perf_counter()
        # Explicitly set cache_folder to ensure models are cached in the volume
        # CrossEncoder may not support cache_folder, so we rely on env vars as fallback
        try:
            rerank_model = CrossEncoder(RERANK_MODEL_NAME, cache_folder=CACHE_DIR)
        except TypeError:
            # If cache_folder is not supported, fall back to environment variables
            logger.warning("CrossEncoder doesn't support cache_folder, using environment variables")
            rerank_model = CrossEncoder(RERANK_MODEL_NAME)
        logger.info("Reranking model loaded in %.2fs", time.perf_counter() - t0)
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
    logger.debug("Health check requested")
    return {"status": "healthy"}


@app.post("/embed", response_model=EmbedResponse)
async def embed(request: EmbedRequest):
    """Embed a list of texts."""
    num_texts = len(request.texts) if request.texts else 0
    logger.info("POST /embed: request with %d text(s)", num_texts)
    if not request.texts:
        logger.warning("POST /embed: rejected empty texts list")
        raise HTTPException(status_code=400, detail="Texts list cannot be empty")

    try:
        model = get_embed_model()
        t0 = time.perf_counter()
        embeddings = model.encode(request.texts, convert_to_numpy=True, normalize_embeddings=True)
        elapsed = time.perf_counter() - t0
        dimension = embeddings.shape[1]
        logger.info(
            "POST /embed: encoded %d text(s) -> dimension=%d in %.3fs (%.0f ms/text)",
            num_texts, dimension, elapsed, (elapsed * 1000 / num_texts) if num_texts else 0,
        )
        logger.debug("POST /embed: first text length=%d, first embedding norm ~%.4f",
                    len(request.texts[0]) if request.texts else 0,
                    float(np.linalg.norm(embeddings[0])) if len(embeddings) else 0)
        return EmbedResponse(
            embeddings=embeddings.tolist(),
            dimension=dimension
        )
    except Exception as e:
        logger.exception("POST /embed: embedding error: %s", e)
        raise HTTPException(status_code=500, detail=f"Embedding error: {str(e)}")


@app.post("/rerank", response_model=RerankResponse)
async def rerank(request: RerankRequest):
    """Rerank passages given a query."""
    num_passages = len(request.passages) if request.passages else 0
    logger.info("POST /rerank: query length=%d, %d passage(s), top_k=%d",
                len(request.query or ""), num_passages, request.top_k)
    if not request.query or not request.passages:
        logger.warning("POST /rerank: rejected empty query or passages")
        raise HTTPException(status_code=400, detail="Query and passages cannot be empty")

    try:
        model = get_rerank_model()
        pairs = [[request.query, passage] for passage in request.passages]
        t0 = time.perf_counter()
        # Some models (including certain Qwen rerankers) do not define a padding token,
        # which causes a runtime error for batch sizes > 1 inside the HF layers.
        # Force batch_size=1 here to avoid that error; this is typically fast enough
        # for the small top_k values we use.
        scores = model.predict(pairs, batch_size=1)
        elapsed = time.perf_counter() - t0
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
        logger.info("POST /rerank: scored %d pairs in %.3fs, returning top %d",
                    num_passages, elapsed, top_k)
        logger.debug("POST /rerank: top score=%.4f", float(scores[top_indices[0]]) if top_indices.size else 0)
        return RerankResponse(results=results)
    except Exception as e:
        logger.exception("POST /rerank: error: %s", e)
        raise HTTPException(status_code=500, detail=f"Reranking error: {str(e)}")


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8080)

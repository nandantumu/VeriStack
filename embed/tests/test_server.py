"""Tests for embed service HTTP API: /health, /embed, /rerank."""

import numpy as np
import pytest
from fastapi.testclient import TestClient

# Client fixture from conftest (uses patched server.app)


class TestHealth:
    """Tests for GET /health."""

    def test_health_returns_200(self, client: TestClient):
        response = client.get("/health")
        assert response.status_code == 200
        assert response.json() == {"status": "healthy"}


class TestEmbed:
    """Tests for POST /embed."""

    def test_embed_empty_texts_returns_400(self, client: TestClient):
        response = client.post("/embed", json={"texts": []})
        assert response.status_code == 400
        assert "cannot be empty" in response.json()["detail"].lower()

    def test_embed_single_text_returns_embedding(self, client: TestClient):
        response = client.post("/embed", json={"texts": ["hello world"]})
        assert response.status_code == 200
        data = response.json()
        assert "embeddings" in data
        assert "dimension" in data
        assert len(data["embeddings"]) == 1
        assert len(data["embeddings"][0]) == data["dimension"]
        assert data["dimension"] == 384

    def test_embed_multiple_texts_returns_same_count(self, client: TestClient):
        texts = ["first", "second", "third"]
        response = client.post("/embed", json={"texts": texts})
        assert response.status_code == 200
        data = response.json()
        assert len(data["embeddings"]) == 3
        assert data["dimension"] == 384
        for i, emb in enumerate(data["embeddings"]):
            assert len(emb) == 384
            # Normalized: norm ~1
            norm = np.linalg.norm(emb)
            assert 0.99 <= norm <= 1.01

    def test_embed_response_shape_and_normalization(self, client: TestClient):
        response = client.post("/embed", json={"texts": ["online conformal prediction"]})
        assert response.status_code == 200
        data = response.json()
        emb = np.array(data["embeddings"][0], dtype=np.float32)
        assert emb.shape == (384,)
        assert np.allclose(np.linalg.norm(emb), 1.0, atol=1e-5)

    def test_embed_missing_body_returns_422(self, client: TestClient):
        response = client.post("/embed", json={})
        assert response.status_code == 422


class TestRerank:
    """Tests for POST /rerank."""

    def test_rerank_empty_query_returns_400(self, client: TestClient):
        response = client.post(
            "/rerank",
            json={"query": "", "passages": ["a passage"], "top_k": 5},
        )
        assert response.status_code == 400
        assert "cannot be empty" in response.json()["detail"].lower()

    def test_rerank_empty_passages_returns_400(self, client: TestClient):
        response = client.post(
            "/rerank",
            json={"query": "test query", "passages": [], "top_k": 5},
        )
        assert response.status_code == 400

    def test_rerank_returns_top_k_results(self, client: TestClient):
        response = client.post(
            "/rerank",
            json={
                "query": "conformal prediction",
                "passages": ["passage one", "passage two", "passage three"],
                "top_k": 2,
            },
        )
        assert response.status_code == 200
        data = response.json()
        assert "results" in data
        assert len(data["results"]) == 2
        for r in data["results"]:
            assert "index" in r
            assert "score" in r
            assert "text" in r
            assert r["text"] in ["passage one", "passage two", "passage three"]

    def test_rerank_top_k_larger_than_passages_capped(self, client: TestClient):
        response = client.post(
            "/rerank",
            json={
                "query": "test",
                "passages": ["only one passage"],
                "top_k": 10,
            },
        )
        assert response.status_code == 200
        assert len(response.json()["results"]) == 1

    def test_rerank_default_top_k(self, client: TestClient):
        response = client.post(
            "/rerank",
            json={
                "query": "test",
                "passages": ["a", "b", "c", "d", "e", "f"],
            },
        )
        assert response.status_code == 200
        # default top_k=5
        assert len(response.json()["results"]) == 5

    def test_rerank_missing_body_returns_422(self, client: TestClient):
        response = client.post("/rerank", json={})
        assert response.status_code == 422

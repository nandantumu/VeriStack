"""Pytest fixtures for embed service tests. Mocks models to avoid loading real weights."""

import sys
from unittest.mock import MagicMock, patch

import numpy as np
import pytest

# Allow importing server without sentence_transformers (e.g. when running from api venv)
if "sentence_transformers" not in sys.modules:
    fake_st = MagicMock()
    fake_st.SentenceTransformer = MagicMock()
    fake_st.CrossEncoder = MagicMock()
    sys.modules["sentence_transformers"] = fake_st


@pytest.fixture(autouse=True)
def mock_embed_model():
    """Mock embedding model: encode() returns normalized vectors of dimension 384."""
    mock = MagicMock()
    def encode(texts, convert_to_numpy=True, normalize_embeddings=True):
        n = len(texts)
        rng = np.random.default_rng(42)
        emb = rng.standard_normal((n, 384)).astype(np.float32)
        if normalize_embeddings:
            emb = emb / np.linalg.norm(emb, axis=1, keepdims=True)
        return emb
    mock.encode.side_effect = encode
    with patch("server.get_embed_model", return_value=mock):
        yield mock


@pytest.fixture(autouse=True)
def mock_rerank_model():
    """Mock rerank model: predict() returns descending scores for passage order."""
    mock = MagicMock()
    def predict(pairs):
        n = len(pairs)
        return np.linspace(1.0, 0.0, n, dtype=np.float32)
    mock.predict.side_effect = predict
    with patch("server.get_rerank_model", return_value=mock):
        yield mock


@pytest.fixture
def client():
    """FastAPI test client. Must be imported after patches so app uses mocks."""
    from fastapi.testclient import TestClient
    from server import app
    return TestClient(app)

"""Test configuration.

Tests run against a real embedded Qdrant (local mode), the real ingestion
pipeline and real (small, CPU) models:
  dense    – WordLlama (weights ship in the pip wheel)
  sparse   – built-in BM25 encoder (same scheme as FastEmbed Qdrant/bm25)
  reranker – fallback interaction reranker
so the suite needs no GPU, no paid API and no running services.
"""

import os
import shutil
import tempfile
from pathlib import Path

_TMP = Path(tempfile.mkdtemp(prefix="sophia-tests-"))
os.environ.update({
    "SOPHIA_DATA_DIR": str(_TMP),
    "SOPHIA_LLM_PROVIDER": "none",
    "SOPHIA_LLM_API_KEY": "",
    "SOPHIA_SEED_SAMPLE_DATA": "true",
    "SOPHIA_SECRET_KEY": "test-secret",
    "SOPHIA_AUTH_MODE": "demo",
    "SOPHIA_ENVIRONMENT": "test",
    "SOPHIA_RATE_LIMIT_ENABLED": "false",  # enabled in the tests that cover it
})
if os.environ.get("SOPHIA_TEST_REAL_MODELS"):
    # opt-in: run the suite (incl. the real-model regression tests) on the
    # sentence-transformers / FastEmbed / cross-encoder stack, no fallback allowed
    os.environ.update({"SOPHIA_DENSE_BACKEND": "sentence-transformers", "SOPHIA_SPARSE_BACKEND": "fastembed",
                       "SOPHIA_RERANKER_BACKEND": "cross-encoder", "SOPHIA_EVIDENCE_BACKEND": "model", "SOPHIA_ALLOW_MODEL_FALLBACK": "false"})
else:
    os.environ.update({"SOPHIA_DENSE_BACKEND": "wordllama", "SOPHIA_SPARSE_BACKEND": "builtin",
                       "SOPHIA_RERANKER_BACKEND": "fallback", "SOPHIA_EVIDENCE_BACKEND": "lexical"})
os.environ.pop("SOPHIA_QDRANT_URL", None)

import pytest  # noqa: E402

REPO = Path(__file__).resolve().parents[2]
SAMPLES = REPO / "sample_documents"


@pytest.fixture(scope="session")
def indexed():
    """Index the full sample corpus once for the whole session."""
    from app.main import bootstrap
    from app.services.retrieval.qdrant_store import get_store

    bootstrap(seed=True)
    yield
    get_store().client.close()
    shutil.rmtree(_TMP, ignore_errors=True)


@pytest.fixture(scope="session")
def client(indexed):
    from fastapi.testclient import TestClient

    from app.main import app

    with TestClient(app) as c:
        yield c


def token_for(client, username: str) -> dict:
    r = client.post("/api/v1/auth/login", json={"username": username})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['token']}"}


@pytest.fixture(scope="session")
def users(client):
    return {u: token_for(client, u) for u in ("ana.employee", "raj.hr", "admin", "dev.eval")}

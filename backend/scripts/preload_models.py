"""Download the transformer and BM25 models into the model cache (used by the
Docker build with PRELOAD_MODELS=true, or run manually before going offline)."""

import os

from fastembed import SparseTextEmbedding
from sentence_transformers import CrossEncoder, SentenceTransformer

cache = os.environ.get("SOPHIA_MODEL_CACHE_DIR", "/models")
SentenceTransformer(os.environ.get("SOPHIA_DENSE_MODEL", "sentence-transformers/all-MiniLM-L6-v2"), cache_folder=f"{cache}/hf")
CrossEncoder(os.environ.get("SOPHIA_RERANKER_MODEL", "cross-encoder/ms-marco-MiniLM-L-6-v2"), cache_folder=f"{cache}/hf")
CrossEncoder(os.environ.get("SOPHIA_EVIDENCE_MODEL", "Alibaba-NLP/gte-reranker-modernbert-base"), cache_folder=f"{cache}/hf")
SparseTextEmbedding(os.environ.get("SOPHIA_SPARSE_MODEL", "Qdrant/bm25"), cache_dir=f"{cache}/fastembed")
print("models cached in", cache)

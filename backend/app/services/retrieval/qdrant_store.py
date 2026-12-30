"""Qdrant collection management: one point per chunk with two named vectors
("dense" and the sparse "bm25") plus the full chunk payload."""

from __future__ import annotations

import json
import logging
import threading
import uuid
from functools import lru_cache

from qdrant_client import QdrantClient, models

from app.core.config import get_settings
from app.services.embeddings.dense import get_dense_encoder
from app.services.embeddings.sparse import get_sparse_encoder

log = logging.getLogger(__name__)

DENSE = "dense"
SPARSE = "bm25"
PAYLOAD_INDEXES = {
    "document_id": models.PayloadSchemaType.KEYWORD,
    "policy_id": models.PayloadSchemaType.KEYWORD,
    "department": models.PayloadSchemaType.KEYWORD,
    "status": models.PayloadSchemaType.KEYWORD,
    "visibility": models.PayloadSchemaType.KEYWORD,
}


def point_id(chunk_id: str) -> str:
    return str(uuid.uuid5(uuid.NAMESPACE_URL, f"sophia:{chunk_id}"))


class QdrantStore:
    def __init__(self) -> None:
        s = get_settings()
        if s.qdrant_url:
            self.client = QdrantClient(url=s.qdrant_url, api_key=s.qdrant_api_key or None, timeout=30)
            self.mode = "server"
            self.location = s.qdrant_url
            self._wait_for_server()
        else:
            s.resolved_qdrant_path.mkdir(parents=True, exist_ok=True)
            self.client = QdrantClient(path=str(s.resolved_qdrant_path))
            self.mode = "embedded"
            self.location = str(s.resolved_qdrant_path)
        self.collection = s.qdrant_collection
        self._lock = threading.RLock()
        self._sig_path = s.data_dir / f"{self.collection}.signature.json"

    def _wait_for_server(self, timeout_s: float = 90.0) -> None:
        import time

        deadline = time.time() + timeout_s
        while True:
            try:
                self.client.get_collections()
                return
            except Exception as exc:  # noqa: BLE001
                if time.time() > deadline:
                    raise RuntimeError(f"Qdrant at {self.location} is not reachable: {exc}") from exc
                log.info("Waiting for Qdrant at %s ...", self.location)
                time.sleep(2)

    # ------------------------------------------------------------ lifecycle
    def current_signature(self) -> dict:
        d, sp = get_dense_encoder(), get_sparse_encoder()
        return {"dense": d.signature, "dense_dim": d.dim, "sparse": sp.signature}

    def stored_signature(self) -> dict | None:
        if self._sig_path.exists():
            return json.loads(self._sig_path.read_text())
        return None

    def ensure_collection(self) -> bool:
        """Create the collection if needed. Returns True if it was (re)created,
        which means every document must be re-indexed (e.g. the embedding model
        changed – vectors from different models must never be mixed)."""
        with self._lock:
            sig = self.current_signature()
            exists = self.client.collection_exists(self.collection)
            if exists and self.stored_signature() == sig:
                return False
            if exists:
                log.warning("Index signature changed (%s -> %s); recreating collection.", self.stored_signature(), sig)
                self.client.delete_collection(self.collection)
            self.client.create_collection(
                self.collection,
                vectors_config={DENSE: models.VectorParams(size=sig["dense_dim"], distance=models.Distance.COSINE)},
                sparse_vectors_config={SPARSE: models.SparseVectorParams(modifier=models.Modifier.IDF)},
            )
            if self.mode == "server":
                for field, schema in PAYLOAD_INDEXES.items():
                    self.client.create_payload_index(self.collection, field, field_schema=schema)
            self._sig_path.write_text(json.dumps(sig))
            return True

    def healthy(self) -> tuple[bool, str]:
        try:
            info = self.client.get_collection(self.collection)
            return True, f"{self.mode}: {info.points_count or 0} points"
        except Exception as exc:  # noqa: BLE001
            return False, str(exc)[:200]

    def count(self) -> int:
        try:
            return self.client.count(self.collection, exact=True).count
        except Exception:  # noqa: BLE001
            return 0

    # ------------------------------------------------------------- writing
    def upsert_chunks(self, chunks: list[dict], *, replace_document: str | None = None) -> None:
        """chunks: dicts with chunk_id, embed_text and payload fields. With
        ``replace_document`` that document's old points are removed, but only
        once the new vectors exist, so a failed embedding loses nothing."""
        if not chunks:
            return
        dense = get_dense_encoder().encode_documents([c["embed_text"] for c in chunks])
        sparse = get_sparse_encoder().encode_documents([c["embed_text"] for c in chunks])
        points = []
        for c, dv, sv in zip(chunks, dense, sparse, strict=True):
            payload = {k: v for k, v in c.items() if k != "embed_text"}
            points.append(
                models.PointStruct(
                    id=point_id(c["chunk_id"]),
                    vector={DENSE: [float(x) for x in dv], SPARSE: models.SparseVector(indices=sv.indices, values=sv.values)},
                    payload=payload,
                )
            )
        with self._lock:
            if replace_document:
                self.delete_document(replace_document)
            for i in range(0, len(points), 128):
                self.client.upsert(self.collection, points=points[i : i + 128], wait=True)

    def delete_document(self, document_id: str) -> None:
        with self._lock:
            self.client.delete(
                self.collection,
                points_selector=models.FilterSelector(
                    filter=models.Filter(must=[models.FieldCondition(key="document_id", match=models.MatchValue(value=document_id))])
                ),
                wait=True,
            )

    def set_document_payload(self, document_id: str, payload: dict) -> None:
        with self._lock:
            self.client.set_payload(
                self.collection,
                payload=payload,
                points=models.Filter(must=[models.FieldCondition(key="document_id", match=models.MatchValue(value=document_id))]),
                wait=True,
            )


@lru_cache(maxsize=1)
def get_store() -> QdrantStore:
    return QdrantStore()

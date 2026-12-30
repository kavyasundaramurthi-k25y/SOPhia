"""Ingestion orchestration:

UPLOAD -> EXTRACT -> CLEAN -> CHUNK -> EMBED -> INDEX -> READY

Every stage transition is persisted on the Document row (processing_status +
processing_log with timings) so the UI shows real progress by polling.
"""

from __future__ import annotations

import hashlib
import logging
import re
import time
from datetime import UTC, datetime
from pathlib import Path

from sqlalchemy import select

from app.core.config import get_settings
from app.core.errors import FileTooLarge, SophiaError, ValidationFailed
from app.database.session import session_scope
from app.models.orm import Chunk, Document, Page, ProcessingError
from app.services.ingestion.chunker import chunk_document
from app.services.ingestion.clauses import clause_fields
from app.services.ingestion.cleaning import clean
from app.services.ingestion.extractors import detect_file_type, extract, sniff_content
from app.services.ingestion.metadata import extract_metadata
from app.services.retrieval.qdrant_store import get_store, point_id
from app.services.versioning.versions import recompute_statuses

log = logging.getLogger(__name__)
STAGES = ["uploaded", "extracting", "cleaning", "chunking", "embedding", "indexing", "ready"]


class DuplicateDocument(SophiaError):
    status_code = 409
    code = "duplicate_document"


def make_document_id(policy_id: str, version: str) -> str:
    return re.sub(r"[^A-Za-z0-9._-]+", "-", f"{policy_id}_v{version}")


def safe_filename(name: str) -> str:
    name = Path(name).name  # drop any client-supplied path
    return re.sub(r"[^A-Za-z0-9._ -]+", "_", name)[:200] or "upload"


def validate_upload(filename: str, data: bytes) -> str:
    s = get_settings()
    if len(data) > s.max_upload_mb * 1024 * 1024:
        raise FileTooLarge(f"File exceeds the {s.max_upload_mb} MB limit.")
    if not data:
        raise ValidationFailed("File is empty.")
    ftype = detect_file_type(filename)
    sniff_content(data, ftype)
    return ftype


def _log(doc: Document, stage: str, started: float, detail: str = "") -> None:
    entry = {"stage": stage, "at": datetime.now(UTC).isoformat(), "ms": round((time.perf_counter() - started) * 1000, 1)}
    if detail:
        entry["detail"] = detail
    doc.processing_log = [*(doc.processing_log or []), entry]
    doc.processing_status = stage


def prepare_document(filename: str, data: bytes, uploaded_by: str | None, overrides: dict | None = None) -> str:
    """Synchronous part of an upload: validate, extract metadata, reject
    duplicates, persist the file. Returns the document id; indexing continues
    in process_document()."""
    t0 = time.perf_counter()
    ftype = validate_upload(filename, data)
    sha = hashlib.sha256(data).hexdigest()
    doc_struct = clean(extract(data, ftype))
    meta, warnings = extract_metadata(doc_struct, filename, overrides)
    doc_id = make_document_id(meta["policy_id"], meta["version"])
    with session_scope() as s:
        dup = s.scalar(select(Document).where(Document.sha256 == sha))
        if dup:
            raise DuplicateDocument(f"This file is already indexed as {dup.policy_id} v{dup.version}.", details={"document_id": dup.id})
        if s.get(Document, doc_id):
            raise DuplicateDocument(
                f"{meta['policy_id']} version {meta['version']} already exists. Upload a new version number or re-index the existing one.",
                details={"document_id": doc_id},
            )
        safe = safe_filename(filename)
        dest = get_settings().resolved_upload_dir / f"{doc_id}{Path(safe).suffix.lower()}"
        dest.write_bytes(data)
        doc = Document(
            id=doc_id, title=meta["title"], policy_id=meta["policy_id"], version=meta["version"],
            effective_date=meta["effective_date"], department=meta["department"], category=meta["category"],
            owner=meta["owner"], status="processing", visibility=meta["visibility"], supersedes=meta["supersedes"],
            filename=safe, file_type=ftype, file_path=str(dest), sha256=sha, uploaded_by=uploaded_by,
            extraction_stats={"declared_status": meta["declared_status"], "metadata_warnings": warnings},
            processing_log=[], processing_status="uploaded",
        )
        _log(doc, "uploaded", t0, f"{len(data)} bytes, {ftype}")
        s.add(doc)
    return doc_id


def process_document(doc_id: str) -> None:
    """Extract -> clean -> chunk -> embed -> index. Safe to call for re-indexing."""
    s_cfg = get_settings()
    store = get_store()
    try:
        with session_scope() as s:
            doc = s.get(Document, doc_id)
            if doc is None:
                return
            data = Path(doc.file_path).read_bytes()
            t = time.perf_counter()
            doc.processing_status = "extracting"
            s.commit()  # each stage is committed so that polling clients see it
            extracted = extract(data, doc.file_type)
            _log(doc, "extracting", t, f"{len(extracted.pages)} pages")
            doc.processing_status = "cleaning"
            s.commit()
            t = time.perf_counter()
            extracted = clean(extracted)
            _log(doc, "cleaning", t, f"{extracted.stats.get('duplicate_blocks_removed', 0)} duplicate blocks removed")
            doc.processing_status = "chunking"
            s.commit()

            t = time.perf_counter()
            chunks = chunk_document(extracted, doc.title, s_cfg.chunk_max_tokens, s_cfg.chunk_overlap_tokens)
            _log(doc, "chunking", t, f"{len(chunks)} chunks")
            doc.processing_status = "embedding"
            s.commit()

            t = time.perf_counter()
            payloads, rows = [], []
            for c in chunks:
                cid = f"{doc.id}::c{c.position:04d}"
                rows.append(Chunk(id=cid, document_id=doc.id, position=c.position, text=c.text, page_number=c.page_start,
                            page_end=c.page_end, section=c.section, token_count=c.token_count, has_table=c.has_table,
                                  qdrant_point_id=point_id(cid)))
                payloads.append({
                    "chunk_id": cid, "document_id": doc.id, "title": doc.title, "policy_id": doc.policy_id,
                    "version": doc.version, "effective_date": doc.effective_date, "status": doc.status,
                    "department": doc.department, "category": doc.category, "visibility": doc.visibility,
                    "owner": doc.owner, "page_number": c.page_start, "page_end": c.page_end, "section": c.section,
                    "position": c.position, "text": c.text, "has_table": c.has_table, "embed_text": c.embed_text,
                    **clause_fields(c.section, c.text),
                })
            store.upsert_chunks(payloads, replace_document=doc.id)
            # the previous rows are replaced only after embedding succeeded
            s.query(Page).filter(Page.document_id == doc.id).delete()
            s.query(Chunk).filter(Chunk.document_id == doc.id).delete()
            for p in extracted.pages:
                s.add(Page(document_id=doc.id, page_number=p.number, text=p.text, blocks=[b.to_dict() for b in p.blocks]))
            s.add_all(rows)
            _log(doc, "embedding", t, f"dense + BM25 vectors for {len(payloads)} chunks")
            t = time.perf_counter()
            doc.page_count = len(extracted.pages)
            doc.chunk_count = len(chunks)
            doc.extraction_stats = {**(doc.extraction_stats or {}), **extracted.stats}
            doc.processing_error = None
            doc.processing_status = "indexing"
            s.commit()
            recompute_statuses(s, doc.policy_id)
            if doc.status == "processing":
                doc.status = "active"
                store.set_document_payload(doc.id, {"status": "active"})
            doc.indexed_at = datetime.now(UTC)
            _log(doc, "indexing", t, f"status={doc.status}")
            _log(doc, "ready", time.perf_counter())
    except Exception as exc:  # noqa: BLE001
        log.exception("Processing failed for %s", doc_id)
        with session_scope() as s:
            doc = s.get(Document, doc_id)
            stage = doc.processing_status if doc else "processing"
            if doc:
                doc.processing_status = "failed"
                doc.processing_error = str(exc)[:1000]
            s.add(ProcessingError(document_id=doc_id, stage=stage, message=str(exc)[:1000]))


def ingest_file(path: Path, uploaded_by: str = "seed", overrides: dict | None = None) -> str:
    doc_id = prepare_document(path.name, path.read_bytes(), uploaded_by, overrides)
    process_document(doc_id)
    return doc_id


def delete_document(doc_id: str) -> None:
    with session_scope() as s:
        doc = s.get(Document, doc_id)
        if doc is None:
            return
        policy_id = doc.policy_id
        get_store().delete_document(doc_id)
        try:
            Path(doc.file_path).unlink(missing_ok=True)
        except OSError:
            pass
        s.delete(doc)
        s.flush()
        recompute_statuses(s, policy_id)


def reindex_all() -> int:
    with session_scope() as s:
        ids = [d.id for d in s.scalars(select(Document))]
    for i in ids:
        process_document(i)
    return len(ids)


def seed_sample_documents(root: Path) -> list[str]:
    ids = []
    for f in sorted(root.rglob("*")):
        if f.is_file() and f.suffix.lower() in (".pdf", ".docx", ".md", ".txt"):
            try:
                ids.append(ingest_file(f))
            except DuplicateDocument:
                continue
    return ids

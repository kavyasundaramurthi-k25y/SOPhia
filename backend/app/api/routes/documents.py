from __future__ import annotations

from pathlib import Path

from fastapi import APIRouter, BackgroundTasks, Depends, File, Form, Query, UploadFile
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import FileResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import current_user, require_admin
from app.core.config import get_settings
from app.core.errors import FileTooLarge, NotFoundError, PermissionDenied, ValidationFailed
from app.core.ratelimit import limit_user
from app.core.security import User
from app.database.session import get_db
from app.models.orm import Chunk, Document
from app.schemas.api import DocumentOut, DocumentPatch
from app.services.ingestion.clauses import clause_fields
from app.services.ingestion.metadata import normalize_date, normalize_department
from app.services.ingestion.pipeline import delete_document, prepare_document, process_document
from app.services.retrieval.corpus_stats import invalidate
from app.services.retrieval.qdrant_store import get_store
from app.services.versioning.versions import compare_documents, recompute_statuses, set_active

router = APIRouter(prefix="/documents", tags=["documents"])


def _visible(doc: Document, user: User) -> bool:
    return user.can_read(doc.visibility, doc.department)


def _get(db: Session, doc_id: str, user: User) -> Document:
    doc = db.get(Document, doc_id)
    if doc is None or not _visible(doc, user):
        # same error for "missing" and "forbidden" so restricted IDs are not disclosed
        raise NotFoundError(f"Document '{doc_id}' not found")
    return doc


def _process(doc_id: str) -> None:
    process_document(doc_id)
    invalidate()


@router.post("/upload", response_model=DocumentOut, status_code=202, summary="Upload a policy document (admin)",
             dependencies=[Depends(limit_user("upload", "rate_limit_upload_per_min"))])
async def upload(
    background: BackgroundTasks,
    file: UploadFile = File(...),
    policy_id: str | None = Form(default=None, max_length=64),
    version: str | None = Form(default=None, max_length=16),
    department: str | None = Form(default=None, max_length=64),
    effective_date: str | None = Form(default=None, max_length=10),
    title: str | None = Form(default=None, max_length=300),
    visibility: str | None = Form(default=None, max_length=16),
    db: Session = Depends(get_db),
    user: User = Depends(require_admin),
):
    max_bytes = get_settings().max_upload_mb * 1024 * 1024
    data = await file.read(max_bytes + 1)
    if len(data) > max_bytes:
        raise FileTooLarge(f"File exceeds the {get_settings().max_upload_mb} MB limit.")
    overrides = {"policy_id": policy_id, "version": version, "department": department,
                 "effective_date": effective_date, "title": title, "visibility": visibility}
    if visibility not in (None, "", "public", "restricted"):
        raise ValidationFailed("visibility must be 'public' or 'restricted'")
    if department and normalize_department(department) is None:
        raise ValidationFailed(f"Unknown department '{department}'")
    if effective_date and normalize_date(effective_date) is None:
        raise ValidationFailed("effective_date must be a date such as 2025-01-31")
    # parsing is CPU-bound: keep it off the event loop
    doc_id = await run_in_threadpool(prepare_document, file.filename or "upload", data, user.username, overrides)
    background.add_task(_process, doc_id)
    db.expire_all()
    return db.get(Document, doc_id)


@router.get("", response_model=list[DocumentOut], summary="List documents visible to the user")
def list_documents(
    department: str | None = None,
    category: str | None = None,
    status: str | None = Query(default=None, description="active | superseded | scheduled | draft"),
    q: str | None = Query(default=None, max_length=200),
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
):
    stmt = select(Document).order_by(Document.department, Document.policy_id, Document.version.desc())
    docs = [d for d in db.scalars(stmt) if _visible(d, user)]
    if department and department != "All":
        docs = [d for d in docs if d.department == department]
    if category:
        docs = [d for d in docs if d.category.lower() == category.lower()]
    if status:
        docs = [d for d in docs if d.status == status]
    if q:
        ql = q.lower()
        docs = [d for d in docs if ql in d.title.lower() or ql in d.policy_id.lower() or ql in d.filename.lower()]
    return docs


@router.get("/compare", summary="Clause-level comparison of two versions")
def compare(old: str, new: str, db: Session = Depends(get_db), user: User = Depends(current_user)):
    a, b = _get(db, old, user), _get(db, new, user)
    if a.policy_id != b.policy_id:
        raise ValidationFailed("Both documents must be versions of the same policy")
    return compare_documents(a, b)


@router.get("/{document_id}", response_model=DocumentOut)
def get_document(document_id: str, db: Session = Depends(get_db), user: User = Depends(current_user)):
    return _get(db, document_id, user)


@router.patch("/{document_id}", response_model=DocumentOut, summary="Edit metadata (admin)")
def patch_document(document_id: str, body: DocumentPatch, db: Session = Depends(get_db), user: User = Depends(require_admin)):
    doc = _get(db, document_id, user)
    changes = body.model_dump(exclude_none=True)
    for k, v in changes.items():
        setattr(doc, k, v)
    if changes:
        get_store().set_document_payload(doc.id, {k: v for k, v in changes.items() if k != "owner"} | (
            {"owner": changes["owner"]} if "owner" in changes else {}))
    if "effective_date" in changes and doc.processing_status == "ready":
        db.flush()
        recompute_statuses(db, doc.policy_id)  # a new date can change which version is active
    return doc


@router.get("/{document_id}/pages")
def pages(document_id: str, db: Session = Depends(get_db), user: User = Depends(current_user)):
    doc = _get(db, document_id, user)
    return [{"page_number": p.page_number, "text": p.text, "blocks": p.blocks} for p in doc.pages]


@router.get("/{document_id}/chunks")
def chunks(document_id: str, db: Session = Depends(get_db), user: User = Depends(current_user)):
    doc = _get(db, document_id, user)
    return [{"id": c.id, "position": c.position, "text": c.text, "page_number": c.page_number, "page_end": c.page_end,
             "section": c.section, "token_count": c.token_count, "has_table": c.has_table,
             "qdrant_point_id": c.qdrant_point_id, **clause_fields(c.section, c.text)} for c in doc.chunks]


@router.get("/{document_id}/versions", summary="All versions of the same policy")
def versions(document_id: str, db: Session = Depends(get_db), user: User = Depends(current_user)):
    doc = _get(db, document_id, user)
    rows = db.scalars(select(Document).where(Document.policy_id == doc.policy_id)).all()
    return sorted(
        [{"id": d.id, "version": d.version, "effective_date": d.effective_date, "status": d.status, "title": d.title}
         for d in rows if _visible(d, user)],
        key=lambda r: (r["effective_date"] or "", r["version"]), reverse=True)


@router.get("/{document_id}/related", summary="Documents that reference or share terms with this one")
def related(document_id: str, db: Session = Depends(get_db), user: User = Depends(current_user)):
    doc = _get(db, document_id, user)
    text = " ".join(c.text for c in doc.chunks)
    out = []
    for d in db.scalars(select(Document).where(Document.policy_id != doc.policy_id, Document.status == "active")):
        if not _visible(d, user):
            continue
        refs_out = d.policy_id in text
        refs_in = any(doc.policy_id in c.text for c in d.chunks)
        if refs_out or refs_in or (d.department == doc.department):
            out.append({"id": d.id, "title": d.title, "policy_id": d.policy_id, "version": d.version,
                        "department": d.department, "relation": "referenced" if refs_out else "references this" if refs_in
                        else "same department"})
    return sorted(out, key=lambda r: r["relation"] == "same department")[:8]


@router.get("/{document_id}/file", summary="Download the original file")
def download(document_id: str, db: Session = Depends(get_db), user: User = Depends(current_user)):
    doc = _get(db, document_id, user)
    path = Path(doc.file_path)
    if not path.exists():
        raise NotFoundError("Original file is missing")
    media = {"pdf": "application/pdf", "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
             "md": "text/markdown", "txt": "text/plain"}[doc.file_type]
    return FileResponse(path, media_type=media, filename=doc.filename)


@router.delete("/{document_id}", status_code=204, summary="Delete a document and its vectors (admin)")
def delete(document_id: str, db: Session = Depends(get_db), user: User = Depends(require_admin)):
    _get(db, document_id, user)
    db.close()
    delete_document(document_id)
    invalidate()


@router.post("/{document_id}/reindex", response_model=DocumentOut, status_code=202, summary="Re-run the pipeline (admin)")
def reindex(document_id: str, background: BackgroundTasks, db: Session = Depends(get_db), user: User = Depends(require_admin)):
    doc = _get(db, document_id, user)
    doc.processing_status = "uploaded"
    doc.processing_log = []
    db.commit()
    background.add_task(_process, document_id)
    return doc


@router.post("/{document_id}/activate", response_model=DocumentOut, summary="Mark this version as the active one (admin)")
def activate(document_id: str, db: Session = Depends(get_db), user: User = Depends(require_admin)):
    doc = _get(db, document_id, user)
    if doc.processing_status != "ready":
        raise PermissionDenied("Only fully indexed documents can be activated")
    set_active(db, doc)
    return doc


@router.get("/{document_id}/chunk/{chunk_id}", summary="Single chunk (citation drawer)")
def chunk(document_id: str, chunk_id: str, db: Session = Depends(get_db), user: User = Depends(current_user)):
    doc = _get(db, document_id, user)
    c = db.get(Chunk, chunk_id)
    if c is None or c.document_id != doc.id:
        raise NotFoundError("Chunk not found")
    return {"id": c.id, "text": c.text, "page_number": c.page_number, "section": c.section, **clause_fields(c.section, c.text)}

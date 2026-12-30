"""Policy version management.

* Exactly one version of a policy is "active": the newest (effective date,
  then version number) that is already in effect and not a draft.
* Older versions become "superseded" but stay searchable for historical
  questions; future-dated versions are "scheduled".
* Conflicts between what a document *declares* and what the version history
  implies are recorded as warnings and surfaced to users instead of being
  silently resolved.
"""

from __future__ import annotations

import difflib
import re
from datetime import date

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.security import User
from app.models.orm import Document
from app.services.context.dates import parse_period
from app.services.context.query_analysis import EARLIER_THAN_CURRENT
from app.services.ingestion.metadata import version_key
from app.services.retrieval.qdrant_store import get_store


def _order_key(d: Document) -> tuple:
    return (d.effective_date or "0000-00-00", version_key(d.version))


def recompute_statuses(session: Session, policy_id: str) -> list[str]:
    docs = list(session.scalars(select(Document).where(Document.policy_id == policy_id)))
    docs = [d for d in docs if d.processing_status == "ready" or d.processing_status == "indexing"]
    warnings: list[str] = []
    if not docs:
        return warnings
    today = date.today().isoformat()
    candidates = [d for d in docs if (d.extraction_stats or {}).get("declared_status") != "draft"]
    in_effect = [d for d in candidates if not d.effective_date or d.effective_date <= today]
    active = max(in_effect, key=_order_key) if in_effect else None
    for d in docs:
        declared = (d.extraction_stats or {}).get("declared_status")
        new = "draft" if declared == "draft" else "scheduled" if d.effective_date and d.effective_date > today else (
            "active" if d is active else "superseded")
        if d is active and declared == "superseded":
            warnings.append(f"{d.policy_id} v{d.version} declares itself superseded but no newer effective version exists; treated as active.")
        if d is not active and declared == "active" and new == "superseded":
            warnings.append(f"{d.policy_id} v{d.version} declares itself active but v{active.version if active else '?'} is newer; treated as superseded.")
        same_date = [o for o in docs if o is not d and o.effective_date and o.effective_date == d.effective_date]
        if same_date and new == "active":
            warnings.append(f"{d.policy_id} has several versions with effective date {d.effective_date}; the highest version number was chosen.")
        if d.status != new:
            d.status = new
            get_store().set_document_payload(d.id, {"status": new})
    for d in docs:
        stats = dict(d.extraction_stats or {})
        stats["version_warnings"] = warnings
        d.extraction_stats = stats
    return warnings


def set_active(session: Session, document: Document) -> None:
    """Manual override by an administrator."""
    for d in session.scalars(select(Document).where(Document.policy_id == document.policy_id)):
        new = "active" if d.id == document.id else ("superseded" if d.status in ("active", "superseded") else d.status)
        if d.status != new:
            d.status = new
            get_store().set_document_payload(d.id, {"status": new})


# ------------------------------------------------------------ comparison
def _norm_section(s: str) -> str:
    last = (s or "").split(" > ")[-1]
    return re.sub(r"^[\d.\s]+", "", last).strip().lower()


def _clauses(doc: Document) -> list[dict]:
    out = []
    for page in doc.pages:
        for b in page.blocks:
            if b["type"] == "heading" or b["section"] == "Document Header":
                continue
            if b["type"] == "table":
                rows = [r for r in b["text"].splitlines()[2:]]
                header = b["text"].splitlines()[0]
                for r in rows:
                    cells = [c.strip() for c in r.strip("|").split("|")]
                    out.append({"section": b["section"], "key": cells[0].lower(), "text": " | ".join(cells),
                                "page": page.page_number, "kind": "table_row", "table_header": header})
            else:
                m = re.match(r"^(\d+(?:\.\d+)+)", b["text"])
                out.append({"section": b["section"], "key": m.group(1) if m else "", "text": b["text"],
                            "page": page.page_number, "kind": b["type"]})
    return out


def _strip_num(t: str) -> str:
    return re.sub(r"^(\d+(?:\.\d+)*[.)]?|•)\s*", "", t).strip()


def compare_documents(old: Document, new: Document) -> dict:
    a, b = _clauses(old), _clauses(new)
    used_a: set[int] = set()
    changes = []
    for cb in b:
        best_i, best_r = None, 0.0
        for i, ca in enumerate(a):
            if i in used_a:
                continue
            r = difflib.SequenceMatcher(None, _strip_num(ca["text"]).lower(), _strip_num(cb["text"]).lower()).ratio()
            if ca["kind"] == "table_row" and cb["kind"] == "table_row" and ca["key"] == cb["key"]:
                r = max(r, 0.75)
            if _norm_section(ca["section"]) == _norm_section(cb["section"]):
                r += 0.2  # same clause heading across versions (numbering may change)
            if r > best_r:
                best_i, best_r = i, r
        if best_i is not None and best_r >= 0.55:
            used_a.add(best_i)
            ca = a[best_i]
            if _strip_num(ca["text"]).lower() == _strip_num(cb["text"]).lower():
                continue
            changes.append({"type": "modified", "section": cb["section"], "old_text": ca["text"], "new_text": cb["text"],
                            "old_page": ca["page"], "new_page": cb["page"], "similarity": round(min(best_r, 1.0), 3),
                            "diff": _word_diff(ca["text"], cb["text"])})
        else:
            changes.append({"type": "added", "section": cb["section"], "new_text": cb["text"], "new_page": cb["page"]})
    for i, ca in enumerate(a):
        if i not in used_a:
            changes.append({"type": "removed", "section": ca["section"], "old_text": ca["text"], "old_page": ca["page"]})

    def meta(d: Document) -> dict:
        return {"document_id": d.id, "title": d.title, "policy_id": d.policy_id, "version": d.version,
                "effective_date": d.effective_date, "status": d.status}

    summary = {t: sum(1 for c in changes if c["type"] == t) for t in ("added", "removed", "modified")}
    return {
        "old": meta(old), "new": meta(new), "summary": summary, "changes": changes,
        "old_sections": _sections_text(old), "new_sections": _sections_text(new),
    }


def _word_diff(a: str, b: str) -> list[dict]:
    aw, bw = a.split(), b.split()
    out = []
    for op, i1, i2, j1, j2 in difflib.SequenceMatcher(None, aw, bw).get_opcodes():
        if op == "equal":
            out.append({"op": "equal", "text": " ".join(aw[i1:i2])})
        if op in ("delete", "replace"):
            out.append({"op": "delete", "text": " ".join(aw[i1:i2])})
        if op in ("insert", "replace"):
            out.append({"op": "insert", "text": " ".join(bw[j1:j2])})
    return out


def _sections_text(d: Document) -> list[dict]:
    secs: dict[str, list[str]] = {}
    for page in d.pages:
        for b in page.blocks:
            if b["type"] == "heading":
                continue
            secs.setdefault(b["section"] or "Body", []).append(b["text"])
    return [{"section": k, "text": "\n".join(v)} for k, v in secs.items()]


# ------------------------------------------------------- temporal resolution
_VERSION_Q = re.compile(r"\b(?:v|version\s*)(\d+(?:\.\d+)?)\b", re.I)
_PREVIOUS_Q = re.compile(r"\b(previous(ly)?|prior|old(er)?|earlier|former(ly)?|used to|original(ly)?|last version|superseded|"
                         + EARLIER_THAN_CURRENT + r")\b", re.I)


_DOC = r"(?:policy|sop|handbook|guidelines?|standard|procedure)"
_NAMED_VERSION = re.compile(rf"\b(?:version|v)\s*(\d+(?:\.\d+)?)\s+of\s+(?:the\s+|our\s+)?(?:[\w&-]+\s+){{0,5}}?{_DOC}\b"
                            rf"|\b{_DOC}\s+(?:version\s*|v)(\d+(?:\.\d+)?)\b", re.I)


def not_applicable(session: Session, question: str, document_ids: list[str], user: User | None = None) -> tuple[set[str], str | None]:
    """Documents that cannot answer because of the date or version asked about,
    and that date or version in words. A document without an effective date
    cannot be shown to have applied, so it counts as not applicable."""
    from app.services.ingestion.metadata import normalize_version

    docs = list(session.scalars(select(Document).where(Document.id.in_(document_ids))))
    named = _NAMED_VERSION.search(question)
    if named:
        want = normalize_version(named.group(1) or named.group(2))
        return {d.id for d in docs if d.version != want}, f"version {want}"
    period = parse_period(question)
    if period is None:
        return set(), None
    versions: dict[str, list[str]] = {}
    for d in session.scalars(select(Document).where(Document.policy_id.in_({d.policy_id for d in docs}))):
        if d.status in ("active", "superseded") and d.effective_date and (user is None or user.can_read(d.visibility, d.department)):
            versions.setdefault(d.policy_id, []).append(d.effective_date)
    out = set()
    for d in docs:
        replaced = d.effective_date and any(d.effective_date < o <= period.start for o in versions.get(d.policy_id, []))
        if not d.effective_date or d.effective_date > period.end or replaced:
            out.add(d.id)
    return out, ("before " if period.before else "") + period.label


def resolve_versions(session: Session, question: str, policy_ids: list[str], *, change: bool,
                     resolved_terms: set[str] | None = None, user: User | None = None) -> tuple[dict[str, set[str]], list[str]]:
    """Decide which version(s) of each policy a historical/change question is
    about. Returns ({policy_id: {versions}}, notes). Policies with a single
    version are left out (no filtering needed). A question about a date uses the
    version in effect on that date. Versions ``user`` may not read are ignored,
    so not even their existence is mentioned. If ``resolved_terms`` is given, a date that selected at least one version in effect at that time is added
    to it (a date that matches no version is not, so the question can still
    abstain)."""
    from app.services.ingestion.metadata import normalize_version

    targets: dict[str, set[str]] = {}
    notes: list[str] = []
    for pid in dict.fromkeys(policy_ids):
        docs = sorted(
            [d for d in session.scalars(select(Document).where(Document.policy_id == pid)) if d.status in ("active", "superseded")
             and (user is None or user.can_read(d.visibility, d.department))],
            key=_order_key,
        )
        if len(docs) < 2:
            continue
        active = next((d for d in docs if d.status == "active"), docs[-1])
        idx = docs.index(active)
        vm = _VERSION_Q.search(question)
        period = parse_period(question)
        chosen: list[Document] = []
        if vm:
            want = normalize_version(vm.group(1))
            chosen = [d for d in docs if d.version == want]
            if not chosen:
                notes.append(f"{pid} has no version {want}; available versions: {', '.join('v' + d.version for d in docs)}.")
        elif period:
            start, end = period.start, period.end
            for i, d in enumerate(docs):
                d_start = d.effective_date or "0000"
                d_end = docs[i + 1].effective_date if i + 1 < len(docs) and docs[i + 1].effective_date else "9999"
                if d_start <= end and d_end > start:
                    chosen.append(d)
            if period.before and chosen:
                chosen = chosen[-1:]
            if chosen and resolved_terms is not None:
                resolved_terms.update(period.terms)
            if len(chosen) > 1:
                notes.append(
                    f"More than one version of {pid} was in effect in {period.label}: "
                    + "; ".join(f"v{d.version} from {d.effective_date}" for d in chosen)
                    + ". Both are shown; check which applies to your date."
                )
        elif change:
            chosen = docs[max(0, idx - 1) : idx + 1]
        elif _PREVIOUS_Q.search(question):
            chosen = [docs[idx - 1]] if idx > 0 else []
        if not chosen:
            continue
        targets[pid] = {d.version for d in chosen}
        if not change and len(chosen) == 1 and chosen[0] is not active:
            d = chosen[0]
            nxt = docs[docs.index(d) + 1] if docs.index(d) + 1 < len(docs) else None
            notes.append(
                f"Answering from {pid} v{d.version} (effective {d.effective_date}), a superseded version"
                + (f" replaced by v{nxt.version} on {nxt.effective_date}" if nxt else "")
                + f". The current policy is v{active.version}."
            )
    return targets, notes

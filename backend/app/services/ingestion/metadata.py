"""Metadata extraction from the document control block, file properties and
filename, with explicit upload-form overrides taking precedence."""

from __future__ import annotations

import re
from datetime import date, datetime
from pathlib import Path

from app.core.security import DEPARTMENTS
from app.services.ingestion.types import ExtractedDocument

FIELD_PATTERNS = {
    "policy_id": r"(?:policy|document|sop)\s*(?:id|no\.?|number|code)",
    "version": r"version|revision|rev\.?",
    "effective_date": r"effective\s*(?:date|from)?",
    "department": r"department|business\s*unit|function",
    "owner": r"(?:document\s*|policy\s*)?owner|approved\s*by",
    "status": r"status",
    "supersedes": r"supersedes|replaces",
    "category": r"category|document\s*type",
    "visibility": r"classification|access",
}
POLICY_ID_RE = re.compile(r"\b([A-Z]{2,5}-(?:POL|SOP|GDL|HBK|STD|CNF|PRC)-\d{2,4})\b")
VERSION_RE = re.compile(r"\bv(?:ersion)?\s*(\d+(?:\.\d+){0,2})\b", re.I)

DEPARTMENT_ALIASES = {
    "hr": "HR & Benefits", "human resources": "HR & Benefits", "people": "HR & Benefits", "benefits": "HR & Benefits",
    "it": "IT Security", "information security": "IT Security", "security": "IT Security", "it security": "IT Security",
    "finance": "Finance", "accounts": "Finance", "procurement": "Finance",
    "operations": "Operations", "engineering": "Operations", "sre": "Operations", "ops": "Operations",
}
PREFIX_DEPARTMENT = {"HR": "HR & Benefits", "ITS": "IT Security", "IT": "IT Security", "FIN": "Finance", "OPS": "Operations"}
CATEGORY_BY_CODE = {"POL": "Policy", "SOP": "SOP", "GDL": "Guideline", "HBK": "Handbook", "STD": "Standard", "CNF": "Confidential Guideline", "PRC": "Procedure"}


def normalize_department(value: str | None) -> str | None:
    if not value:
        return None
    v = value.strip()
    for d in DEPARTMENTS:
        if v.lower() == d.lower():
            return d
    low = v.lower()
    for alias, dep in sorted(DEPARTMENT_ALIASES.items(), key=lambda kv: -len(kv[0])):
        if alias in low:
            return dep
    return None


def normalize_version(v: str | None) -> str | None:
    if not v:
        return None
    m = re.search(r"\d+(?:\.\d+){0,2}", v)
    if not m:
        return None
    s = m.group(0)
    return s if "." in s else f"{s}.0"


def version_key(v: str) -> tuple[int, ...]:
    return tuple(int(x) for x in re.findall(r"\d+", v or "0")) or (0,)


def normalize_date(v: str | None) -> str | None:
    if not v:
        return None
    v = v.strip().rstrip(".")
    for fmt in ("%Y-%m-%d", "%d %B %Y", "%B %d, %Y", "%d/%m/%Y", "%d-%m-%Y", "%d %b %Y", "%b %d, %Y"):
        try:
            return datetime.strptime(v, fmt).date().isoformat()
        except ValueError:
            continue
    m = re.search(r"\d{4}-\d{2}-\d{2}", v)
    return m.group(0) if m else None


def _scan_fields(text: str) -> dict[str, str]:
    found: dict[str, str] = {}
    for line in text.splitlines():
        # "Key: value" lines or markdown table rows "| Key | value |"
        cells = [c.strip() for c in line.strip().strip("|").split("|")] if line.strip().startswith("|") else None
        pairs = []
        if cells and len(cells) >= 2:
            pairs = [(cells[i], cells[i + 1]) for i in range(0, len(cells) - 1, 2)]
        else:
            for m in re.finditer(r"([A-Za-z .]{2,30}):\s*([^:|]+?)(?=\s{2,}|\s+[A-Z][A-Za-z .]{2,20}:|$)", line):
                pairs.append((m.group(1), m.group(2)))
        for key, value in pairs:
            key_l = key.strip().lower()
            for field, pat in FIELD_PATTERNS.items():
                if field not in found and re.fullmatch(pat, key_l) and value.strip() and value.strip() != "---":
                    found[field] = value.strip()
    return found


def extract_metadata(doc: ExtractedDocument, filename: str, overrides: dict | None = None) -> tuple[dict, list[str]]:
    """Return (metadata, warnings)."""
    warnings: list[str] = []
    head_text = "\n".join(b.text for b in doc.blocks[:40])
    fields = _scan_fields(head_text)
    stem = Path(filename).stem

    policy_id = fields.get("policy_id")
    if policy_id:
        m = POLICY_ID_RE.search(policy_id.upper())
        policy_id = m.group(1) if m else policy_id.upper().replace(" ", "-")
    else:
        m = POLICY_ID_RE.search(head_text) or POLICY_ID_RE.search(stem.upper().replace("_", "-"))
        policy_id = m.group(1) if m else None
    if not policy_id:
        policy_id = re.sub(r"[^A-Z0-9]+", "-", stem.upper()).strip("-")[:40] or "DOC"
        warnings.append("No policy ID found; derived one from the filename.")

    version = normalize_version(fields.get("version"))
    if not version:
        m = VERSION_RE.search(stem) or VERSION_RE.search(doc.title_hint or "")
        version = normalize_version(m.group(1)) if m else None
    if not version:
        version = "1.0"
        warnings.append("No version found; assumed 1.0.")

    department = normalize_department(fields.get("department"))
    if not department:
        prefix = policy_id.split("-")[0]
        department = PREFIX_DEPARTMENT.get(prefix)
    if not department:
        department = "Operations"
        warnings.append("Department not identified; defaulted to Operations.")

    code = policy_id.split("-")[1] if policy_id.count("-") >= 2 else ""
    category = fields.get("category") or CATEGORY_BY_CODE.get(code, "Policy")

    status = (fields.get("status") or "").lower()
    status = (
        "superseded" if "supersed" in status or "retired" in status or "obsolete" in status
        else "draft" if "draft" in status
        else "active" if status else ""
    )
    visibility_raw = (fields.get("visibility") or "").lower()
    visibility = "restricted" if any(w in visibility_raw for w in ("restricted", "confidential", "department only")) else "public"

    title = doc.title_hint or (doc.raw_metadata or {}).get("title") or stem.replace("_", " ")
    title = re.sub(r"\s*\(?v(?:ersion)?\s*\d+(?:\.\d+)*\)?\s*$", "", title, flags=re.I).strip()

    meta = {
        "title": title,
        "policy_id": policy_id,
        "version": version,
        "effective_date": normalize_date(fields.get("effective_date")),
        "department": department,
        "category": category,
        "owner": fields.get("owner"),
        "declared_status": status or None,
        "supersedes": fields.get("supersedes"),
        "visibility": visibility,
    }
    for k, v in (overrides or {}).items():
        if v not in (None, ""):
            if k == "department":
                v = normalize_department(v) or v
            elif k == "version":
                v = normalize_version(v) or v
            elif k == "effective_date":
                v = normalize_date(v) or v
            meta[k] = v
    if not meta["effective_date"]:
        warnings.append("No effective date found; version ordering will rely on version numbers.")
    return meta, warnings


def is_future(effective_date: str | None) -> bool:
    if not effective_date:
        return False
    try:
        return date.fromisoformat(effective_date) > date.today()
    except ValueError:
        return False

"""Section / subsection / clause identifiers for chunks and citations.

They are derived from the section path ("4. Annual Leave > 4.2 Carry-over")
and the numbered clauses inside the passage, so they are always consistent
with the text that is shown.
"""

from __future__ import annotations

import re

_NUM = re.compile(r"^\s*(\d+(?:\.\d+)*)[.)]?\s+\S")
_CLAUSE_LINE = re.compile(r"^\s*(\d+(?:\.\d+)+)[.)]?\s+\S", re.M)


def _number(text: str) -> str | None:
    m = _NUM.match(text or "")
    return m.group(1) if m else None


def clause_fields(section: str | None, text: str, highlights: list[str] | None = None) -> dict:
    """``clause_id`` is the clause that contains the highlighted evidence, else
    the first numbered clause of the passage, else the number of its section."""
    parts = [p for p in (section or "").split(" > ") if p]
    clause_ids = list(dict.fromkeys(_CLAUSE_LINE.findall(text or "")))
    clause = None
    for h in highlights or []:
        clause = _number(h) if re.match(r"\s*\d+\.\d", h or "") else None
        pos = (text or "").find(h) if h else -1
        if clause is None and pos >= 0:
            line_end = pos + len(h)
            before = _CLAUSE_LINE.findall(text[:line_end])
            clause = before[-1] if before else None
        if clause:
            break
    if clause is None and clause_ids:
        clause = clause_ids[0]
    if clause is None:
        clause = next((n for n in (_number(p) for p in reversed(parts)) if n), None)
    return {
        "section_title": parts[0] if parts else None,
        "subsection": parts[-1] if len(parts) > 1 else None,
        "clause_id": clause,
        "clause_ids": clause_ids,
    }

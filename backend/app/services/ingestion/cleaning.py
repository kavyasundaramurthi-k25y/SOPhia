"""Post-extraction cleaning: section identification and duplicate handling."""

from __future__ import annotations

import hashlib
import re

from app.services.ingestion.types import Block, ExtractedDocument

BOILERPLATE_RE = re.compile(
    r"^(confidential|internal use only|uncontrolled when printed|printed copies are uncontrolled)\.?$", re.I
)


def assign_sections(doc: ExtractedDocument) -> None:
    """Attach a hierarchical section path ("4. Annual Leave > 4.2 Carry-over")
    to every block so chunks can cite the exact section."""
    stack: list[tuple[int, str]] = []
    for b in doc.blocks:
        if b.type == "heading" and b.level > 0:
            while stack and stack[-1][0] >= b.level:
                stack.pop()
            stack.append((b.level, b.text))
            b.section = " > ".join(t for _, t in stack)
        else:
            b.section = " > ".join(t for _, t in stack) if stack else ("Document Header" if b.type != "heading" else "")
    if not any(b.section for b in doc.blocks):
        for b in doc.blocks:
            b.section = "Body"


def remove_duplicates(doc: ExtractedDocument) -> int:
    """Drop exact repeats of non-heading blocks (repeated disclaimers, a table
    pasted twice) and stand-alone boilerplate lines. Short repeats such as
    "Not applicable" inside a table are left alone (tables are atomic)."""
    seen: set[str] = set()
    removed = 0
    for page in doc.pages:
        kept: list[Block] = []
        for b in page.blocks:
            if b.type != "table" and BOILERPLATE_RE.match(b.text.strip()):
                removed += 1
                continue
            if b.type != "heading" and len(b.text) > 60:
                h = hashlib.sha1(re.sub(r"\W+", " ", b.text.lower()).encode()).hexdigest()
                if h in seen:
                    removed += 1
                    continue
                seen.add(h)
            kept.append(b)
        page.blocks = kept
    return removed


def clean(doc: ExtractedDocument) -> ExtractedDocument:
    dups = remove_duplicates(doc)
    assign_sections(doc)
    doc.stats["duplicate_blocks_removed"] = dups
    doc.stats["blocks"] = len(doc.blocks)
    return doc

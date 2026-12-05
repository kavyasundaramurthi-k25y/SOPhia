"""Structure-aware, token-bounded chunking with overlap.

Rules
-----
* A chunk never spans two top-level sections, so every chunk has a single,
  citable section heading.
* Tables and numbered clauses / list items are atomic units; a table larger
  than the budget is split by rows with its header row repeated.
* Long paragraphs are split on sentence boundaries, never mid-sentence.
* When a section continues into a new chunk, the trailing non-table units of
  the previous chunk (up to ``overlap_tokens``) are repeated for context.
* The text that gets embedded is prefixed with "title | section" (contextual
  chunk headers) while the stored display text stays verbatim.
"""

from __future__ import annotations

from dataclasses import dataclass

from app.services.ingestion.types import Block, ChunkData, ExtractedDocument
from app.utils.text import count_tokens, split_sentences


@dataclass
class _Unit:
    text: str
    page: int
    section: str
    top: str
    is_table: bool
    tokens: int


def _units(doc: ExtractedDocument, max_tokens: int) -> list[_Unit]:
    units: list[_Unit] = []
    pending: list[Block] = []
    for b in doc.blocks:
        if b.type == "heading":
            if b.level == 0:  # document title – not content of a section
                continue
            pending.append(b)
            continue
        top = b.section.split(" > ")[0] if b.section else ""
        pieces: list[str]
        if b.type == "table":
            pieces = _split_table(b.text, max_tokens)
        elif b.type == "paragraph" and count_tokens(b.text) > max_tokens:
            pieces, buf = [], ""
            for s in split_sentences(b.text):
                if buf and count_tokens(buf + " " + s) > max_tokens * 0.8:
                    pieces.append(buf)
                    buf = s
                else:
                    buf = f"{buf} {s}".strip()
            if buf:
                pieces.append(buf)
        else:
            pieces = [b.text]
        for i, piece in enumerate(pieces):
            text = piece
            if i == 0:
                heads = [h.text for h in pending if b.section.startswith(h.section)]
                if heads:
                    text = "\n".join(heads + [piece])
            units.append(_Unit(text, b.page, b.section, top, b.type == "table", count_tokens(text)))
        pending = []
    return units


def _split_table(md: str, max_tokens: int) -> list[str]:
    if count_tokens(md) <= max_tokens:
        return [md]
    lines = md.splitlines()
    header, rows = lines[:2], lines[2:]
    out, buf = [], []
    for r in rows:
        if buf and count_tokens("\n".join(header + buf + [r])) > max_tokens:
            out.append("\n".join(header + buf))
            buf = []
        buf.append(r)
    if buf:
        out.append("\n".join(header + buf))
    return out


def chunk_document(doc: ExtractedDocument, title: str, max_tokens: int = 220, overlap_tokens: int = 40) -> list[ChunkData]:
    units = _units(doc, max_tokens)
    chunks: list[ChunkData] = []
    current: list[_Unit] = []

    def emit(cur: list[_Unit]) -> None:
        if not cur:
            return
        text = "\n".join(u.text for u in cur)
        # Section of a chunk = deepest section of its first non-overlap unit
        section = cur[0].section or "Body"
        for u in cur:
            if not getattr(u, "_overlap", False):
                section = u.section or section
                break
        chunks.append(
            ChunkData(
                position=len(chunks),
                text=text,
                embed_text=f"{title} | {section}\n{text}",
                page_start=min(u.page for u in cur),
                page_end=max(u.page for u in cur),
                section=section,
                token_count=count_tokens(text),
                has_table=any(u.is_table for u in cur),
            )
        )

    for u in units:
        cur_tokens = sum(x.tokens for x in current)
        new_top = bool(current) and u.top != current[-1].top
        # also start a new chunk at a sub-section boundary once the chunk is
        # substantial, so citations point at a precise section
        new_sub = bool(current) and u.section != current[-1].section and cur_tokens >= 0.35 * max_tokens
        overflow = bool(current) and cur_tokens + u.tokens > max_tokens
        if new_top or new_sub or overflow:
            emit(current)
            carry: list[_Unit] = []
            if overflow and not (new_top or new_sub) and overlap_tokens > 0:
                acc = 0
                for prev in reversed(current):
                    if prev.is_table or acc + prev.tokens > overlap_tokens:
                        break
                    carry.insert(0, _Unit(prev.text, prev.page, prev.section, prev.top, False, prev.tokens))
                    carry[0]._overlap = True  # type: ignore[attr-defined]
                    acc += prev.tokens
                if acc + u.tokens > max_tokens:
                    carry = []
            current = carry
        current.append(u)
    emit(current)
    return chunks

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class Block:
    """A structural unit of a document page."""

    type: str  # heading | paragraph | list_item | table
    text: str
    page: int
    level: int = 0  # heading level (1 = top) – 0 for non-headings
    section: str = ""  # filled by the section identifier

    def to_dict(self) -> dict:
        return {"type": self.type, "text": self.text, "page": self.page, "level": self.level, "section": self.section}


@dataclass
class PageContent:
    number: int
    blocks: list[Block] = field(default_factory=list)

    @property
    def text(self) -> str:
        return "\n\n".join(b.text for b in self.blocks)


@dataclass
class ExtractedDocument:
    pages: list[PageContent]
    title_hint: str | None = None
    raw_metadata: dict = field(default_factory=dict)  # file-level metadata (PDF info, DOCX core props)
    stats: dict = field(default_factory=dict)

    @property
    def blocks(self) -> list[Block]:
        return [b for p in self.pages for b in p.blocks]

    @property
    def full_text(self) -> str:
        return "\n\n".join(p.text for p in self.pages)


@dataclass
class ChunkData:
    position: int
    text: str
    embed_text: str
    page_start: int
    page_end: int
    section: str
    token_count: int
    has_table: bool

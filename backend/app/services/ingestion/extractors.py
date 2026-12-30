"""Format specific extraction into a common page/block structure.

PDF  – PyMuPDF: font-size aware heading detection, native table detection
       (tables are serialised as Markdown and excluded from the text flow so
       their content is never duplicated or scrambled), positional data kept
       for header/footer removal.
DOCX – python-docx: body order preserved (paragraphs and tables interleaved),
       heading styles, explicit page breaks used for page numbers.
MD   – headings, pipe tables, lists; form-feed or <!-- pagebreak --> = new page.
TXT  – heading heuristics (numbered/ALL CAPS lines), form-feed = new page.
"""

from __future__ import annotations

import io
import logging
import re
import statistics
import zipfile
from collections import Counter
from pathlib import Path

from app.core.config import get_settings
from app.core.errors import SophiaError, UnsupportedFile, ValidationFailed
from app.services.ingestion.types import Block, ExtractedDocument, PageContent
from app.utils.text import normalize_whitespace

log = logging.getLogger(__name__)
SUPPORTED_EXTENSIONS = {".pdf": "pdf", ".docx": "docx", ".md": "md", ".markdown": "md", ".txt": "txt"}
BULLET_RE = re.compile(r"^\s*(?:[•▪◦●\-\*–]|\(?[a-z]\)|\(?[ivx]+\))\s+", re.I)
NUMBERED_HEADING_RE = re.compile(r"^(\d+(?:\.\d+){0,3})[.)]?\s+([A-Z][^\n]{1,90})$")
CLAUSE_RE = re.compile(r"^(\d+(?:\.\d+){1,3})[.)]?\s+\S")


def detect_file_type(filename: str) -> str:
    ext = Path(filename).suffix.lower()
    if ext not in SUPPORTED_EXTENSIONS:
        raise UnsupportedFile(f"Unsupported file type '{ext or 'none'}'. Allowed: PDF, DOCX, TXT, Markdown.")
    return SUPPORTED_EXTENSIONS[ext]


def sniff_content(data: bytes, file_type: str) -> None:
    """Validate magic bytes so a renamed binary is not parsed as a policy."""
    if file_type == "pdf" and not data.startswith(b"%PDF"):
        raise UnsupportedFile("File has a .pdf extension but is not a PDF.")
    if file_type == "docx" and not data.startswith(b"PK"):
        raise UnsupportedFile("File has a .docx extension but is not a DOCX (zip) package.")
    if file_type in ("md", "txt"):
        if b"\x00" in data[:4096]:
            raise UnsupportedFile("Text file contains binary content.")
        try:
            data.decode("utf-8")
        except UnicodeDecodeError as exc:
            raise UnsupportedFile("Text files must be UTF-8 encoded.") from exc


def extract(data: bytes, file_type: str) -> ExtractedDocument:
    fn = {"pdf": extract_pdf, "docx": extract_docx, "md": extract_markdown, "txt": extract_text}[file_type]
    try:
        doc = fn(data)
    except SophiaError:
        raise
    except Exception as exc:  # noqa: BLE001 - damaged files fail anywhere inside the parsers
        log.warning("Extraction of a %s file failed: %s", file_type, exc)
        raise ValidationFailed(f"The {file_type.upper()} file is damaged or uses an unsupported structure.") from exc
    if not any(p.blocks for p in doc.pages):
        raise ValidationFailed("No extractable text found (scanned PDFs need OCR, which is not enabled).")
    return doc


# --------------------------------------------------------------------- tables
def table_to_markdown(rows: list[list[str | None]]) -> str:
    clean = [[normalize_whitespace(c or "").replace("\n", " ").replace("|", "/") for c in r] for r in rows]
    clean = [r for r in clean if any(c for c in r)]
    if not clean:
        return ""
    width = max(len(r) for r in clean)
    clean = [r + [""] * (width - len(r)) for r in clean]
    header, body = clean[0], clean[1:]
    lines = ["| " + " | ".join(header) + " |", "|" + "---|" * width]
    lines += ["| " + " | ".join(r) + " |" for r in body]
    return "\n".join(lines)


# ------------------------------------------------------------------------ PDF
def _line_key(text: str) -> str:
    return re.sub(r"\d+", "#", text.strip().lower())


def extract_pdf(data: bytes) -> ExtractedDocument:
    import pymupdf

    try:
        pdf = pymupdf.open(stream=data, filetype="pdf")
    except Exception as exc:  # noqa: BLE001
        raise ValidationFailed(f"Could not open PDF: {exc}") from exc
    if pdf.needs_pass:
        raise ValidationFailed("The PDF is password-protected. Remove the password and upload it again.")
    if pdf.page_count > get_settings().max_pdf_pages:
        raise ValidationFailed(f"The PDF has {pdf.page_count} pages; the limit is {get_settings().max_pdf_pages}.")

    raw_pages: list[list[dict]] = []
    sizes: list[float] = []
    tables_found = 0
    for page in pdf:
        height = page.rect.height
        items: list[dict] = []
        table_rects = []
        try:
            tabs = page.find_tables()
            for t in tabs.tables:
                rows = t.extract()
                md = table_to_markdown(rows)
                if md and len(rows) >= 2:
                    table_rects.append(pymupdf.Rect(t.bbox))
                    items.append({"kind": "table", "text": md, "y": t.bbox[1], "size": 0, "bold": False, "band": "body"})
                    tables_found += 1
        except Exception:  # noqa: BLE001 - table finder is best effort
            pass

        for b in page.get_text("dict")["blocks"]:
            if b.get("type") != 0:
                continue
            rect = pymupdf.Rect(b["bbox"])
            if any(rect.intersects(tr) and (rect & tr).get_area() > 0.5 * rect.get_area() for tr in table_rects):
                continue
            for line in b["lines"]:
                spans = [s for s in line["spans"] if s["text"].strip()]
                if not spans:
                    continue
                text = "".join(s["text"] for s in spans).strip()
                size = max(s["size"] for s in spans)
                bold = all(("bold" in s["font"].lower()) or (s["flags"] & 16) for s in spans)
                y0 = line["bbox"][1]
                band = "header" if y0 < height * 0.08 else "footer" if y0 > height * 0.92 else "body"
                items.append({"kind": "line", "text": text, "y": y0, "size": round(size, 1), "bold": bold, "band": band,
                              "x": line["bbox"][0]})
                sizes.append(round(size, 1))
        items.sort(key=lambda i: i["y"])
        raw_pages.append(items)

    meta = {k: v for k, v in (pdf.metadata or {}).items() if v}
    n_pages = len(raw_pages)
    body_size = statistics.median(sizes) if sizes else 10.0

    # Header/footer removal: lines in the top/bottom band whose digit-normalised
    # text repeats on >= 50% of pages, plus explicit page-number lines.
    band_counts = Counter(
        _line_key(i["text"]) for items in raw_pages for i in items if i["kind"] == "line" and i["band"] != "body"
    )
    repeated = {k for k, c in band_counts.items() if n_pages >= 2 and c >= max(2, 0.5 * n_pages)}
    page_num_re = re.compile(r"^(page\s*)?\d+(\s*(of|/)\s*\d+)?$", re.I)
    removed = 0

    pages: list[PageContent] = []
    title_hint = None
    for pno, items in enumerate(raw_pages, start=1):
        blocks: list[Block] = []
        para: list[str] = []
        last_li_x: float | None = None

        def flush(para=para, blocks=blocks, pno=pno):
            if para:
                blocks.append(Block("paragraph", " ".join(para), pno))
                para.clear()

        for it in items:
            if it["kind"] == "table":
                flush()
                blocks.append(Block("table", it["text"], pno))
                last_li_x = None
                continue
            text = it["text"]
            if it["band"] != "body" and (_line_key(text) in repeated or page_num_re.match(text)):
                removed += 1
                continue
            is_heading = (it["size"] >= body_size * 1.15 or (it["bold"] and len(text) < 90)) and len(text) < 120
            if is_heading and not text.endswith((".", ",", ";")):
                flush()
                level = 1 if it["size"] >= body_size * 1.5 else 2 if it["size"] >= body_size * 1.15 else 3
                m = NUMBERED_HEADING_RE.match(text)
                if m:
                    level = min(3, m.group(1).count(".") + 1 + (0 if level > 1 else 0))
                if title_hint is None and pno == 1 and it["size"] >= body_size * 1.5:
                    title_hint = text
                    blocks.append(Block("heading", text, pno, level=0))
                else:
                    blocks.append(Block("heading", text, pno, level=level))
                continue
            if BULLET_RE.match(text) or CLAUSE_RE.match(text):
                flush()
                blocks.append(Block("list_item", text, pno))
                last_li_x = it.get("x", 0)
                continue
            # continuation of a list item that wrapped onto the next line (same indent)
            if blocks and blocks[-1].type == "list_item" and not para and last_li_x is not None \
                    and abs(it.get("x", 0) - last_li_x) < 3:
                blocks[-1].text += " " + text
                continue
            last_li_x = None
            para.append(text)
            if text.endswith((".", ":", "?")) and len(" ".join(para)) > 400:
                flush()
        flush()
        pages.append(PageContent(pno, _merge_wrapped(blocks)))

    stats = {"pages": n_pages, "tables": tables_found, "header_footer_lines_removed": removed, "body_font_size": body_size}
    return ExtractedDocument(pages, title_hint=title_hint or meta.get("title"), raw_metadata=meta, stats=stats)


def _merge_wrapped(blocks: list[Block]) -> list[Block]:
    """Join paragraph fragments created by visual line breaks."""
    out: list[Block] = []
    for b in blocks:
        if (
            out
            and b.type == "paragraph"
            and out[-1].type == "paragraph"
            and not out[-1].text.rstrip().endswith((".", ":", "?", "!"))
        ):
            out[-1].text = f"{out[-1].text} {b.text}"
        else:
            out.append(b)
    for b in out:
        b.text = normalize_whitespace(b.text)
    return [b for b in out if b.text]


# ----------------------------------------------------------------------- DOCX
def extract_docx(data: bytes) -> ExtractedDocument:
    import docx
    from docx.table import Table
    from docx.text.paragraph import Paragraph

    try:
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            unpacked = sum(i.file_size for i in z.infolist())
    except zipfile.BadZipFile as exc:
        raise ValidationFailed(f"Could not open DOCX: {exc}") from exc
    if unpacked > get_settings().max_docx_unpacked_mb * 1024 * 1024:
        raise ValidationFailed("The DOCX unpacks to an unreasonable size and was rejected.")
    try:
        d = docx.Document(io.BytesIO(data))
    except Exception as exc:  # noqa: BLE001
        raise ValidationFailed(f"Could not open DOCX: {exc}") from exc

    page = 1
    pages: dict[int, list[Block]] = {1: []}
    tables = 0
    title_hint = d.core_properties.title or None
    body = d.element.body
    for child in body.iterchildren():
        tag = child.tag.split("}")[-1]
        if tag == "p":
            p = Paragraph(child, d)
            xml = child.xml
            breaks_before = 'w:pageBreakBefore' in xml
            if breaks_before:
                page += 1
                pages.setdefault(page, [])
            text = normalize_whitespace(p.text)
            if text:
                style = (p.style.name if p.style is not None else "") or ""
                if style.lower() == "title":
                    title_hint = title_hint or text
                    pages[page].append(Block("heading", text, page, level=0))
                elif style.lower().startswith("heading"):
                    lvl = int(re.sub(r"\D", "", style) or 1)
                    pages[page].append(Block("heading", text, page, level=min(lvl, 3)))
                elif "list" in style.lower() or BULLET_RE.match(text) or CLAUSE_RE.match(text):
                    pages[page].append(Block("list_item", text, page))
                else:
                    pages[page].append(Block("paragraph", text, page))
            if 'w:type="page"' in xml and not breaks_before:
                page += 1
                pages.setdefault(page, [])
        elif tag == "tbl":
            t = Table(child, d)
            rows = []
            for r in t.rows:
                cells, seen = [], set()
                for c in r.cells:  # merged cells repeat – keep each once
                    if id(c._tc) in seen:
                        continue
                    seen.add(id(c._tc))
                    cells.append(c.text)
                rows.append(cells)
            md = table_to_markdown(rows)
            if md:
                pages[page].append(Block("table", md, page))
                tables += 1
    out = [PageContent(n, bl) for n, bl in sorted(pages.items()) if bl]
    meta = {
        k: getattr(d.core_properties, k)
        for k in ("title", "author", "subject", "keywords", "category")
        if getattr(d.core_properties, k, None)
    }
    return ExtractedDocument(out, title_hint=title_hint, raw_metadata=meta, stats={"pages": len(out), "tables": tables})


# -------------------------------------------------------------- Markdown/TXT
_PAGEBREAK_RE = re.compile(r"\f|<!--\s*pagebreak\s*-->", re.I)


def extract_markdown(data: bytes) -> ExtractedDocument:
    text = data.decode("utf-8")
    pages, tables, title = [], 0, None
    for pno, raw in enumerate(_PAGEBREAK_RE.split(text), start=1):
        blocks: list[Block] = []
        lines = raw.splitlines()
        i = 0
        para: list[str] = []

        def flush(para=para, blocks=blocks, pno=pno):
            if para:
                blocks.append(Block("paragraph", normalize_whitespace(" ".join(para)), pno))
                para.clear()

        while i < len(lines):
            line = lines[i].rstrip()
            s = line.strip()
            if not s:
                flush()
                i += 1
                continue
            if s.startswith("|"):
                flush()
                rows = []
                while i < len(lines) and lines[i].strip().startswith("|"):
                    cells = [c.strip() for c in lines[i].strip().strip("|").split("|")]
                    if not all(re.fullmatch(r":?-{2,}:?", c) for c in cells if c):
                        rows.append(cells)
                    i += 1
                md = table_to_markdown(rows)
                if md:
                    blocks.append(Block("table", md, pno))
                    tables += 1
                continue
            m = re.match(r"^(#{1,6})\s+(.*)", s)
            if m:
                flush()
                lvl = len(m.group(1))
                heading = m.group(2).strip()
                if lvl == 1 and title is None:
                    title = heading
                    blocks.append(Block("heading", heading, pno, level=0))
                else:
                    blocks.append(Block("heading", heading, pno, level=min(lvl - 1, 3) or 1))
                i += 1
                continue
            if re.match(r"^\s*(?:[-*+]|\d+[.)])\s+", line) or CLAUSE_RE.match(s):
                flush()
                item = re.sub(r"^\s*[-*+]\s+", "• ", s)
                i += 1
                while i < len(lines) and lines[i].startswith(("  ", "\t")) and lines[i].strip() and not re.match(
                    r"^\s*(?:[-*+]|\d+[.)])\s+", lines[i]
                ):
                    item += " " + lines[i].strip()
                    i += 1
                blocks.append(Block("list_item", _strip_md(item), pno))
                continue
            para.append(_strip_md(s))
            i += 1
        flush()
        if blocks:
            pages.append(PageContent(pno, blocks))
    return ExtractedDocument(pages, title_hint=title, stats={"pages": len(pages), "tables": tables})


def _strip_md(s: str) -> str:
    s = re.sub(r"\*\*(.+?)\*\*", r"\1", s)
    s = re.sub(r"(?<!\w)_(.+?)_(?!\w)", r"\1", s)
    s = re.sub(r"`([^`]+)`", r"\1", s)
    return re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", s)


def extract_text(data: bytes) -> ExtractedDocument:
    text = data.decode("utf-8")
    pages, title = [], None
    for pno, raw in enumerate(_PAGEBREAK_RE.split(text), start=1):
        blocks: list[Block] = []
        for para in re.split(r"\n\s*\n", raw):
            lines = [ln.strip() for ln in para.strip().splitlines() if ln.strip()]
            if not lines:
                continue
            first = lines[0]
            is_caps = first.isupper() and len(first) < 90 and len(first.split()) <= 12
            m = NUMBERED_HEADING_RE.match(first)
            if (is_caps or (m and len(lines) >= 1 and not first.endswith("."))) and len(first) < 90:
                lvl = 1 if is_caps and title is not None else (m.group(1).count(".") + 1 if m else 1)
                if title is None and pno == 1 and is_caps:
                    title = first.title()
                    blocks.append(Block("heading", first, pno, level=0))
                else:
                    blocks.append(Block("heading", first, pno, level=min(lvl, 3)))
                lines = lines[1:]
            buf: list[str] = []
            for ln in lines:
                if re.match(r"^[A-Z][A-Za-z .]{1,30}:\s+\S", ln) and len(ln) < 120:  # "Key: value" metadata line
                    if buf:
                        blocks.append(Block("paragraph", " ".join(buf), pno))
                        buf = []
                    blocks.append(Block("paragraph", ln, pno))
                elif BULLET_RE.match(ln) or CLAUSE_RE.match(ln):
                    if buf:
                        blocks.append(Block("paragraph", " ".join(buf), pno))
                        buf = []
                    blocks.append(Block("list_item", ln, pno))
                elif blocks and blocks[-1].type == "list_item" and not buf and not ln[:1].isupper():
                    blocks[-1].text += " " + ln
                else:
                    buf.append(ln)
            if buf:
                blocks.append(Block("paragraph", " ".join(buf), pno))
        for b in blocks:
            b.text = normalize_whitespace(b.text)
        if blocks:
            pages.append(PageContent(pno, blocks))
    return ExtractedDocument(pages, title_hint=title, stats={"pages": len(pages), "tables": 0})

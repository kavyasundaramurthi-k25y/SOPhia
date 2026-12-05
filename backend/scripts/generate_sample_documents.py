"""Render the sample corpus to PDF / DOCX / Markdown / TXT.

PDFs get running headers, footers with "Page n of m", a repeated
confidentiality line, varied font sizes and real table objects so that the
ingestion pipeline is exercised on realistic layouts.

    python backend/scripts/generate_sample_documents.py
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from corpus_content import DOCS  # noqa: E402

OUT = Path(__file__).resolve().parents[2] / "sample_documents"


def render_pdf(doc: dict, path: Path) -> None:
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
    from reportlab.lib.units import mm
    from reportlab.platypus import PageBreak, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

    ss = getSampleStyleSheet()
    title = ParagraphStyle("t", parent=ss["Title"], fontName="Helvetica-Bold", fontSize=20, spaceAfter=10)
    h1 = ParagraphStyle("h1", parent=ss["Heading1"], fontName="Helvetica-Bold", fontSize=14, spaceBefore=10, spaceAfter=4)
    h2 = ParagraphStyle("h2", parent=ss["Heading2"], fontName="Helvetica-Bold", fontSize=12, spaceBefore=6, spaceAfter=3)
    body = ParagraphStyle("b", parent=ss["BodyText"], fontName="Helvetica", fontSize=10, leading=14)
    li = ParagraphStyle("li", parent=body, leftIndent=12)
    cell = ParagraphStyle("c", parent=body, fontSize=9, leading=11)

    header = doc.get("header", "Meridian Dynamics | Internal")

    class Doc(SimpleDocTemplate):
        pass

    def on_page(canvas, d):
        canvas.saveState()
        canvas.setFont("Helvetica", 8)
        canvas.setFillColor(colors.grey)
        canvas.drawString(20 * mm, A4[1] - 12 * mm, header)
        canvas.drawString(20 * mm, 10 * mm, "Uncontrolled when printed. Refer to the policy portal for the current version.")
        canvas.drawRightString(A4[0] - 20 * mm, 10 * mm, f"Page {d.page} of {{TOTAL}}")
        canvas.restoreState()

    story = [Paragraph(doc["title"], title), Spacer(1, 4)]
    for kind, payload in doc["body"]:
        if kind == "h1":
            story.append(Paragraph(payload, h1))
        elif kind == "h2":
            story.append(Paragraph(payload, h2))
        elif kind == "p":
            story.append(Paragraph(payload, body))
            story.append(Spacer(1, 4))
        elif kind == "li":
            text = payload if payload[:1].isdigit() else f"• {payload}"
            story.append(Paragraph(text, li))
        elif kind == "pb":
            story.append(PageBreak())
        elif kind == "table":
            data = [[Paragraph(str(c), cell) for c in row] for row in payload]
            t = Table(data, hAlign="LEFT", colWidths=[170 / len(payload[0]) * mm] * len(payload[0]))
            t.setStyle(TableStyle([
                ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#94A3B8")),
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#E2E8F0")),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ]))
            story.append(Spacer(1, 4))
            story.append(t)
            story.append(Spacer(1, 6))

    # two passes so the footer can say "Page n of m"
    tmp = path.with_suffix(".tmp.pdf")
    d = Doc(str(tmp), pagesize=A4, topMargin=22 * mm, bottomMargin=20 * mm, leftMargin=20 * mm, rightMargin=20 * mm,
            title=f"{doc['title']}", author="Meridian Dynamics")
    d.build(list(story), onFirstPage=on_page, onLaterPages=on_page)
    import pymupdf

    total = len(pymupdf.open(str(tmp)))
    tmp.unlink()

    def on_page_final(canvas, dd):
        canvas.saveState()
        canvas.setFont("Helvetica", 8)
        canvas.setFillColor(colors.grey)
        canvas.drawString(20 * mm, A4[1] - 12 * mm, header)
        canvas.drawString(20 * mm, 10 * mm, "Uncontrolled when printed. Refer to the policy portal for the current version.")
        canvas.drawRightString(A4[0] - 20 * mm, 10 * mm, f"Page {dd.page} of {total}")
        canvas.restoreState()

    d = Doc(str(path), pagesize=A4, topMargin=22 * mm, bottomMargin=20 * mm, leftMargin=20 * mm, rightMargin=20 * mm,
            title=f"{doc['title']}", author="Meridian Dynamics")
    d.build(story, onFirstPage=on_page_final, onLaterPages=on_page_final)


def render_docx(doc: dict, path: Path) -> None:
    import docx
    from docx.enum.text import WD_BREAK
    from docx.shared import Pt

    d = docx.Document()
    d.core_properties.title = doc["title"]
    d.core_properties.author = "Meridian Dynamics"
    d.add_heading(doc["title"], level=0)
    for kind, payload in doc["body"]:
        if kind == "h1":
            d.add_heading(payload, level=1)
        elif kind == "h2":
            d.add_heading(payload, level=2)
        elif kind == "p":
            d.add_paragraph(payload)
        elif kind == "li":
            if payload[:1].isdigit():
                d.add_paragraph(payload)
            else:
                d.add_paragraph(payload, style="List Bullet")
        elif kind == "pb":
            d.add_paragraph().add_run().add_break(WD_BREAK.PAGE)
        elif kind == "table":
            t = d.add_table(rows=len(payload), cols=len(payload[0]))
            t.style = "Table Grid"
            for r, row in enumerate(payload):
                for c, val in enumerate(row):
                    t.cell(r, c).text = str(val)
                    for p in t.cell(r, c).paragraphs:
                        for run in p.runs:
                            run.font.size = Pt(9)
                            run.bold = r == 0
            d.add_paragraph()
    d.save(str(path))


def main() -> None:
    for doc in DOCS:
        folder = OUT / doc["folder"]
        folder.mkdir(parents=True, exist_ok=True)
        path = folder / doc["filename"]
        if path.suffix == ".pdf":
            render_pdf(doc, path)
        elif path.suffix == ".docx":
            render_docx(doc, path)
        elif path.suffix == ".md":
            path.write_text(doc["md_body"], encoding="utf-8")
        else:
            path.write_text(doc["text_body"], encoding="utf-8")
        print(f"wrote {path.relative_to(OUT.parent)}")


if __name__ == "__main__":
    main()

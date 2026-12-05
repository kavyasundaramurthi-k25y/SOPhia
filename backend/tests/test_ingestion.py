import io

import pytest

from app.core.errors import UnsupportedFile, ValidationFailed
from app.services.ingestion.chunker import chunk_document
from app.services.ingestion.cleaning import clean
from app.services.ingestion.extractors import detect_file_type, extract, sniff_content
from app.services.ingestion.metadata import extract_metadata, normalize_version, version_key
from app.services.ingestion.pipeline import validate_upload
from tests.conftest import SAMPLES


def load(rel: str):
    path = SAMPLES / rel
    data = path.read_bytes()
    doc = clean(extract(data, detect_file_type(path.name)))
    return doc, path.name


# ------------------------------------------------------------------- PDF
def test_pdf_pages_tables_and_header_footer_removal():
    doc, _ = load("hr/HR-POL-001_Leave_Policy_v3.0.pdf")
    assert len(doc.pages) == 3
    assert doc.stats["tables"] >= 2
    assert doc.stats["header_footer_lines_removed"] >= 6
    text = doc.full_text
    assert "Uncontrolled when printed" not in text  # repeated footer removed
    assert "Page 1 of 3" not in text
    assert "Meridian Dynamics | Leave Policy | Internal" not in text  # running header removed
    # body content preserved, including numbered clauses
    assert "3.2.1 Up to 10 unused annual leave days" in text
    tables = [b for b in doc.blocks if b.type == "table"]
    assert any("| Annual leave | 20 days (22 days after 5 years) |" in t.text for t in tables)


def test_pdf_page_numbers_preserved_on_blocks():
    doc, _ = load("hr/HR-POL-001_Leave_Policy_v3.0.pdf")
    sick = next(b for b in doc.blocks if "12 days of paid sick leave" in b.text)
    assert sick.page == 2
    summary = next(b for b in doc.blocks if b.type == "table" and "Marriage leave" in b.text)
    assert summary.page == 3


def test_pdf_wrapped_list_items_are_joined():
    doc, _ = load("hr/HR-POL-001_Leave_Policy_v3.0.pdf")
    item = next(b for b in doc.blocks if b.text.startswith("3.3.4"))
    assert item.type == "list_item"
    assert item.text.endswith("HR Business Partner.")


# ------------------------------------------------------------------ DOCX
def test_docx_headings_tables_and_page_breaks():
    doc, _ = load("finance/FIN-SOP-011_Procurement_and_Equipment_Purchase_SOP.docx")
    assert len(doc.pages) == 2  # explicit page break honoured
    headings = [b.text for b in doc.blocks if b.type == "heading"]
    assert "2. Approval Matrix" in headings
    matrix = next(b for b in doc.blocks if b.type == "table" and "Required approvers" in b.text)
    assert "| 10,001 to 50,000 | VP and Finance Controller | 3 competitive quotes |" in matrix.text
    assert matrix.section == "2. Approval Matrix"
    laptops = next(b for b in doc.blocks if "refreshed every 4 years" in b.text)
    assert laptops.page == 2


# -------------------------------------------------------------- MD / TXT
def test_markdown_tables_lists_and_pagebreak():
    doc, _ = load("hr/HR-SOP-002_Employee_Onboarding_SOP.md")
    assert len(doc.pages) == 2
    items = [b.text for b in doc.blocks if b.type == "list_item"]
    assert any("Government-issued photo identification" in i for i in items)
    assert sum(b.type == "table" for b in doc.blocks) == 2


def test_text_numbered_clauses_and_caps_headings():
    doc, _ = load("hr/HR-GDL-007_Leave_of_Absence_Unpaid_Guidelines.txt")
    sections = {b.section for b in doc.blocks if b.type != "heading"}
    assert "3. DURATION" in sections
    clause = next(b for b in doc.blocks if b.text.startswith("3.1"))
    assert clause.type == "list_item"


# ------------------------------------------------------------- metadata
@pytest.mark.parametrize("rel, expected", [
    ("hr/HR-POL-001_Leave_Policy_v3.0.pdf", {"policy_id": "HR-POL-001", "version": "3.0", "effective_date": "2025-04-01",
                                             "department": "HR & Benefits", "declared_status": "active"}),
    ("hr/HR-POL-001_Leave_Policy_v2.0.docx", {"policy_id": "HR-POL-001", "version": "2.0", "declared_status": "superseded"}),
    ("hr/HR-GDL-007_Leave_of_Absence_Unpaid_Guidelines.txt", {"policy_id": "HR-GDL-007", "version": "1.2",
                                                              "owner": "HR Business Partner Team"}),
    ("hr/HR-CNF-009_Compensation_Review_Guideline.md", {"visibility": "restricted", "department": "HR & Benefits"}),
    ("finance/FIN-POL-003_Travel_and_Expense_Policy_v4.0.pdf", {"title": "Travel and Expense Policy", "category": "Policy"}),
])
def test_metadata_extraction(rel, expected):
    doc, name = load(rel)
    meta, _ = extract_metadata(doc, name)
    for k, v in expected.items():
        assert meta[k] == v, (k, meta[k])


def test_metadata_overrides_take_precedence():
    doc, name = load("operations/OPS-SOP-012_Change_Management_SOP.md")
    meta, _ = extract_metadata(doc, name, {"version": "4", "department": "it security"})
    assert meta["version"] == "4.0"
    assert meta["department"] == "IT Security"


def test_version_identification_and_ordering():
    assert normalize_version("Version 3") == "3.0"
    assert normalize_version("v2.1") == "2.1"
    assert version_key("10.0") > version_key("9.2") > version_key("9.10")[:1]


# -------------------------------------------------------------- chunking
def test_chunks_keep_tables_whole_and_carry_metadata():
    doc, _ = load("operations/OPS-SOP-007_Production_Incident_Escalation_SOP_v2.0.pdf")
    chunks = chunk_document(doc, "Production Incident Escalation SOP", max_tokens=220, overlap_tokens=40)
    sev = [c for c in chunks if "| SEV1 |" in c.text]
    assert len(sev) == 1 and sev[0].has_table
    assert "| SEV4 |" in sev[0].text  # whole table in one chunk
    assert sev[0].section == "2. Severity Levels"
    assert all(c.page_start >= 1 and c.section for c in chunks)
    assert all(c.embed_text.startswith("Production Incident Escalation SOP | ") for c in chunks)


def test_chunks_never_span_top_level_sections():
    doc, _ = load("hr/HR-POL-001_Leave_Policy_v3.0.pdf")
    for c in chunk_document(doc, "Leave Policy"):
        tops = {line.split(" ")[0] for line in c.text.splitlines() if line[:1].isdigit() and ". " in line[:4]}
        assert len(tops) <= 1


def test_overlap_when_section_is_split():
    doc, _ = load("operations/OPS-SOP-007_Production_Incident_Escalation_SOP_v2.0.pdf")
    chunks = chunk_document(doc, "SOP", max_tokens=60, overlap_tokens=30)
    esc = [c for c in chunks if c.section.startswith("3. Escalation")]
    assert len(esc) >= 2
    # consecutive chunks of the same section share at least one clause
    shared = any(set(a.text.splitlines()) & set(b.text.splitlines()) for a, b in zip(esc, esc[1:], strict=False))
    assert shared


def test_large_table_split_repeats_header():
    from app.services.ingestion.chunker import _split_table

    md = "| A | B |\n|---|---|\n" + "\n".join(f"| row {i} | value {i} with some words |" for i in range(60))
    parts = _split_table(md, 80)
    assert len(parts) > 1
    assert all(p.startswith("| A | B |\n|---|---|") for p in parts)


# ------------------------------------------------------------ validation
def test_rejects_unsupported_and_spoofed_files():
    with pytest.raises(UnsupportedFile):
        detect_file_type("malware.exe")
    with pytest.raises(UnsupportedFile):
        sniff_content(b"MZ\x90\x00 not a pdf", "pdf")
    with pytest.raises(UnsupportedFile):
        sniff_content(b"\x00\x01binary", "txt")
    with pytest.raises(ValidationFailed):
        validate_upload("empty.md", b"")


def test_scanned_or_empty_pdf_is_rejected():
    import pymupdf

    pdf = pymupdf.open()
    pdf.new_page()
    buf = io.BytesIO(pdf.tobytes())
    with pytest.raises(ValidationFailed):
        extract(buf.getvalue(), "pdf")

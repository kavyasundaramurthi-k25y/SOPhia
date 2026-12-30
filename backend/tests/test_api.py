import os
import time

from tests.conftest import SAMPLES

API = "/api/v1"


def wait_ready(client, headers, doc_id, timeout=60):
    t0 = time.time()
    while time.time() - t0 < timeout:
        d = client.get(f"{API}/documents/{doc_id}", headers=headers).json()
        if d["processing_status"] in ("ready", "failed"):
            return d
        time.sleep(0.2)
    raise AssertionError("document did not finish processing")


def test_health(client):
    r = client.get(f"{API}/system/health")
    assert r.status_code == 200
    body = r.json()
    assert body["components"]["qdrant"]["status"] == "ok"
    assert body["components"]["embedding_model"]["detail"]["backend"] == (
        "sentence-transformers" if os.environ.get("SOPHIA_TEST_REAL_MODELS") else "wordllama")
    assert body["components"]["indexing"]["detail"]["ready"] >= 17


def test_auth_required(client):
    assert client.get(f"{API}/documents").status_code == 401
    r = client.get(f"{API}/documents", headers={"Authorization": "Bearer forged.token"})
    assert r.status_code == 401


def test_document_list_respects_permissions(client, users):
    ana = {d["policy_id"] for d in client.get(f"{API}/documents", headers=users["ana.employee"]).json()}
    raj = {d["policy_id"] for d in client.get(f"{API}/documents", headers=users["raj.hr"]).json()}
    assert "HR-CNF-009" not in ana and "HR-CNF-009" in raj
    # restricted documents look like they do not exist
    assert client.get(f"{API}/documents/HR-CNF-009_v1.0", headers=users["ana.employee"]).status_code == 404


def test_upload_flow_and_versioning(client, users):
    md = (b"# Expense Approval Note\n\n| Field | Value |\n|---|---|\n| Policy ID | FIN-GDL-099 |\n| Version | 1.0 |\n"
          b"| Effective Date | 2024-01-01 |\n| Department | Finance |\n\n## 1. Rule\n\nSnack budgets are capped at $12 per person.\n")
    r = client.post(f"{API}/documents/upload", headers=users["admin"],
                    files={"file": ("FIN-GDL-099_note.md", md, "text/markdown")})
    assert r.status_code == 202, r.text
    doc = wait_ready(client, users["admin"], r.json()["id"])
    assert doc["processing_status"] == "ready" and doc["status"] == "active"
    assert [s["stage"] for s in doc["processing_log"]][-1] == "ready"

    v2 = md.replace(b"| Version | 1.0 |", b"| Version | 2.0 |").replace(b"2024-01-01", b"2025-01-01").replace(b"$12", b"$15")
    r2 = client.post(f"{API}/documents/upload", headers=users["admin"],
                     files={"file": ("FIN-GDL-099_note_v2.md", v2, "text/markdown")})
    wait_ready(client, users["admin"], r2.json()["id"])
    v1 = client.get(f"{API}/documents/FIN-GDL-099_v1.0", headers=users["admin"]).json()
    assert v1["status"] == "superseded"

    cmp = client.get(f"{API}/documents/compare", params={"old": "FIN-GDL-099_v1.0", "new": "FIN-GDL-099_v2.0"},
                     headers=users["admin"]).json()
    assert cmp["summary"]["modified"] >= 1
    assert any("$15" in c.get("new_text", "") for c in cmp["changes"])

    dup = client.post(f"{API}/documents/upload", headers=users["admin"], files={"file": ("again.md", md, "text/markdown")})
    assert dup.status_code == 409

    assert client.delete(f"{API}/documents/FIN-GDL-099_v2.0", headers=users["admin"]).status_code == 204
    assert client.get(f"{API}/documents/FIN-GDL-099_v1.0", headers=users["admin"]).json()["status"] == "active"
    client.delete(f"{API}/documents/FIN-GDL-099_v1.0", headers=users["admin"])


def test_invalid_uploads_rejected(client, users):
    r = client.post(f"{API}/documents/upload", headers=users["admin"],
                    files={"file": ("tool.exe", b"MZ\x90\x00", "application/octet-stream")})
    assert r.status_code == 415
    r = client.post(f"{API}/documents/upload", headers=users["admin"],
                    files={"file": ("fake.pdf", b"not really a pdf", "application/pdf")})
    assert r.status_code == 415
    r = client.post(f"{API}/documents/upload", headers=users["ana.employee"],
                    files={"file": ("x.md", b"# x\n\ntext", "text/markdown")})
    assert r.status_code == 403


def test_pages_chunks_and_file(client, users):
    h = users["ana.employee"]
    pages = client.get(f"{API}/documents/HR-POL-001_v3.0/pages", headers=h).json()
    assert len(pages) == 3 and pages[0]["blocks"]
    chunks = client.get(f"{API}/documents/HR-POL-001_v3.0/chunks", headers=h).json()
    assert chunks and all("qdrant_point_id" in c for c in chunks)
    f = client.get(f"{API}/documents/HR-POL-001_v3.0/file", headers=h)
    assert f.status_code == 200 and f.content.startswith(b"%PDF")
    assert (SAMPLES / "hr" / "HR-POL-001_Leave_Policy_v3.0.pdf").read_bytes() == f.content


def test_chat_history_and_feedback(client, users):
    h = users["ana.employee"]
    r = client.post(f"{API}/chat/query", headers=h, json={"question": "What is the international travel per diem limit?"})
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "verified" and body["citations"] and body["verification"].startswith("Verified from")
    assert body["retrieval"]["dense_candidates"] and body["retrieval"]["sparse_candidates"]
    hist = client.get(f"{API}/chat/history", headers=h).json()
    assert hist[0]["id"] == body["query_id"]
    fb = client.post(f"{API}/feedback", headers=h, json={"query_id": body["query_id"], "rating": "up"})
    assert fb.status_code == 201
    # another user's query cannot be rated
    assert client.post(f"{API}/feedback", headers=users["raj.hr"], json={"query_id": body["query_id"], "rating": "down"}).status_code == 404


def test_chat_validation(client, users):
    r = client.post(f"{API}/chat/query", headers=users["ana.employee"], json={"question": "  "})
    assert r.status_code == 422
    r = client.post(f"{API}/chat/query", headers=users["ana.employee"], json={"question": "hi there", "department": "Legal"})
    assert r.status_code == 422


def test_retrieval_search_requires_technical_role(client, users):
    body = {"query": "SEV1 acknowledgement", "mode": "hybrid_rerank"}
    assert client.post(f"{API}/retrieval/search", headers=users["ana.employee"], json=body).status_code == 403
    r = client.post(f"{API}/retrieval/search", headers=users["dev.eval"], json=body)
    assert r.status_code == 200
    out = r.json()
    assert out["dense"] and out["sparse"] and out["fused"] and out["reranked"]


def test_analytics_and_metrics(client, users):
    assert client.get(f"{API}/analytics/overview", headers=users["ana.employee"]).status_code == 403
    ov = client.get(f"{API}/analytics/overview", headers=users["admin"]).json()
    assert ov["documents"]["total"] >= 17 and ov["queries"]["total"] >= 1
    m = client.get(f"{API}/system/metrics", headers=users["dev.eval"]).json()
    assert m["requests"] > 0 and m["routes"]

import pytest

from app.core.security import DEMO_USERS
from app.services.embeddings.sparse import BuiltinBM25
from app.services.retrieval.filters import SearchScope
from app.services.retrieval.hybrid import get_retriever, reference_rrf

ANA = DEMO_USERS["ana.employee"]
RAJ = DEMO_USERS["raj.hr"]


@pytest.fixture(scope="module")
def r(indexed):
    return get_retriever()


def test_dense_retrieval_finds_semantic_match(r):
    # no keyword overlap with "Remote Work Policy" / "work from home"
    res = r.search("telecommuting from my house", user=ANA, mode="dense")
    assert res.final[0].payload["policy_id"] == "HR-POL-004"
    assert res.dense and not res.sparse  # only the dense branch ran


def test_bm25_retrieval_exact_identifier(r):
    res = r.search("extension 4444", user=ANA, mode="sparse")
    assert "4444" in res.final[0].text
    assert res.final[0].payload["policy_id"] == "ITS-POL-001"


def test_builtin_bm25_weights():
    enc = BuiltinBM25()
    doc = enc.encode_documents(["receipt receipt receipt expense"])[0]
    q = enc.encode_query("receipts for expenses")
    assert set(q.indices) <= set(doc.indices)  # stemming aligns query and document
    assert all(v == 1.0 for v in q.values)
    weights = dict(zip(doc.indices, doc.values, strict=True))
    receipt_id = enc._hash(enc._stem("receipt"))
    assert weights[receipt_id] == max(weights.values())  # tf saturation still ranks the frequent term highest


def test_hybrid_executes_both_branches_and_matches_reference_rrf(r):
    res = r.search("international per diem limit", user=ANA, mode="hybrid", inspect=True, fused_limit=10,
                   dense_k=30, sparse_k=30, rrf_k=60)
    assert res.dense and res.sparse and res.fused
    expected = reference_rrf([[h.chunk_id for h in res.dense], [h.chunk_id for h in res.sparse]], k=60)
    exp_scores = dict(expected)
    for h in res.fused:
        assert h.fused_score == pytest.approx(exp_scores[h.chunk_id], rel=1e-6)
        assert h.dense_rank is not None or h.sparse_rank is not None
    top_expected = [c for c, _ in expected[: len(res.fused)]]
    assert {h.chunk_id for h in res.fused[:3]} <= set(top_expected[:5])


def test_reranking_reorders_and_preserves_metadata(r):
    res = r.search("What is the hotel cap in London?", user=ANA, mode="hybrid_rerank", inspect=True)
    assert res.reranked and len(res.final) <= 5
    scores = [h.rerank_score for h in res.reranked]
    assert scores == sorted(scores, reverse=True)
    top = res.final[0]
    assert top.payload["policy_id"] == "FIN-POL-003" and top.fused_rank is not None
    for key in ("document_id", "page_number", "section", "version", "status"):
        assert key in top.payload


def test_department_filter(r):
    res = r.search("approval", user=ANA, scope=SearchScope(department="Finance"), mode="hybrid")
    assert res.final and all(h.payload["department"] == "Finance" for h in res.final)


def test_restricted_documents_hidden_from_other_departments(r):
    q = "merit increase budget salary review"
    ana = r.search(q, user=ANA, mode="hybrid", inspect=True)
    assert all(h.payload["policy_id"] != "HR-CNF-009" for h in ana.dense + ana.sparse + ana.fused)
    raj = r.search(q, user=RAJ, mode="hybrid")
    assert raj.final[0].payload["policy_id"] == "HR-CNF-009"


def test_active_scope_excludes_superseded_versions(r):
    res = r.search("annual leave days entitlement", user=ANA, mode="hybrid", inspect=True)
    assert all(h.payload["status"] == "active" for h in res.dense + res.sparse + res.fused)
    hist = r.search("annual leave days entitlement", user=ANA, scope=SearchScope(version_scope="all"), mode="hybrid")
    assert any(h.payload["status"] == "superseded" for h in hist.final)


def test_versions_resolved_after_ingestion(indexed):
    from app.database.session import session_scope
    from app.models.orm import Document

    with session_scope() as s:
        status = {d.id: d.status for d in s.query(Document).filter(Document.policy_id == "HR-POL-001")}
    assert status == {"HR-POL-001_v1.0": "superseded", "HR-POL-001_v2.0": "superseded", "HR-POL-001_v3.0": "active"}


def test_context_selection_respects_budget_and_diversity(r):
    from app.core.config import get_settings
    from app.services.context.manager import build_context
    from app.services.context.query_analysis import analyse

    q = "What are the steps for production incident escalation?"
    res = r.search(q, user=ANA, mode="hybrid_rerank", rerank_top_n=10)
    ctx = build_context(q, res.reranked, analyse(q), max_tokens=400)
    assert ctx.sufficient and ctx.evidence
    assert ctx.token_count <= 400
    assert len(ctx.evidence) <= get_settings().max_context_chunks
    assert ctx.evidence[0].payload["policy_id"] == "OPS-SOP-007"

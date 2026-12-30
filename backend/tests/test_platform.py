"""Accounts, rate limits, upload safety, streaming, date-based version
resolution, health, dashboard and the LLM transport."""

import io
import json
import zipfile

import httpx
import pytest

from app.core import ratelimit
from app.core.config import get_settings
from app.core.errors import ValidationFailed
from app.core.security import DEMO_USERS
from app.services.context.dates import is_past, parse_period
from app.services.generation import llm as llm_mod
from app.services.generation.answerer import AskOptions, answer_question
from app.services.generation.llm import Gemini, Groq, LLMError, OpenAICompatible
from app.services.generation.prompts import ABSTAIN_MESSAGE
from app.services.generation.structured import parse_llm_output
from app.services.ingestion.clauses import clause_fields
from app.services.ingestion.extractors import extract
from tests.test_api import API, wait_ready

LEAVE = "How many days of annual leave did full-time employees get"


def policy(pid: str, version: str, date: str, rule: str) -> bytes:
    return (f"# Test Policy {pid}\n\n| Field | Value |\n|---|---|\n| Policy ID | {pid} |\n| Version | {version} |\n"
            f"| Effective Date | {date} |\n| Department | Finance |\n\n## 1. Rule\n\n1.1 {rule}\n").encode()


def upload(client, headers, name, data, **form):
    return client.post(f"{API}/documents/upload", headers=headers, files={"file": (name, data)}, data=form)


# ------------------------------------------------------------- accounts
@pytest.fixture
def password_mode(client, monkeypatch):
    from app.core.security import ensure_admin_account
    from app.database.session import session_scope
    from app.models.orm import UserAccount

    s = get_settings()
    monkeypatch.setattr(s, "auth_mode", "password")
    monkeypatch.setattr(s, "admin_password", "correct-horse-battery")
    ensure_admin_account()
    yield
    with session_scope() as db:
        db.query(UserAccount).delete()


def sign_in(client, username, password=None):
    return client.post(f"{API}/auth/login", json={"username": username, "password": password})


def test_password_mode_lifecycle(client, password_mode):
    assert client.get(f"{API}/auth/config").json()["mode"] == "password"
    assert client.get(f"{API}/auth/users").json() == []
    assert sign_in(client, "admin").status_code == 401
    wrong, unknown = sign_in(client, "admin", "nope"), sign_in(client, "ana.employee", "nope")
    assert wrong.status_code == unknown.status_code == 401
    assert wrong.json()["message"] == unknown.json()["message"]  # does not reveal which accounts exist

    r = sign_in(client, "admin", "correct-horse-battery")
    admin = {"Authorization": f"Bearer {r.json()['token']}"}
    body = {"username": "mia", "email": "mia@example.com", "must_change_password": False, "display_name": "Mia", "role": "employee", "department": "Finance", "password": "short"}
    assert client.post(f"{API}/auth/accounts", headers=admin, json=body).status_code == 422
    body["password"] = "a-long-enough-password"
    created = client.post(f"{API}/auth/accounts", headers=admin, json=body)
    assert created.status_code == 201 and "hash" not in created.text and body["password"] not in created.text
    assert client.post(f"{API}/auth/accounts", headers=admin, json=body).status_code == 409

    mia = {"Authorization": f"Bearer {sign_in(client, 'mia', body['password']).json()['token']}"}
    assert client.get(f"{API}/auth/me", headers=mia).json()["department"] == "Finance"
    assert client.get(f"{API}/auth/accounts", headers=mia).status_code == 403
    assert client.get(f"{API}/documents/HR-CNF-009_v1.0", headers=mia).status_code == 404

    # deactivation takes effect on tokens that were already issued
    assert client.patch(f"{API}/auth/accounts/mia", headers=admin, json={"active": False}).status_code == 200
    assert client.get(f"{API}/auth/me", headers=mia).status_code == 401
    assert client.patch(f"{API}/auth/accounts/admin", headers=admin, json={"active": False}).status_code == 422


def test_accounts_cannot_be_managed_in_demo_mode(client, users):
    assert client.get(f"{API}/auth/accounts", headers=users["admin"]).status_code == 409


def test_production_requires_an_explicit_auth_mode(monkeypatch, client):
    import asyncio

    from app.main import app, lifespan

    s = get_settings()
    monkeypatch.setattr(s, "environment", "production")
    monkeypatch.setattr(s, "auth_mode", "")

    async def start():
        async with lifespan(app):
            pass

    with pytest.raises(RuntimeError, match="SOPHIA_AUTH_MODE"):
        asyncio.run(start())


# ---------------------------------------------------------- rate limits
def test_rate_limit_returns_429_per_user(client, users, monkeypatch):
    s = get_settings()
    monkeypatch.setattr(s, "rate_limit_enabled", True)
    monkeypatch.setattr(s, "rate_limit_evaluate_per_min", 1)
    ratelimit.reset()
    monkeypatch.setattr("app.api.routes.retrieval.runner.run_full", lambda *a: {"ok": True})
    assert client.post(f"{API}/retrieval/evaluate", headers=users["dev.eval"], json={}).status_code == 200
    r = client.post(f"{API}/retrieval/evaluate", headers=users["dev.eval"], json={})
    assert r.status_code == 429 and r.json()["error"] == "rate_limited" and int(r.headers["retry-after"]) > 0
    assert client.post(f"{API}/retrieval/evaluate", headers=users["admin"], json={}).status_code == 200
    ratelimit.reset()


# --------------------------------------------------------------- uploads
def test_damaged_and_protected_files_get_a_clear_422(client, users):
    import pymupdf

    pdf = pymupdf.open()
    pdf.new_page().insert_text((50, 50), "secret")
    locked = pdf.tobytes(encryption=pymupdf.PDF_ENCRYPT_AES_256, owner_pw="a", user_pw="b")
    empty_zip = io.BytesIO()
    zipfile.ZipFile(empty_zip, "w").close()
    for name, data in [("locked.pdf", locked), ("bad.pdf", b"%PDF-1.7 garbage"), ("bad.docx", b"PK garbage"),
                       ("empty.docx", empty_zip.getvalue()), ("empty.md", b"")]:
        r = upload(client, users["admin"], name, data)
        assert r.status_code == 422, (name, r.text)
        assert "Traceback" not in r.text
    assert "password" in upload(client, users["admin"], "locked.pdf", locked).json()["message"]


def test_zip_bomb_and_oversized_uploads_are_rejected(client, users, monkeypatch):
    monkeypatch.setattr(get_settings(), "max_docx_unpacked_mb", 1)
    bomb = io.BytesIO()
    with zipfile.ZipFile(bomb, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("word/document.xml", b"0" * 3_000_000)
    with pytest.raises(ValidationFailed, match="unreasonable"):
        extract(bomb.getvalue(), "docx")
    monkeypatch.setattr(get_settings(), "max_upload_mb", 1)
    assert upload(client, users["admin"], "just-over.md", b"x" * (1024 * 1024 + 10)).status_code == 413
    assert upload(client, users["admin"], "far-over.md", b"x" * (3 * 1024 * 1024)).status_code == 413


def test_invalid_metadata_is_rejected(client, users):
    data = policy("FIN-GDL-090", "1.0", "2024-01-01", "Pens cost $1.")
    assert upload(client, users["admin"], "a.md", data, department="Legal").status_code == 422
    assert upload(client, users["admin"], "a.md", data, effective_date="soon").status_code == 422
    r = client.patch(f"{API}/documents/HR-POL-001_v3.0", headers=users["admin"], json={"department": "All"})
    assert r.status_code == 422


def test_processing_stages_are_visible_while_running_and_failures_keep_the_old_index(client, users, monkeypatch):
    from app.database.session import session_scope
    from app.models.orm import Document
    from app.services.retrieval.qdrant_store import QdrantStore

    doc_id = "FIN-GDL-091_v1.0"
    assert upload(client, users["admin"], "a.md", policy("FIN-GDL-091", "1.0", "2024-01-01", "Pens cost $1.")).status_code == 202
    assert wait_ready(client, users["admin"], doc_id)["processing_status"] == "ready"
    before = client.get(f"{API}/documents/{doc_id}/chunks", headers=users["admin"]).json()
    seen = []

    def failing(self, chunks, *, replace_document=None):
        with session_scope() as s:  # a second connection only sees committed progress
            seen.append(s.get(Document, replace_document).processing_status)
        raise RuntimeError("embedding model crashed")

    with monkeypatch.context() as m:
        m.setattr(QdrantStore, "upsert_chunks", failing)
        client.post(f"{API}/documents/{doc_id}/reindex", headers=users["admin"])
    assert seen == ["embedding"]
    d = client.get(f"{API}/documents/{doc_id}", headers=users["admin"]).json()
    assert d["processing_status"] == "failed" and "crashed" in d["processing_error"]
    assert client.get(f"{API}/documents/{doc_id}/chunks", headers=users["admin"]).json() == before
    assert client.get(f"{API}/system/health").json()["components"]["indexing"]["status"] == "degraded"
    client.post(f"{API}/documents/{doc_id}/reindex", headers=users["admin"])
    assert wait_ready(client, users["admin"], doc_id)["processing_status"] == "ready"
    client.delete(f"{API}/documents/{doc_id}", headers=users["admin"])


def test_documents_interrupted_by_a_restart_are_reported(client, users):
    from app.database.session import session_scope
    from app.main import _fail_interrupted_documents
    from app.models.orm import Document

    doc_id = "FIN-GDL-092_v1.0"
    upload(client, users["admin"], "a.md", policy("FIN-GDL-092", "1.0", "2024-01-01", "Pens cost $1."))
    wait_ready(client, users["admin"], doc_id)
    with session_scope() as s:
        s.get(Document, doc_id).processing_status = "embedding"
    _fail_interrupted_documents()
    d = client.get(f"{API}/documents/{doc_id}", headers=users["admin"]).json()
    assert d["processing_status"] == "failed" and "restart" in d["processing_error"]
    client.delete(f"{API}/documents/{doc_id}", headers=users["admin"])


def test_changing_the_effective_date_updates_the_active_version(client, users):
    h = users["admin"]
    for v, d in (("1.0", "2023-01-01"), ("2.0", "2024-01-01")):
        upload(client, h, "a.md", policy("FIN-GDL-093", v, d, f"Pens cost ${v}."))
        wait_ready(client, h, f"FIN-GDL-093_v{v}")

    def status(v):
        return client.get(f"{API}/documents/FIN-GDL-093_v{v}", headers=h).json()["status"]

    assert (status("1.0"), status("2.0")) == ("superseded", "active")
    client.patch(f"{API}/documents/FIN-GDL-093_v2.0", headers=h, json={"effective_date": "2099-01-01"})
    assert (status("1.0"), status("2.0")) == ("active", "scheduled")
    for v in ("1.0", "2.0"):
        client.delete(f"{API}/documents/FIN-GDL-093_v{v}", headers=h)


# --------------------------------------------------------- dates/versions
@pytest.mark.parametrize("q,start,end", [
    ("limit on 15 March 2024?", "2024-03-15", "2024-03-15"),
    ("limit as of 2024-03-15?", "2024-03-15", "2024-03-15"),
    ("limit on March 15th, 2024?", "2024-03-15", "2024-03-15"),
    ("limit in February 2024?", "2024-02-01", "2024-02-29"),
    ("limit in 2023?", "2023-01-01", "2023-12-31"),
    ("limit before March 2024?", "0000-01-01", "2024-02-29"),
])
def test_parse_period(q, start, end):
    p = parse_period(q)
    assert (p.start, p.end) == (start, end)
    assert is_past(q)


@pytest.mark.parametrize("q", ["Who approves purchases over 2000 dollars?", "Who approves a $2000 laptop?",
                               "Is there a limit of 1950 USD per trip?"])
def test_amounts_are_not_years(q):
    from app.services.context.query_analysis import analyse

    assert parse_period(q) is None and analyse(q).version_scope == "active"


def test_no_period():
    assert parse_period("How many leave days may I carry over?") is None
    assert not is_past("What will the limit be in January 2099?")


def _versions_for(date_text):
    from app.database.session import session_scope
    from app.services.versioning.versions import resolve_versions

    with session_scope() as s:
        return resolve_versions(s, f"{LEAVE} {date_text}?", ["HR-POL-001"], change=False)[0].get("HR-POL-001")


def test_date_selects_the_version_in_effect_on_that_day(indexed):
    """For every leave-policy version: the day it took effect, and the day before."""
    from app.database.session import session_scope
    from app.models.orm import Document

    with session_scope() as s:
        docs = sorted((d.effective_date, d.version) for d in s.query(Document).filter(Document.policy_id == "HR-POL-001"))
    assert len(docs) == 3
    for i, (day, version) in enumerate(docs):
        assert _versions_for(f"on {day}") == {version}
        assert _versions_for(f"before {day}") == ({docs[i - 1][1]} if i else None)


def test_historical_answer_uses_only_the_version_of_that_date(indexed):
    from app.database.session import session_scope
    from app.models.orm import Document

    with session_scope() as s:
        v2 = next(d for d in s.query(Document).filter(Document.policy_id == "HR-POL-001") if d.version == "2.0")
        day = v2.effective_date
    r = answer_question(f"{LEAVE} on {day}?", DEMO_USERS["ana.employee"], AskOptions(persist=False))
    assert not r["abstained"], r["abstain_reason"]
    assert {c["version"] for c in r["citations"] if c["policy_id"] == "HR-POL-001"} == {"2.0"}
    assert any("superseded" in n for n in r["version_notes"])


def test_restricted_versions_are_not_mentioned(client, users):
    from app.database.session import session_scope
    from app.services.versioning.versions import resolve_versions

    h = users["admin"]
    upload(client, h, "a.md", policy("FIN-GDL-094", "1.0", "2023-01-01", "Pens cost $1."), visibility="restricted")
    upload(client, h, "b.md", policy("FIN-GDL-094", "2.0", "2024-01-01", "Pens cost $2."), visibility="public")
    for v in ("1.0", "2.0"):
        wait_ready(client, h, f"FIN-GDL-094_v{v}")
    with session_scope() as s:
        q = "What did pens cost previously?"
        assert resolve_versions(s, q, ["FIN-GDL-094"], change=False, user=DEMO_USERS["ana.employee"]) == ({}, [])
        assert resolve_versions(s, q, ["FIN-GDL-094"], change=False, user=DEMO_USERS["fin.lee"])[0]
    for v in ("1.0", "2.0"):
        client.delete(f"{API}/documents/FIN-GDL-094_v{v}", headers=h)


# ------------------------------------------------------ clauses, citations
def test_clause_fields():
    text = "4.1 Leave accrues monthly.\n4.2 Up to 5 days carry over.\nUnused days expire."
    f = clause_fields("4. Annual Leave > 4.2 Carry-over", text)
    assert f["section_title"] == "4. Annual Leave" and f["subsection"] == "4.2 Carry-over"
    assert f["clause_ids"] == ["4.1", "4.2"] and f["clause_id"] == "4.1"
    assert clause_fields("4. Annual Leave", text, ["Up to 5 days carry over."])["clause_id"] == "4.2"
    assert clause_fields("4. Annual Leave", "Plain text.")["clause_id"] == "4"
    assert clause_fields("Purpose", "Plain text.")["clause_id"] is None


def test_citations_locate_the_evidence(indexed):
    from app.services.ingestion.pipeline import get_store

    r = answer_question("What is the international travel per diem limit?", DEMO_USERS["ana.employee"], AskOptions(persist=False))
    c = r["citations"][0]
    assert all(c[k] for k in ("document_id", "title", "page", "section", "section_title", "clause_id", "version", "status", "department"))
    assert r["evidence_strength"]["level"] in ("strong", "moderate")
    store = get_store()
    payload = store.client.scroll(store.collection, limit=1)[0][0].payload
    assert {"document_id", "title", "page_number", "section", "subsection", "clause_id", "version", "department", "status"} <= set(payload)
    r = answer_question("What is the pet insurance reimbursement limit?", DEMO_USERS["ana.employee"], AskOptions(persist=False))
    assert r["evidence_strength"]["level"] == "none"


# ------------------------------------------------------------- streaming
def read_events(text):
    out = []
    for block in text.split("\n\n"):
        lines = dict(line.split(": ", 1) for line in block.splitlines() if ": " in line and not line.startswith(":"))
        if lines:
            out.append((lines["event"], json.loads(lines["data"])))
    return out


def test_stream_reports_stages_then_the_verified_answer(client, users):
    body = {"question": "What is the international travel per diem limit?"}
    r = client.post(f"{API}/chat/stream", headers=users["ana.employee"], json=body)
    assert r.headers["content-type"].startswith("text/event-stream")
    ev = read_events(r.text)
    assert [d["stage"] for n, d in ev if n == "stage"] == ["retrieving", "selecting", "evaluating", "generating", "verifying"]
    assert ev[-1][0] == "answer" and ev[-1][1]["status"] == "verified"
    assert client.post(f"{API}/chat/stream", json=body).status_code == 401


def test_stream_errors_do_not_leak_details(client, users, monkeypatch):
    def boom(*a):
        raise RuntimeError("db password is hunter2")

    monkeypatch.setattr("app.api.routes.chat.answer_question", boom)
    r = client.post(f"{API}/chat/stream", headers=users["ana.employee"], json={"question": "anything at all"})
    assert read_events(r.text) == [("error", {"error": "internal_error", "message": "Unexpected server error"})]


# ------------------------------------------------------ health, dashboard
def test_health_states_and_redaction(client, users, monkeypatch):
    h = client.get(f"{API}/system/health").json()["components"]
    assert h["llm"]["status"] == "not_configured"
    assert h["hybrid_retrieval"]["status"] == "ok" and h["hybrid_retrieval"]["detail"]["fused_hits"] > 0
    assert h["sparse_model"]["detail"]["inference_ok"]

    from app.services.retrieval.qdrant_store import QdrantStore
    monkeypatch.setattr(QdrantStore, "healthy", lambda self: (False, "refused by 10.0.0.7"))
    anon, dev = client.get(f"{API}/system/health"), client.get(f"{API}/system/health", headers=users["dev.eval"])
    assert anon.json()["status"] == "degraded" and "10.0.0.7" not in anon.text
    assert "10.0.0.7" in dev.text


def test_dashboard_is_scoped_to_the_user(client, users):
    client.post(f"{API}/chat/query", headers=users["raj.hr"], json={"question": "What does the compensation review guideline say?"})
    raj = client.get(f"{API}/analytics/dashboard", headers=users["raj.hr"]).json()
    ana = client.get(f"{API}/analytics/dashboard", headers=users["ana.employee"]).json()
    adm = client.get(f"{API}/analytics/dashboard", headers=users["admin"]).json()
    assert ana["scope"] == "personal" and adm["scope"] == "system"
    assert raj["documents"]["total"] > ana["documents"]["total"]
    assert "ompensation" not in json.dumps(ana)
    assert adm["queries"]["total"] > ana["queries"]["total"]
    ov = client.get(f"{API}/analytics/overview", headers=users["admin"]).json()
    assert ov["asking_departments"] and ov["citations"]["claims_supported_rate"] is not None


def test_stored_evaluation_runs(client, users):
    h = users["dev.eval"]
    off = client.get(f"{API}/retrieval/evaluation", params={"split": "golden", "source": "offline"}, headers=h).json()
    assert off["environment"]["dense_model"].startswith("wordllama")
    # the frozen set must not be run repeatedly from the UI
    assert client.post(f"{API}/retrieval/evaluate", headers=h, json={"split": "holdout_v2"}).status_code == 422


# ------------------------------------------------------------------- LLM
def test_structured_output():
    assert parse_llm_output('{"answer": "20 days [1].", "insufficient_evidence": false}') == "20 days [1]."
    assert parse_llm_output('```json\n{"answer": "A\nB [1]"}\n```') == "A\nB [1]"
    assert parse_llm_output('{"answer": "", "insufficient_evidence": true}') == ABSTAIN_MESSAGE
    assert parse_llm_output("<think>hmm</think>20 days [1].") == "20 days [1]."
    for bad in ('{"answer": ', '{"text": "x"}', '{"answer": ""}', '{"answer": 5}', ""):
        with pytest.raises(LLMError):
            parse_llm_output(bad)


def _fake_post(monkeypatch, *responses):
    calls, queue = [], list(responses)

    def post(url, headers, json, timeout):
        calls.append({"url": url, "headers": headers, "json": dict(json)})
        r = queue.pop(0)
        if isinstance(r, Exception):
            raise r
        return r

    monkeypatch.setattr(llm_mod.httpx, "post", post)
    monkeypatch.setattr(llm_mod.time, "sleep", lambda s: calls.append({"sleep": s}))
    return calls


def _chat(text):
    return httpx.Response(200, json={"choices": [{"message": {"content": text}}]})


def test_groq_retries_rate_limits_and_timeouts(monkeypatch):
    calls = _fake_post(monkeypatch, httpx.Response(429, headers={"retry-after": "3"}, text="slow down"),
                       httpx.TimeoutException("t"), _chat("ok [1]"))
    r = Groq("", "gsk_key", None, 0, 5, 2).complete("s", "u")
    assert r.text == "ok [1]" and r.model == "openai/gpt-oss-120b"
    assert calls[1] == {"sleep": 3.0}
    assert calls[0]["json"]["response_format"] == {"type": "json_object"} and "max_completion_tokens" in calls[0]["json"]
    assert "gsk_key" not in calls[0]["url"]


def test_llm_errors_never_contain_the_key(monkeypatch):
    calls = _fake_post(monkeypatch, httpx.Response(401, text="bad key gsk_key"))
    with pytest.raises(LLMError) as e:
        Groq("", "gsk_key", None, 0, 5, 2).complete("s", "u")
    assert "gsk_key" not in str(e.value) and len(calls) == 1  # auth errors are not retried
    assert llm_mod.last_call["ok"] is False and "gsk_key" not in llm_mod.last_call["error"]
    llm_mod.last_call.clear()


def test_servers_without_json_mode_are_supported(monkeypatch):
    calls = _fake_post(monkeypatch, httpx.Response(400, text="response_format is not supported"), _chat("ok [1]"))
    assert OpenAICompatible("m", None, "http://localhost:1/v1", 0, 5, 0).complete("s", "u").text == "ok [1]"
    assert "response_format" not in calls[1]["json"]


def test_gemini_request_and_blocked_response(monkeypatch):
    calls = _fake_post(monkeypatch, httpx.Response(200, json={"candidates": [{"content": {"parts": [{"text": "ok"}]}}]}),
                       httpx.Response(200, json={"promptFeedback": {"blockReason": "SAFETY"}}))
    g = Gemini("", "key", 0, 5, 0)
    assert g.complete("s", "u").text == "ok"
    assert calls[0]["headers"] == {"x-goog-api-key": "key"} and "key" not in calls[0]["url"].split("/")[-1]
    with pytest.raises(LLMError, match="SAFETY"):
        g.complete("s", "u")


def test_env_comment_after_an_empty_value_is_not_a_value(monkeypatch):
    from app.core.config import Settings

    monkeypatch.setenv("SOPHIA_ADMIN_PASSWORD", "# needed for the first start in password mode")
    monkeypatch.setenv("SOPHIA_LLM_BASE_URL", " # openai provider only")
    monkeypatch.setenv("SOPHIA_LLM_MODEL", "some/model")
    s = Settings(_env_file=None)
    assert s.admin_password is None and s.llm_base_url is None
    assert s.llm_model == "some/model"


def test_env_template_has_no_comment_after_an_empty_value():
    import re

    from app.core.config import REPO_ROOT

    template = (REPO_ROOT / ".env.example").read_text(encoding="utf-8")
    assert re.findall(r"^[A-Z_]+=[ \t]+#.*$", template, flags=re.M) == []

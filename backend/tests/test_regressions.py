"""Regression tests for evaluation misses that were fixed (see README §16).

Each test reproduces the original failing question end to end (retrieval,
context management, generation, citation validation) plus near-variants and
negative controls, so the fix is not tied to one exact wording.
"""

import pytest

from app.core.security import DEMO_USERS
from app.services.context.query_analysis import analyse
from app.services.generation.answerer import AskOptions, answer_question

ANA = DEMO_USERS["ana.employee"]


def ask(q: str, user=ANA):
    return answer_question(q, user, AskOptions(persist=False))


# --------------------------------------------- h08: historical phrasing
@pytest.mark.parametrize("q", [
    "What was the hotel cap for international travel before the current travel policy?",  # h08 verbatim
    "What was the international hotel cap prior to the latest version of the travel policy?",
    "Under the version before the current one, what was the international hotel limit?",
])
def test_h08_earlier_than_current_is_historical(q):
    assert analyse(q).historical


@pytest.mark.parametrize("q", [
    "What must be done before the new hire starts?",
    "What approvals are needed before the change is deployed?",
    "Who approves expenses before the current month closes?",
    "What is the current hotel cap for international travel?",
])
def test_h08_ordinary_sequencing_is_not_historical(q):
    assert not analyse(q).historical


def test_h08_answers_from_the_previous_travel_policy(indexed):
    r = ask("What was the hotel cap for international travel before the current travel policy?")
    assert not r["abstained"], r["abstain_reason"]
    assert "220" in r["answer"]
    assert any(c["policy_id"] == "FIN-POL-003" and c["version"] == "3.2" for c in r["citations"])
    assert r["version_scope"] == "all"


def test_h08_current_question_still_uses_active_policy(indexed):
    r = ask("What is the hotel cap for international travel?")
    assert not r["abstained"]
    assert all(c["status"] == "active" for c in r["citations"])


# ------------------------------------------ h05: equivalent terminology
def test_h05_storage_media_terms_map_to_policy_wording():
    from app.services.context.manager import _stem, _term_mapped
    from app.utils.text import content_terms

    ev = {_stem(t) for t in content_terms("3.3 USB mass-storage devices are blocked on company laptops.")}
    for term in ("drives", "drive", "pendrive", "sticks"):
        assert _term_mapped(term, ev), term
    assert not _term_mapped("drives", {_stem(t) for t in content_terms("Mileage for driving is reimbursed.")})


def test_h05_usb_drives_question_is_answered_from_the_device_clause(indexed):
    r = ask("Are USB drives allowed on company laptops?")  # h05 verbatim
    assert not r["abstained"], r["abstain_reason"]
    assert "blocked" in r["answer"].lower()
    assert r["status"] == "verified"
    assert any(c["policy_id"] == "ITS-POL-001" and "Devices" in c["section"] for c in r["citations"])


def test_h05_terminology_does_not_create_false_answers(indexed):
    # mapped words must still be supported by the evidence: unrelated questions keep abstaining
    for q in ("Are external hard drives reimbursed as travel expenses?", "What is the pet insurance reimbursement limit?"):
        r = ask(q)
        assert r["abstained"], (q, r["answer"])


# ------------------------------------------------ q21: table row answers
SEVERITY_TABLE = ("2. Severity Levels\n| Severity | Acknowledge within | Status updates |\n|---|---|---|\n"
                  "| SEV1 | 30 minutes | Every 60 minutes |\n| SEV2 | 1 hour | Every 2 hours |")
ESCALATION = ("3. Escalation\n3.1 The on-call engineer acknowledges the page.\n"
              "3.2 If a SEV1 is not resolved within 1 hour, the on-call engineer escalates to the Engineering Manager.")
Q21 = "What was the SEV1 acknowledgement time under version 1.0 of the incident escalation SOP?"


def test_q21_cross_encoder_sees_table_rows_with_their_headers():
    from app.services.reranking.reranker import CrossEncoderReranker

    text = CrossEncoderReranker.passage_input(SEVERITY_TABLE, {"title": "Production Incident Escalation SOP",
                                                               "section": "2. Severity Levels"})
    assert "SEV1 — Acknowledge within: 30 minutes; Status updates: Every 60 minutes" in text
    assert "|" not in text
    prose = CrossEncoderReranker.passage_input(ESCALATION, None)
    assert prose == ESCALATION  # non-table passages are unchanged


def test_q21_document_name_does_not_turn_a_lookup_into_a_step_list():
    from app.services.generation.extractive import _wants_list

    assert not _wants_list(Q21)
    assert _wants_list("What are the steps in the incident escalation SOP?")
    assert _wants_list("How do I escalate a SEV1 incident?")


def test_q21_extractive_answer_leads_with_the_table_row(indexed):
    from app.services.context.manager import ContextResult, Evidence
    from app.services.generation.extractive import generate_extractive
    from app.services.retrieval.hybrid import Hit

    def ev(n, text, section):
        p = {"policy_id": "OPS-SOP-007", "version": "1.0", "title": "Production Incident Escalation SOP",
             "status": "superseded", "section": section, "document_id": "OPS-SOP-007_v1.0", "text": text}
        return Evidence(n, Hit(f"c{n}", p, 1.0, n, rerank_score=5.0), text)

    # escalation steps ranked first on purpose: the table row must still lead the answer
    ctx = ContextResult([ev(1, ESCALATION, "3. Escalation"), ev(2, SEVERITY_TABLE, "2. Severity Levels")],
                        True, None, 1.0, [], [], [], [], 0)
    first = generate_extractive(Q21, ctx).split("\n")[0]
    assert "SEV1" in first and "30 minutes" in first and first.endswith("[2]"), first


# ------------------------ real models, end to end (opt-in: downloads ~200 MB)
REAL = pytest.mark.skipif(not __import__("os").environ.get("SOPHIA_TEST_REAL_MODELS"),
                          reason="set SOPHIA_TEST_REAL_MODELS=1 (and a data dir indexed with the real models)")


@REAL
@pytest.mark.parametrize("q, fact, policy", [
    ("Are USB drives allowed on company laptops?", "blocked", ("ITS-POL-001", "5.0")),
    (Q21, "30 minutes", ("OPS-SOP-007", "1.0")),
    ("What was the hotel cap for international travel before the current travel policy?", "220", ("FIN-POL-003", "3.2")),
])
def test_known_misses_with_real_models(indexed, q, fact, policy):
    from app.services.reranking.reranker import get_reranker

    assert get_reranker().is_cross_encoder
    r = ask(q)
    assert r["status"] == "verified" and fact in r["answer"].split("\n")[0]
    assert (r["citations"][0]["policy_id"], r["citations"][0]["version"]) == policy


# ------------- golden misses found with the real models (q20, q22, q27)
def test_q20_year_resolved_to_a_version_counts_as_covered(indexed):
    r = ask("What was the international per diem in the 2023 travel policy?")
    assert not r["abstained"], r["abstain_reason"]
    assert "80" in r["answer"]
    assert any(c["version"] == "3.2" for c in r["citations"])


def test_q20_year_with_no_version_in_effect_still_abstains(indexed):
    r = ask("What was the international per diem in the 2019 travel policy?")
    assert r["abstained"] and "2019" in r["abstain_reason"]


def test_q22_sentences_with_different_numbers_are_not_duplicates():
    from app.services.generation.extractive import _redundant

    a = "Full-time employees are entitled to 20 days of paid annual leave per calendar year."
    b = "Employees with five or more years of continuous service are entitled to 22 days of paid annual leave per calendar year."
    assert not _redundant(a, b)
    assert _redundant(a, a.replace("Full-time ", ""))


def test_q22_superseded_trap_states_the_current_entitlement(indexed):
    r = ask("Are employees entitled to 15 days of annual leave?")
    assert not r["abstained"]
    assert "20 days" in r["answer"].replace("**", "")
    assert all(c["status"] == "active" for c in r["citations"])


def test_q27_section_heading_terms_count_for_list_items(indexed):
    from app.services.context.manager import ContextResult, Evidence
    from app.services.generation.extractive import generate_extractive
    from app.services.retrieval.hybrid import Hit

    def ev(n, text, section):
        p = {"policy_id": "HR-POL-004", "version": "2.1", "title": "Remote Work Policy", "status": "active",
             "section": section, "document_id": "HR-POL-004_v2.1", "text": text}
        return Evidence(n, Hit(f"c{n}", p, 1.0, n, rerank_score=2.0), text)

    elig = ("2. Eligibility\n2.1 Employees become eligible to work from home after their 90-day probation period.\n"
            "2.2 Roles that require on-site presence are not eligible.")
    sec = ("6. Security Requirements\n6.1 Company systems must only be accessed through the corporate VPN with "
           "multi-factor authentication.\n6.2 Public Wi-Fi may only be used with the VPN connected.")
    ctx = ContextResult([ev(1, elig, "2. Eligibility"), ev(2, sec, "6. Security Requirements")], True, None, 1.0,
                        [], [], [], [], 0)
    ans = generate_extractive("What security requirements apply when working remotely?", ctx)
    assert "VPN" in ans and "[2]" in ans

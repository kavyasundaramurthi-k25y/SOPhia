"""End-to-end question answering:

question -> intent -> hybrid retrieval + rerank (filtered by access)
         -> date/version validation -> evidence model -> decision
         -> (refusal | LLM or extractive generation) -> citation validation
         -> response + query log
"""

from __future__ import annotations

import logging
import re
import time
import uuid
from collections.abc import Callable
from dataclasses import dataclass, replace

from app.core.auth_settings import auth_settings
from app.core.config import get_settings
from app.core.security import User
from app.database.session import session_scope
from app.models.orm import Document, QueryLog
from app.services.citations.validator import is_abstention, validate
from app.services.context import answerability as ans
from app.services.context.dates import without_date
from app.services.context.evidence_model import get_evidence_model
from app.services.context.manager import build_context
from app.services.context.query_analysis import analyse
from app.services.generation.extractive import generate_extractive
from app.services.generation.llm import LLMError, get_llm
from app.services.generation.prompts import ABSTAIN_MESSAGE, SYSTEM_PROMPT, user_prompt
from app.services.generation.structured import parse_llm_output
from app.services.ingestion.clauses import clause_fields
from app.services.reranking.reranker import CrossEncoderReranker
from app.services.retrieval.filters import SearchScope
from app.services.retrieval.hybrid import get_retriever
from app.services.versioning.versions import not_applicable, resolve_versions

log = logging.getLogger(__name__)


@dataclass
class AskOptions:
    department: str | None = None
    version_scope: str | None = None  # None = infer from the question
    persist: bool = True
    debug: bool = False  # include rejected LLM drafts in the response (evaluation only, never the API)
    on_stage: Callable[[str, dict], None] | None = None  # progress callback (streaming endpoint)


def _source_row(h, n: int | None = None) -> dict:
    d = h.to_dict()
    d["n"] = n
    return d


def _follow_ups(question: str, evidence, user_q_lower: str) -> list[str]:
    out: list[str] = []
    seen_sections = set()
    for e in evidence[:3]:
        p = e.payload
        seen_sections.add((p.get("document_id"), p.get("section")))
    with session_scope() as s:
        for e in evidence[:2]:
            doc = s.get(Document, e.payload.get("document_id"))
            if not doc:
                continue
            for c in doc.chunks:
                key = (doc.id, c.section)
                top = c.section.split(" > ")[-1]
                label = top.split(" ", 1)[-1] if top[:1].isdigit() else top
                if key in seen_sections or c.section in ("Document Header", "Body") or label.lower() in ("purpose", "scope"):
                    continue
                q = f"What does the {doc.title} say about {label.lower()}?"
                if q.lower() != user_q_lower and q not in out:
                    out.append(q)
                    seen_sections.add(key)
                if len(out) >= 3:
                    return out
    return out


def _evidence_strength(status: str, coverage: float | None, n_citations: int, score: float | None = None) -> dict:
    """A rule-based label, not a probability: it states which checks passed."""
    cov = coverage or 0.0
    if status == "abstained":
        return {"level": "none", "reason": "No passage supports an answer."}
    if status == "verified" and score is not None:
        s = get_settings()
        if score >= s.min_evidence_score + s.strong_evidence_margin:
            return {"level": "strong", "reason": "Every statement matches its source, and the evidence model finds that the source answers "
                                                 "the question clearly."}
        return {"level": "moderate", "reason": "Every statement matches its source, but the evidence model finds only a fairly close match "
                                               "with the question."}
    if status == "verified" and cov >= 0.85:
        return {"level": "strong", "reason": f"Every statement matches its source, and the sources cover {cov:.0%} of the "
                                             "question's key terms."}
    if status == "verified":
        return {"level": "moderate", "reason": f"Every statement matches its source, but the sources cover only {cov:.0%} of "
                                               "the question's key terms."}
    return {"level": "limited", "reason": f"Some statements could not be matched to the {n_citations} cited source(s)."}


_NOTE_PREFIX = re.compile(r"\*\*(?:version note|conflicting policies|version selected|not covered):\*\*\s*", re.I)


def _reject_llm_answer(answer: str, ctx) -> str | None:
    """Return why an LLM answer may not be shown, or None if it is acceptable.

    An LLM abstention is always respected. Otherwise, with
    ``llm_require_verified`` the answer must pass the same citation check as
    every other answer (all factual sentences cited and supported)."""
    if is_abstention(answer):
        return None
    if not get_settings().llm_require_verified:
        return None
    v = validate(answer, ctx.evidence)
    if v.status == "verified":
        return None
    bad = [c.text for c in v.claims if c.factual and not c.supported][:2]
    return f"LLM answer failed citation verification ({v.status})" + (f": {'; '.join(b[:120] for b in bad)}" if bad else "")


def _where(h) -> str:
    p = h.payload
    section = re.sub(r"^[\d. ]+", "", str(p.get("section") or "").split(" > ")[-1])
    return f"“{section}” in the {p.get('title')} (v{p.get('version')})"


def _assess(question: str, ctx, outdated: list, asked_for: str | None) -> ans.Assessment:
    """Turn the checks into one of the answerability classes, with an explanation for the user."""
    s = get_settings()
    model = ctx.model
    method = "evidence model" if model else "word overlap"
    score = max((p.score for p in ctx.parts if p.score is not None), default=None) if model else None
    base = {"method": method, "score": score, "threshold": s.min_evidence_score if model else s.min_evidence_coverage,
            "asked_about": asked_for}
    checks = [{"check": "version", "passed": bool(ctx.evidence) or not outdated, "detail": f"asked about {asked_for}" if asked_for else "current policies"}]
    checks += [{"check": "relevance", "question": p.text, "passed": p.supported, "detail": p.problem and f"no passage states {p.problem}"}
               for p in ctx.parts]

    # The question names a date or version. If the passages that match it best are
    # from another one, refuse, however well they match.
    if outdated:
        late = outdated[: s.evidence_passages]
        if model:
            texts = [CrossEncoderReranker.passage_input(h.text, h.payload) for h in late]
            other = max(model.score(ctx.parts[0].scored_as or without_date(question) if ctx.parts else without_date(question), texts))
            wrong = other >= s.min_evidence_score and (not ctx.sufficient or other > (score or 0.0) + s.evidence_margin)
        else:
            wrong = not ctx.sufficient and build_context(without_date(question), late, analyse(question)).sufficient
        if wrong:
            best = late[0]
            return ans.Assessment(ans.WRONG_VERSION, explanation=(
                f"The question is about {asked_for}, but no version of {best.payload.get('title')} that applied then is available. The version found "
                f"(v{best.payload.get('version')}, effective {best.payload.get('effective_date') or 'on an unknown date'}) may say something else, so it "
                "is not used as an answer."), missing=[question], checks=checks, **base)
    if not ctx.sufficient or not ctx.evidence:
        if not model or not ctx.parts:
            return ans.Assessment(ans.UNANSWERABLE, explanation=ctx.reason or "Insufficient evidence.", missing=[question], checks=checks, **base)
        problem = next((p.problem for p in ctx.parts if p.problem), None)
        why = f"The closest passages do not state {problem}." if problem else "No passage you can access answers this question."
        if ctx.missing_terms:
            why += " The closest passages do not mention: " + ", ".join(ctx.missing_terms[:6]) + "."
        return ans.Assessment(ans.UNANSWERABLE, explanation=why, missing=[question], checks=checks, **base)
    if ctx.conflicts:
        return ans.Assessment(ans.CONFLICTED, explanation="Active policies state different values. Both are shown; SOPhia does not choose between them.",
                              supported=[question], checks=checks, **base)
    supported = [p.text for p in ctx.parts if p.supported] if model else [question]
    missing = [p.text for p in ctx.parts if not p.supported] if model else []
    if missing:
        return ans.Assessment(ans.PARTIAL, explanation="The policies answer only part of the question.", supported=supported, missing=missing,
                              checks=checks, **base)
    return ans.Assessment(ans.ANSWERABLE, explanation=f"Answered from {_where(ctx.evidence[0].hit)}.", supported=supported, checks=checks, **base)


def _restricted_match(question: str, user: User, version_scope: str) -> bool:
    """Would a document this user may not read answer the question? Only the
    yes/no goes to the query log; nothing about the document is returned."""
    if user.is_admin:
        return False
    hits = get_retriever().search(question, user=user, scope=SearchScope(version_scope=version_scope, unreadable_only=True)).final
    model = get_evidence_model()
    if not hits:
        return False
    if model:
        return max(model.score(without_date(question), [CrossEncoderReranker.passage_input(h.text, h.payload) for h in hits[:2]])
                   ) >= get_settings().min_evidence_score
    return build_context(question, hits, analyse(question)).sufficient


def answer_question(question: str, user: User, opts: AskOptions | None = None) -> dict:
    opts = opts or AskOptions()
    s = get_settings()
    t0 = time.perf_counter()
    stage = opts.on_stage or (lambda name, info: None)
    intent = analyse(question)
    version_scope = opts.version_scope or intent.version_scope
    scope = SearchScope(department=opts.department, version_scope=version_scope)
    stage("retrieving", {"version_scope": version_scope})
    top_n = max(s.rerank_top_n, s.max_context_chunks + 3)
    result = get_retriever().search(question, user=user, scope=scope, mode="hybrid_rerank", inspect=True, rerank_top_n=top_n)
    retrieval_ms = result.timings_ms.get("total", 0.0)
    candidates = result.reranked or result.final
    parts = ans.split_question(question, without_date(question)) if get_evidence_model() else []
    ids = [h.chunk_id for h in candidates]
    for part in parts:
        part.chunk_ids = ids
        if part.search != question:
            # each question of a multi-part question gets a search of its own
            own = get_retriever().search(part.search, user=user, scope=scope, mode="hybrid_rerank", rerank_top_n=top_n)
            retrieval_ms += own.timings_ms.get("total", 0.0)
            part.chunk_ids = [h.chunk_id for h in own.reranked]
            known = {h.chunk_id for h in candidates}
            candidates = candidates + [h for h in own.reranked if h.chunk_id not in known]
    stage("selecting", {"candidates": len(result.fused)})
    resolution_notes: list[str] = []
    resolved_terms: set[str] = set()
    outdated: list = []
    asked_for = None
    if candidates:
        with session_scope() as sess:
            wrong, asked_for = not_applicable(sess, question, list({h.payload.get("document_id") for h in candidates}), user)
        outdated = [h for h in candidates if h.payload.get("document_id") in wrong]
        candidates = [h for h in candidates if h.payload.get("document_id") not in wrong]
    if version_scope != "active" and candidates:
        with session_scope() as sess:
            targets, resolution_notes = resolve_versions(
                sess, question, [h.payload.get("policy_id") for h in candidates], change=intent.change,
                resolved_terms=resolved_terms, user=user)
        if targets:
            candidates = [h for h in candidates
                          if h.payload.get("policy_id") not in targets or h.payload.get("version") in targets[h.payload.get("policy_id")]]
    stage("evaluating", {"candidates": len(candidates)})
    ctx = build_context(question, candidates, intent, extra_notes=resolution_notes, resolved_terms=resolved_terms, parts=parts)
    verdict = _assess(question, ctx, outdated, asked_for)
    if verdict.status == ans.WRONG_VERSION:
        ctx.sufficient = False

    llm = get_llm()
    gen_meta: dict = {"mode": "extractive", "provider": "none", "model": None, "latency_ms": 0.0}
    abstain_reason = None
    answer = ""
    if not ctx.sufficient or not ctx.evidence:
        abstain_reason = verdict.explanation
        answer = ABSTAIN_MESSAGE
    else:
        stage("generating", {"passages": len(ctx.evidence), "mode": "llm" if llm.available else "extractive"})
        if llm.available:
            try:
                resp = llm.complete(SYSTEM_PROMPT, user_prompt(question, ctx.prompt_block(), ctx.version_notes + [
                    c["description"] for c in ctx.conflicts] + [f"No evidence was found for this part, so do not answer it: {m}" for m in verdict.missing]))
                gen_meta = {"mode": "llm", "provider": resp.provider, "model": resp.model, "latency_ms": round(resp.latency_ms, 1)}
                # only SOPhia itself may write system notes, which skip the citation check
                answer = _NOTE_PREFIX.sub("", parse_llm_output(resp.text))
                rejected = _reject_llm_answer(answer, ctx)
                if rejected:
                    # The LLM may only rephrase verified evidence. If any factual
                    # sentence fails verification, show the verbatim answer instead.
                    log.info("LLM answer rejected (%s); using extractive mode", rejected)
                    gen_meta = {"mode": "extractive", "provider": resp.provider, "model": resp.model,
                                "latency_ms": round(resp.latency_ms, 1), "fallback_reason": rejected}
                    if opts.debug:
                        gen_meta["rejected_llm_answer"] = answer[:2000]
                    answer = ""
            except LLMError as exc:
                log.warning("LLM failed, using extractive mode: %s", exc)
                gen_meta["fallback_reason"] = str(exc)[:300]
        if not answer:
            t_g = time.perf_counter()
            answer = generate_extractive(question, ctx)
            gen_meta["latency_ms"] = round((time.perf_counter() - t_g) * 1000, 1)
        if not answer.strip():
            answer, abstain_reason = ABSTAIN_MESSAGE, "No answerable sentence found in the evidence."
        elif verdict.status == ans.PARTIAL and not is_abstention(answer):
            answer += "\n\n**Not covered:** The policies you can access do not answer: " + " ".join(verdict.missing)

    stage("verifying", {})
    validation = validate(answer, ctx.evidence)
    status = validation.status
    if status == "unverified" and not is_abstention(answer):
        # An answer that cannot be tied to any source is never shown as policy.
        abstain_reason = "The generated answer could not be linked to any retrieved policy passage."
        answer = ABSTAIN_MESSAGE
        validation = validate(answer, ctx.evidence)
        status = "abstained"
    abstained = status == "abstained" or is_abstention(answer)
    if abstained and abstain_reason is None:
        abstain_reason = "The model reported that the evidence does not answer the question."
    if abstained and verdict.status not in (ans.UNANSWERABLE, ans.WRONG_VERSION):
        verdict = replace(verdict, status=ans.UNANSWERABLE, explanation=abstain_reason, supported=[], missing=[question])
    logged_status = verdict.status
    if verdict.status == ans.UNANSWERABLE and _restricted_match(question, user, version_scope):
        logged_status = ans.UNAUTHORIZED  # for the administrator's query log
        if auth_settings()["disclose_restricted_matches"]:
            abstain_reason = "A document you do not have access to may cover this. Ask your administrator or the responsible department."
            verdict = ans.Assessment(ans.UNAUTHORIZED, verdict.method, abstain_reason, missing=[question])

    citations = []
    for e in ctx.evidence:
        if e.n not in validation.used_citations:
            continue
        p = e.payload
        citations.append({
            "n": e.n, "chunk_id": e.hit.chunk_id, "document_id": p.get("document_id"), "title": p.get("title"),
            "policy_id": p.get("policy_id"), "version": p.get("version"), "status": p.get("status"),
            "effective_date": p.get("effective_date"), "department": p.get("department"), "owner": p.get("owner"),
            "page": p.get("page_number"), "page_end": p.get("page_end"), "section": p.get("section"),
            "text": e.hit.text, "highlights": validation.highlights.get(e.n, []),
            **clause_fields(p.get("section"), e.hit.text, validation.highlights.get(e.n, [])),
            "rerank_score": e.hit.rerank_score, "fused_rank": e.hit.fused_rank,
        })
    n_docs = len({c["document_id"] for c in citations})
    verification = None
    if status == "verified":
        verification = f"Verified from {n_docs} official {'policy' if n_docs == 1 else 'policies'}"
    elif status == "partially_verified":
        verification = "Partially verified — some statements could not be matched to the sources"

    ev_ids = {e.hit.chunk_id: e.n for e in ctx.evidence}
    sources = [_source_row(h, ev_ids.get(h.chunk_id)) for h in (result.reranked or result.final)[:5]]
    total_ms = (time.perf_counter() - t0) * 1000
    query_id = uuid.uuid4().hex
    top = result.reranked[0].payload if result.reranked else {}
    response = {
        "query_id": query_id,
        "question": question,
        "answer": answer,
        "status": status,
        "abstained": abstained,
        "abstain_reason": abstain_reason,
        "verification": verification,
        "evidence_strength": _evidence_strength(status, ctx.coverage, len(citations), verdict.score),
        "answerability": verdict.to_dict(),
        "citations": citations,
        "claims": [c.to_dict() for c in validation.claims],
        "faithfulness": validation.faithfulness,
        "validation_issues": validation.issues,
        "conflicts": ctx.conflicts,
        "version_notes": ctx.version_notes,
        "safety_notes": ctx.safety_notes,
        "intent": intent.label,
        "version_scope": version_scope,
        "department_scope": opts.department or "All",
        "sources": sources,
        "follow_ups": [] if abstained else _follow_ups(question, ctx.evidence, question.lower()),
        "retrieval": {
            "timings_ms": result.timings_ms, "config": result.config,
            "dense_candidates": len(result.dense), "sparse_candidates": len(result.sparse),
            "fused_candidates": len(result.fused), "evidence_tokens": ctx.token_count, "coverage": ctx.coverage,
            "context_trace": ctx.trace,
        },
        "generation": gen_meta,
        "latency_ms": round(total_ms, 1),
    }
    if opts.persist:
        with session_scope() as sess:
            sess.add(QueryLog(
                id=query_id, username=user.username, question=question[:2000], department_scope=opts.department,
                version_scope=version_scope, answer=answer, abstained=abstained, verified=status == "verified",
                conflict=bool(ctx.conflicts), category=top.get("category"),
                cited_documents=sorted({c["policy_id"] for c in citations}), response=response,
                latency_ms=round(total_ms, 1), retrieval_ms=retrieval_ms, answerability=logged_status,
            ))
    return response

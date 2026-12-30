"""Citation verification.

Every answer (LLM or extractive) is decomposed into claims (sentences and
bullet points). For each claim we check:

* every [n] marker refers to evidence that was actually supplied (citations
  to non-existent sources are stripped and reported);
* every number in the claim (amounts, days, percentages, durations) occurs in
  at least one cited passage;
* enough of the claim's content words occur in the cited passages
  (lexical support >= 0.5 after light stemming).

A claim that states facts without any citation is "uncited". The answer is
"verified" only if it has at least one valid citation and every factual claim
is supported. Each citation also gets the specific sentence of the source that
best supports it, which the UI highlights in the document preview.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from app.services.context.manager import Evidence, _stem
from app.services.generation.prompts import ABSTAIN_MESSAGE
from app.utils.text import content_terms, extract_numbers, split_sentences

CITE_RE = re.compile(r"\[(\d{1,2})\]")
META_RE = re.compile(r"^(interpretation:|note:|in summary|i don't have enough)", re.I)
SYSTEM_NOTE_RE = re.compile(r"^\*\*(version note|conflicting policies|version selected|not covered):\*\*", re.I)


@dataclass
class Claim:
    text: str
    citations: list[int]
    supported: bool
    factual: bool
    reason: str = ""
    support_score: float = 0.0

    def to_dict(self) -> dict:
        return {"text": self.text, "citations": self.citations, "supported": self.supported, "factual": self.factual,
                "reason": self.reason, "support_score": round(self.support_score, 3)}


@dataclass
class ValidationResult:
    answer: str
    claims: list[Claim]
    used_citations: list[int]
    invalid_citations: list[int]
    highlights: dict[int, list[str]]
    status: str  # verified | partially_verified | unverified | abstained
    faithfulness: float
    issues: list[str] = field(default_factory=list)


def _claims(answer: str) -> list[str]:
    out = []
    for line in answer.split("\n"):
        line = line.strip()
        if not line:
            continue
        line = re.sub(r"^([-*•]|\d+[.)])\s+", "", line)
        if SYSTEM_NOTE_RE.match(line):
            out.append(line)
            continue
        # keep citation markers attached to the preceding sentence; sentences of
        # a line that ends with a citation inherit it (paragraph-level citing)
        parts = [p.strip() for p in re.split(r"(?<=[.!?])\s+(?=[A-Z*])", line) if p.strip()]
        tail = re.findall(r"\[\d{1,2}\]", parts[-1]) if parts else []
        for p in parts:
            out.append(p if CITE_RE.search(p) or not tail else f"{p} {''.join(tail)}")
    return out


def _norm_num(n: str) -> str:
    return re.sub(r"[^\d.%]", "", n).rstrip(".")


def _support(claim: str, passages: list[str]) -> tuple[float, bool, str]:
    text = CITE_RE.sub("", claim).replace("**", "")
    terms = {_stem(t) for t in content_terms(text) if not re.search(r"\d", t)}
    pas = " ".join(passages)
    pas_terms = {_stem(t) for t in content_terms(pas)}
    lex = len(terms & pas_terms) / len(terms) if terms else 1.0
    nums = {_norm_num(n) for n in extract_numbers(text)} - {""}
    pas_nums = {_norm_num(n) for n in extract_numbers(pas)}
    missing = [n for n in nums if n not in pas_nums]
    ok = lex >= 0.5 and not missing
    reason = "" if ok else ("numbers not found in cited source: " + ", ".join(missing) if missing
                            else f"low lexical support ({lex:.2f})")
    return lex, ok, reason


def _best_sentence(claim: str, passage: str) -> str:
    terms = {_stem(t) for t in content_terms(CITE_RE.sub("", claim))}
    nums = {_norm_num(n) for n in extract_numbers(claim)}
    best, best_s = "", -1.0
    for line in passage.split("\n"):
        cands = [line] if line.startswith("|") else split_sentences(line)
        for s in cands:
            st = {_stem(t) for t in content_terms(s)}
            sc = len(st & terms) + 2 * len(nums & {_norm_num(n) for n in extract_numbers(s)})
            if sc > best_s:
                best, best_s = s, sc
    return best


def is_abstention(answer: str) -> bool:
    return ABSTAIN_MESSAGE.lower()[:60] in answer.lower() or "don't have enough information" in answer.lower()


def validate(answer: str, evidence: list[Evidence]) -> ValidationResult:
    by_n = {e.n: e for e in evidence}
    issues: list[str] = []
    invalid = sorted({int(m) for m in CITE_RE.findall(answer) if int(m) not in by_n})
    if invalid:
        issues.append(f"Removed citations to non-existent sources: {invalid}")
        answer = CITE_RE.sub(lambda m: m.group(0) if int(m.group(1)) in by_n else "", answer)

    claims: list[Claim] = []
    highlights: dict[int, list[str]] = {}
    for c in _claims(answer):
        cites = [int(x) for x in CITE_RE.findall(c)]
        plain = CITE_RE.sub("", c).strip()
        factual = bool(extract_numbers(plain)) or len(content_terms(plain)) >= 4
        if META_RE.match(plain) and not cites:
            factual = False
        if SYSTEM_NOTE_RE.match(plain):  # generated by SOPhia from metadata, not a policy claim
            claims.append(Claim(plain, cites, True, False, "system note"))
            continue
        if is_abstention(plain):
            claims.append(Claim(plain, [], True, False, "abstention"))
            continue
        if not cites:
            claims.append(Claim(plain, [], not factual, factual, "uncited factual statement" if factual else ""))
            continue
        passages = [by_n[n].hit.text for n in cites]
        score, ok, reason = _support(c, passages)
        claims.append(Claim(plain, cites, ok, factual, reason, score))
        for n in cites:
            bs = _best_sentence(c, by_n[n].hit.text)
            if bs:
                highlights.setdefault(n, [])
                if bs not in highlights[n]:
                    highlights[n].append(bs)

    used = sorted({n for cl in claims for n in cl.citations})
    factual = [c for c in claims if c.factual]
    supported = [c for c in factual if c.supported]
    faithfulness = len(supported) / len(factual) if factual else 1.0
    if is_abstention(answer) and not used:
        status = "abstained"
    elif not used:
        status = "unverified"
        issues.append("Answer contains no valid citations.")
    elif len(supported) == len(factual):
        status = "verified"
    else:
        status = "partially_verified"
        issues.append(f"{len(factual) - len(supported)} statement(s) could not be matched to the cited text.")
    return ValidationResult(answer, claims, used, invalid, {k: v[:3] for k, v in highlights.items()},
                            status, round(faithfulness, 3), issues)

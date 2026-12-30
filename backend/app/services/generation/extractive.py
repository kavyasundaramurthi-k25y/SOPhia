"""Retrieval-only answer mode (no LLM configured).

Selects the evidence sentences / table rows most relevant to the question and
returns them verbatim, each with its citation. Nothing is paraphrased, so the
answer cannot contain a fact that is not in the cited source.
"""

from __future__ import annotations

import re

import numpy as np

from app.core.config import get_settings
from app.services.context.manager import ContextResult, _stem, key_terms, terminology
from app.services.embeddings.dense import get_dense_encoder
from app.services.retrieval.corpus_stats import idf
from app.utils.text import content_terms, extract_numbers, split_sentences

QUANT_RE = re.compile(r"\b(how (many|much|long|soon|quickly|fast)|limit|maximum|minimum|within|rate|cap|threshold|deadline|"
                      r"what (is|was) the)\b", re.I)
LIST_RE = re.compile(r"\b(steps?|process|procedure|how (do|does|should|can) (i|we|an?|the)|what (documents|items|are the)|which|list|"
                     r"requirements?|changed?|changes|what'?s new|escalat\w*)\b", re.I)
CHANGE_Q = re.compile(r"\b(chang\w*|differen\w*|what'?s new|updated?|new version|latest version|compare\w*)\b", re.I)
CHANGE_U = re.compile(r"\b(increas\w*|decreas\w*|introduc\w*|remov\w*|reduc\w*|chang\w*|replac\w*|no longer|from \S+ to \S+)\b", re.I)
ITEM_RE = re.compile(r"^(\d+(\.\d+)*[.)]?\s+|•\s*)")
# A list-trigger word that is part of a document's name ("the incident escalation
# SOP") says nothing about the shape of the answer; only the rest of the question does.
LIST_NAME_WORD_RE = re.compile(r"\b(escalat\w*|requirements?|process)\s+(sop|policy|guidelines?|handbook)\b", re.I)


def _wants_list(question: str) -> bool:
    return bool(LIST_RE.search(LIST_NAME_WORD_RE.sub(r"\2", question)))


def _is_heading(line: str) -> bool:
    return len(line) < 90 and not line.rstrip().endswith((".", ":")) and not line.startswith(("|", "•")) \
        and not re.match(r"^\d+(\.\d+)+\s+\S.*\.$", line)


def _units(e_text: str) -> list[tuple[str, bool]]:
    """Return (unit, is_list_item)."""
    lines = e_text.split("\n")
    units: list[tuple[str, bool]] = []
    header: list[str] | None = None
    for i, line in enumerate(lines):
        if line.startswith("|"):
            cells = [c.strip() for c in line.strip().strip("|").split("|")]
            if all(re.fullmatch(r"-{2,}", c) for c in cells if c):
                continue
            if header is None:
                header = cells
                continue
            pairs = [f"{h}: {v}" for h, v in zip(header[1:], cells[1:], strict=False) if v]
            units.append((f"{cells[0]} — " + "; ".join(pairs), True))
            continue
        header = None
        if _is_heading(line) and (i + 1 < len(lines)):
            continue
        if ITEM_RE.match(line):
            units.append((line, True))
            continue
        for sent in split_sentences(line):
            if len(sent) > 25 or extract_numbers(sent):
                units.append((sent, False))
    return units


def _bold_numbers(s: str) -> str:
    return re.sub(r"((?:[$₹€£]\s?)\d[\d,]*(?:\.\d+)?|\d[\d,]*(?:\.\d+)?(?:\s?(?:%|days?|weeks?|months?|hours?|minutes?|business days|"
                  r"working days|characters))|(?<=\s)\d{2,3}(?=[\s;,.)]|$))", r"**\1**", s, count=2)


def _clean(u: str) -> str:
    return re.sub(r"^•\s*", "", u.strip()).rstrip(".:;") + "."


GENERIC_SECTION_RE = re.compile(r"(purpose|scope|about this|introduction|overview)", re.I)
HEADER_Q = re.compile(r"\b(owner|owns|effective date|who (owns|approved|maintains)|classification|when did .* take effect)\b", re.I)
AMOUNT_RE = re.compile(r"[$₹€£]\s?(\d[\d,]*(?:\.\d+)?)\s*(k|thousand)?", re.I)
RANGE_RE = re.compile(r"(?:(up to|below|under|less than)\s+([\d,]+)|([\d,]+)\s*(?:to|-|–)\s*([\d,]+)|(above|over|more than)\s+([\d,]+))", re.I)


def _amounts(text: str) -> list[float]:
    out = []
    for m in AMOUNT_RE.finditer(text):
        v = float(m.group(1).replace(",", ""))
        out.append(v * 1000 if m.group(2) else v)
    return out


def _range_match(unit: str, amounts: list[float]) -> bool:
    for m in RANGE_RE.finditer(unit):
        try:
            if m.group(1):
                hi = float(m.group(2).replace(",", ""))
                if any(a <= hi for a in amounts):
                    return True
            elif m.group(3):
                lo, hi = float(m.group(3).replace(",", "")), float(m.group(4).replace(",", ""))
                if any(lo <= a <= hi for a in amounts):
                    return True
            elif m.group(5):
                lo = float(m.group(6).replace(",", ""))
                if any(a > lo for a in amounts):
                    return True
        except ValueError:
            continue
    return False


def generate_extractive(question: str, ctx: ContextResult, max_units: int = 4) -> str:
    supported = [p for p in ctx.parts if p.supported]
    if ctx.model and ctx.conflicts:
        lines = []  # do not lead with one side of a conflict
    elif ctx.model and len(ctx.parts) > 1:
        lines = []
        for p in supported:
            lines += ["", *(x for x in _answer_lines(p.query, ctx, 2, p.scored_as) if x.lstrip("- ") not in {y.lstrip("- ") for y in lines})]
    else:
        lines = _answer_lines(question, ctx, max_units, ctx.parts[0].scored_as if ctx.model else "")
        if not lines:
            return ""
    for c in ctx.conflicts:
        a, b = c["sources"]
        lines += ["", f"**Conflicting policies:** {c['description']} [{a}][{b}]"]
        if ctx.model:
            lines += ["", *(f"- {_clean(t)} [{n}]" for t, n in zip(c["statements"], c["sources"], strict=True))]
    for note in ctx.version_notes:
        cites = "".join(dict.fromkeys(re.findall(r"\[\d+\]", note)))
        plain = re.sub(r" ?\[\d+\]", "", note)
        lines += ["", f"**Version note:** {plain} {cites}".rstrip()]
    return "\n".join(lines).strip()


def _rescore(question: str, ctx: ContextResult, candidates: list[tuple[float, int, str, bool]], sims: dict[tuple[int, str], float],
             ) -> tuple[list[tuple[float, int, str, bool]], dict]:
    """Let the evidence model judge the most promising sentences. Sentences it
    scores lower than the best one lose rank, whatever words they share with the
    question."""
    s = get_settings()
    k = s.evidence_sentences
    by_sim = sorted(candidates, key=lambda c: -sims[(c[1], c[2])])
    short = list(dict.fromkeys([*candidates[: k // 2], *by_sim]))[:k]
    payload = {e.n: e.payload for e in ctx.evidence}
    head = {n: f"{p.get('title')} - {re.sub(r'^[0-9. ]+', '', str(p.get('section')).split(' > ')[-1])}: " for n, p in payload.items()}
    scores = dict(zip(short, ctx.model.score(question, [head[c[1]] + c[2] for c in short]), strict=True))
    best = max(scores.values())
    # sentences that were not judged rank below all that were judged to be close
    out = [(c[0] - s.evidence_sentence_weight * (best - scores[c] if c in scores else 1.5), *c[1:]) for c in candidates]
    shift = max(0.0, 1.0 - max(o[0] for o in out))  # later steps compare relative to a positive best score
    return sorted(((o[0] + shift, *o[1:]) for o in out), key=lambda c: -c[0]), {(c[1], c[2]): v for c, v in scores.items()}


def _answer_lines(question: str, ctx: ContextResult, max_units: int, scored_as: str = "") -> list[str]:
    enc = get_dense_encoder()
    q_vec = enc.encode_query(question)
    kt = {_stem(t) for t in key_terms(question)}
    allt = {_stem(t) for t in content_terms(question)}
    weights = {t: idf(t) for t in allt}
    # terminology map (employee wording -> policy wording) at reduced weight
    for t in key_terms(question):
        for alt in terminology().get(t.lower(), []):
            for w in content_terms(alt):
                st = _stem(w)
                if st not in kt:
                    kt.add(st)
                    allt.add(st)
                    weights[st] = 0.75 * idf(st)
    # Query words that name the document ("incident escalation SOP") already did
    # their job in retrieval; within the evidence they say nothing about which
    # sentence answers, so they count like supporting terms when picking units.
    title_stems = {_stem(t) for e in ctx.evidence for t in content_terms(str(e.payload.get("title", "")))}
    answer_kt = (kt - title_stems) or kt
    wants_number = bool(QUANT_RE.search(question))
    wants_list = _wants_list(question)
    wants_change = bool(CHANGE_Q.search(question))
    amounts = _amounts(question)
    candidates: list[tuple[float, int, str, bool]] = []
    units_by_n: dict[int, list[tuple[str, bool]]] = {}
    sims_by_unit: dict[tuple[int, str], float] = {}
    for e in ctx.evidence[:5]:
        section = str(e.payload.get("section", ""))
        if section == "Document Header" and not HEADER_Q.search(question):
            continue
        units = _units(e.text)
        if not units:
            continue
        units_by_n[e.n] = units
        vecs = enc.encode_documents([u for u, _ in units])
        sims = vecs @ q_vec
        # The section heading describes every unit under it ("6. Security
        # Requirements" -> its items are security requirements), at half weight.
        sec_stems = {_stem(t) for t in content_terms(section.split(" > ")[-1])}
        for (u, is_item), sim in zip(units, sims, strict=True):
            st = {_stem(t) for t in content_terms(u)}
            lex = sum(weights.get(t, 0.0) for t in st & answer_kt) + 0.3 * sum(weights.get(t, 0.0) for t in st & (allt - answer_kt))
            lex += 0.5 * sum(weights.get(t, 0.0) for t in (sec_stems & answer_kt) - st)
            sims_by_unit[(e.n, u)] = float(sim)
            score = float(sim) * 3 + lex - 0.25 * (e.n - 1)
            if wants_number and extract_numbers(u):
                score += 1.5
            if amounts and _range_match(u, amounts):
                score += 3.0
            if GENERIC_SECTION_RE.search(section):
                score -= 1.5
            if wants_change:
                score += (2.0 if CHANGE_U.search(u) else 0.0) + (1.5 if "change" in section.lower() else 0.0)
            candidates.append((score, e.n, u, is_item))
    if not candidates:
        return []
    candidates.sort(key=lambda c: -c[0])
    if ctx.model:
        candidates, judged = _rescore(scored_as or question, ctx, candidates, sims_by_unit)
    best = candidates[0]
    lines: list[str] = []
    # Procedural / list questions, or a lead sentence that introduces a list
    # ("... the following documents:"): return the ordered list of that passage
    list_n = None
    lead_raw = next((u for u, _ in units_by_n[best[1]] if u == best[2]), best[2])
    if lead_raw.rstrip().endswith(":") and sum(1 for _, it in units_by_n[best[1]] if it) >= 2:
        list_n = best[1]
    elif wants_list:
        item_best: dict[int, float] = {}
        for sc, n, _, is_item in candidates:
            if is_item and sum(1 for _, it in units_by_n[n] if it) >= 2:
                item_best[n] = max(item_best.get(n, -1e9), sc)
        if item_best:
            n, sc = max(item_best.items(), key=lambda kv: kv[1])
            if sc >= best[0] * 0.5:
                list_n = n
    if list_n is not None:
        units = units_by_n[list_n]
        intro = next((u for u, it in units if not it), None)
        if intro:
            lines.append(f"{_bold_numbers(_clean(intro))} [{list_n}]")
            lines.append("")
        for u, it in units:
            if it:
                lines.append(f"- {_clean(u)} [{list_n}]")
        extra = [c for c in candidates if c[1] != list_n and c[0] >= best[0] * 0.8][:1]
        for _, n, u, _ in extra:
            lines.append(f"- {_clean(u)} [{n}]")
    else:
        chosen = [best]
        rest = candidates[1:]
        if ctx.model:  # further sentences by meaning, not by shared words
            top = max(judged.values())
            rest = sorted((c for c in rest if judged.get((c[1], c[2]), -99) >= top - get_settings().evidence_margin), key=lambda c: -judged[(c[1], c[2])])
        for c in rest:
            if len(chosen) >= max_units or (not ctx.model and c[0] < best[0] * 0.6):
                break
            if any(_redundant(c[2], o[2]) for o in chosen):
                continue
            chosen.append(c)
        lines.append(f"{_bold_numbers(_clean(best[2]))} [{best[1]}]")
        if len(chosen) > 1:
            lines.append("")
            for _, n, u, _ in chosen[1:]:
                lines.append(f"- {_clean(u)} [{n}]")
    return lines


def _redundant(a: str, b: str) -> bool:
    """Near-identical wording is redundant only if it states the same numbers:
    "entitled to 20 days" and "after five years ... entitled to 22 days" are
    two different facts."""
    nums = lambda s: {re.sub(r"[^\d.%]", "", n) for n in extract_numbers(s)}  # noqa: E731
    return _overlap(a, b) > 0.7 and nums(a) == nums(b)


def _overlap(a: str, b: str) -> float:
    sa, sb = set(content_terms(a)), set(content_terms(b))
    return len(sa & sb) / max(1, min(len(sa), len(sb)))


def unit_similarity(question: str, texts: list[str]) -> np.ndarray:
    enc = get_dense_encoder()
    return enc.encode_documents(texts) @ enc.encode_query(question)

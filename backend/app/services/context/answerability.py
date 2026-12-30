"""Can the authorised, version-checked evidence answer this question?

No single similarity score decides. In this order:

1. access      only passages the user may read arrive here (filtered in Qdrant)
2. version     passages whose document was not in effect on the date asked about
               are removed first. No score can bring them back.
3. relevance   the evidence model must judge a passage to answer the question,
               for every part of a multi-part question
4. form        a question for hours or an amount of money needs a passage that
               states hours or an amount of money
5. conflict    active policies that state different values are reported as such

After generation, every sentence is still checked against its citation.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from app.core.config import get_settings
from app.services.context.evidence_model import EvidenceModel

ANSWERABLE = "ANSWERABLE"
PARTIAL = "PARTIALLY_ANSWERABLE"
UNANSWERABLE = "UNANSWERABLE"
CONFLICTED = "CONFLICTED"
WRONG_VERSION = "WRONG_VERSION"
UNAUTHORIZED = "UNAUTHORIZED"

_ASK = r"(?:how|what|who|when|where|which|why|can|could|do|does|did|is|are|am|will|would|should|must|may)\b"
_SPLIT = re.compile(r"\?\s+(?:and\s+|also,?\s+)?(?=\w)|[,;]?\s+(?:and|plus)\s+(?:also\s+)?(?=" + _ASK + ")", re.I)
_DEPENDENT = re.compile(r"\b(it|its|they|them|their|this|that|these|those|he|she|one|so|then|there)\b", re.I)


@dataclass
class Part:
    text: str  # as asked, shown to the user
    query: str  # what the evidence model reads
    search: str = ""  # what is searched for: the whole question if this part refers back to it ("who approves it?")
    chunk_ids: list[str] = field(default_factory=list)  # its candidates, best first
    scores: dict[str, float] = field(default_factory=dict)
    scored_as: str = ""  # the wording the evidence model matched best
    follow_up: bool = False
    supported: bool = False
    problem: str | None = None

    @property
    def score(self) -> float | None:
        return max(self.scores.values(), default=None)


@dataclass
class Assessment:
    status: str
    method: str  # "evidence model" | "word overlap"
    explanation: str
    score: float | None = None
    threshold: float | None = None
    supported: list[str] = field(default_factory=list)
    missing: list[str] = field(default_factory=list)
    checks: list[dict] = field(default_factory=list)
    asked_about: str | None = None  # the date or version named in the question

    def to_dict(self) -> dict:
        return {"status": self.status, "method": self.method, "explanation": self.explanation,
                "score": None if self.score is None else round(self.score, 3), "threshold": self.threshold,
                "supported": self.supported, "missing": self.missing, "checks": self.checks, "asked_about": self.asked_about}


def split_question(question: str, search_text: str | None = None) -> list[Part]:
    """Split "How many sick days do I get, and is dental covered?" into its
    questions. Anything unclear stays whole."""
    whole = search_text or question
    pieces = [p.strip(" ,;?") for p in _SPLIT.split(question)]
    first_asks = bool(re.match(_ASK, pieces[0], re.I))
    if not 2 <= len(pieces) <= 3 or not first_asks or any(len(p.split()) < 3 for p in pieces):
        return [Part(question, whole, question)]
    rest_ask = all(re.match(_ASK, p, re.I) for p in pieces[1:])
    if not rest_ask:
        return [Part(question, whole, question)]
    return [Part(p + "?", p + "?", question if back else p + "?", follow_up=back)
            for i, p in enumerate(pieces) for back in [bool(i and _DEPENDENT.search(p))]]


_UNIT_CHECKS = [
    (re.compile(r"\bhow many (?:\w+ )?(hours|minutes)\b", re.I), re.compile(r"\b(hours?|minutes?|hrs?|24/7)\b", re.I), "a number of hours"),
    (re.compile(r"\bhow many (?:\w+ )?(days|weeks|months)\b", re.I), re.compile(r"\b(days?|weeks?|months?|years?)\b", re.I), "a number of days"),
    (re.compile(r"\bin (dollars|usd|euros?|pounds?)\b", re.I), re.compile(r"[$€£]|\b(usd|eur|gbp|dollars?|euros?)\b", re.I), "an amount of money"),
]


def form_problem(question: str, text: str) -> str | None:
    """What a question asks for by its form and the passage does not contain."""
    return next((what for asks, has, what in _UNIT_CHECKS if asks.search(question) and not has.search(text)), None)


def policy_wording(question: str, terms: dict[str, list[str]]) -> str:
    """The question in the words policies use: "maternity leave" -> "parental leave"."""
    for word in sorted(terms, key=len, reverse=True):
        question = re.sub(rf"\b{re.escape(word)}\b", terms[word][0], question, flags=re.I)
    return question


def assess_part(part: Part, texts: dict[str, str], model: EvidenceModel, terms: dict[str, list[str]]) -> None:
    """Score the best passages of one part. ``texts``: chunk id -> text to judge."""
    s = get_settings()
    ids = [i for i in part.chunk_ids if i in texts][: s.evidence_passages]
    scores = model.score(part.query, [texts[i] for i in ids])
    part.scored_as = part.query
    other = policy_wording(part.query, terms)
    if ids and other != part.query and max(scores) < s.min_evidence_score + s.strong_evidence_margin:
        again = model.score(other, [texts[i] for i in ids])
        if max(again) > max(scores):
            part.scored_as, scores = other, [max(a, b) for a, b in zip(scores, again, strict=True)]
    part.scores = dict(zip(ids, scores, strict=True))
    # Read alone, "who approves it?" scores lower than a complete question
    needed = s.min_evidence_score - (s.follow_up_allowance if part.follow_up else 0.0)
    passed = [i for i in ids if part.scores[i] >= needed]
    problems = [form_problem(part.query, texts[i]) for i in passed]
    part.supported = any(p is None for p in problems)
    if passed and not part.supported:
        part.problem = problems[0]

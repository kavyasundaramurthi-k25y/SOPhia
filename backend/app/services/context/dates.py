"""Dates in questions: "on 15 March 2024", "as of 2024-03-15", "in March 2024",
"before 2024". Returns the period the question is about."""

from __future__ import annotations

import calendar
import re
from dataclasses import dataclass
from datetime import date, timedelta

_MONTHS = {m.lower(): i for i, m in enumerate(calendar.month_name) if m}
_MONTHS |= {m.lower(): i for i, m in enumerate(calendar.month_abbr) if m} | {"sept": 9}
_M = r"(?P<m>" + "|".join(sorted(_MONTHS, key=len, reverse=True)) + r")\.?"
_Y = r"(?P<y>(?:19|20)\d{2})"
_PREP = r"(?:\b(?P<prep>before|until|prior to|in|during|as of|as at|on|from)\s+(?:the\s+)?)?"
# "2000 dollars", "$2000" and "2000 points" are amounts, not years
_AMOUNT = r"(?!\s*(?:usd|eur|gbp|inr|dollars?|euros?|pounds?|rupees?|hours?|days?|miles?|km|points?|employees|people|%|k\b))"
_ORD = r"(?P<d>\d{1,2})(?:st|nd|rd|th)?"
_PATTERNS = [
    re.compile(_PREP + r"\b" + _Y + r"-(?P<mn>\d{2})-(?P<d>\d{2})\b", re.I),
    re.compile(_PREP + r"\b" + _ORD + r"\s+(?:of\s+)?" + _M + r",?\s+" + _Y + r"\b", re.I),
    re.compile(_PREP + r"\b" + _M + r"\s+" + _ORD + r",?\s+" + _Y + r"\b", re.I),
    re.compile(_PREP + r"\b" + _M + r",?\s+(?:of\s+)?" + _Y + r"\b", re.I),
    re.compile(_PREP + r"(?<![$€£₹,.\d])\b" + _Y + r"\b(?!-\d)(?![,.]\d)" + _AMOUNT, re.I),
]


@dataclass(frozen=True)
class Period:
    start: str  # ISO dates, inclusive
    end: str
    label: str
    before: bool  # "before X" / "until X": the last version in effect earlier than X
    terms: frozenset[str]  # words of the question that only express the date
    phrase: str = ""  # the date as written, with its preposition


def parse_period(question: str) -> Period | None:
    for pat in _PATTERNS:
        for m in pat.finditer(question):
            g = m.groupdict()
            year = int(g["y"])
            month = int(g["mn"]) if g.get("mn") else _MONTHS[g["m"].lower()] if g.get("m") else None
            day = int(g["d"]) if g.get("d") else None
            try:
                first = date(year, month or 1, day or 1)
            except ValueError:  # e.g. 2024-13-40
                continue
            last = first if day else date(year, month or 12, calendar.monthrange(year, month or 12)[1])
            prep = (g.get("prep") or "").lower()
            before = prep in ("before", "until", "prior to")
            label = re.sub(r"^" + re.escape(g.get("prep") or "") + r"\s+(the\s+)?", "", m.group(0).strip(), flags=re.I)
            terms = frozenset(re.findall(r"[a-z0-9]+", label.lower()) + [label.lower()])
            if before:
                return Period("0000-01-01", (first - timedelta(days=1)).isoformat(), label, True, terms, m.group(0))
            return Period(first.isoformat(), last.isoformat(), label, False, terms, m.group(0))
    return None


def without_date(question: str) -> str:
    """The question without its date. The date selects the document version; the
    passage itself rarely repeats it."""
    p = parse_period(question)
    if p is None:
        return question
    rest = re.sub(r"\s+([?.,!])", r"\1", " ".join(question.replace(p.phrase, " ", 1).split())).strip(" ,")
    return rest if len(rest.split()) >= 3 else question


def is_past(question: str, today: date | None = None) -> bool:
    p = parse_period(question)
    return p is not None and p.end < (today or date.today()).isoformat()

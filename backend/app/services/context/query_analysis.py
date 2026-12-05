"""Light-weight query understanding: temporal/version intent."""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date

HISTORICAL_RE = re.compile(
    r"\b(previous(ly)?|prior|old(er)?|earlier|former(ly)?|past|used to|superseded|original(ly)?|retired|"
    r"v\d+(\.\d+)?|version\s+\d+(\.\d+)?|(in|during|before)\s+(19|20)\d{2}|(19|20)\d{2}\s+(policy|version|sop))\b",
    re.I,
)
CHANGE_RE = re.compile(
    r"\b(change[sd]?|changing|differen(t|ce|ces)|compare|comparison|updated?|what'?s new|new version|latest version|"
    r"increase[sd]?|decrease[sd]?|revis(ed|ion))\b",
    re.I,
)


@dataclass
class QueryIntent:
    historical: bool
    change: bool

    @property
    def version_scope(self) -> str:
        return "all" if (self.historical or self.change) else "active"

    @property
    def label(self) -> str:
        if self.change:
            return "version_change"
        if self.historical:
            return "historical"
        return "current"


YEAR_RE = re.compile(r"\b((?:19|20)\d{2})\b")


def analyse(query: str) -> QueryIntent:
    historical = bool(HISTORICAL_RE.search(query))
    # any explicit past year ("the 2023 travel policy") points at an older version
    if not historical:
        historical = any(int(y) < date.today().year for y in YEAR_RE.findall(query))
    return QueryIntent(historical=historical, change=bool(CHANGE_RE.search(query)))

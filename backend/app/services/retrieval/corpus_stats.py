"""Corpus term statistics (document frequency over indexed chunks).

Used to weight query terms by specificity: a question about "gym membership
reimbursement" must not be considered answered just because "reimbursement"
is common in the corpus. Cached and rebuilt when the chunk set changes.
"""

from __future__ import annotations

import math
import threading
from collections import Counter

from sqlalchemy import func, select

from app.database.session import session_scope
from app.models.orm import Chunk
from app.utils.text import content_terms, stem

_lock = threading.Lock()
_cache: dict = {"key": None, "df": Counter(), "n": 0}


def _key() -> tuple:
    with session_scope() as s:
        return tuple(s.execute(select(func.count(Chunk.id), func.sum(Chunk.token_count))).one())


def stats() -> tuple[Counter, int]:
    key = _key()
    with _lock:
        if _cache["key"] != key:
            df: Counter = Counter()
            n = 0
            with session_scope() as s:
                for (text,) in s.execute(select(Chunk.text)):
                    n += 1
                    df.update({stem(t) for t in content_terms(text)})
            _cache.update(key=key, df=df, n=n)
        return _cache["df"], _cache["n"]


def idf(term_stem: str) -> float:
    df, n = stats()
    return math.log((n + 1) / (df.get(term_stem, 0) + 0.5)) if n else 1.0


def max_idf() -> float:
    _, n = stats()
    return math.log((n + 1) / 0.5) if n else 1.0


def invalidate() -> None:
    with _lock:
        _cache["key"] = None

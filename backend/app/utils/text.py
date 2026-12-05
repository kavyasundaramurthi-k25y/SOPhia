"""Text helpers shared by ingestion, retrieval, context management and evaluation."""

from __future__ import annotations

import re
import unicodedata
from functools import lru_cache

_WS = re.compile(r"[ \t ]+")
_MULTI_NL = re.compile(r"\n{3,}")
WORD_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9\-\./]*[A-Za-z0-9%]|[A-Za-z0-9]")
NUMBER_RE = re.compile(r"(?:[$₹€£]\s?)?\d[\d,]*(?:\.\d+)?\s?(?:%|days?|weeks?|months?|hours?|minutes?|mins?|business days|characters)?", re.I)
SENT_SPLIT = re.compile(r"(?<=[.!?])\s+(?=[A-Z0-9(\"'\[])|\n+")

STOPWORDS = frozenset(
    """a an and are as at be been but by can could did do does for from had has have how i if in into is it its
    may me might must my no not of on or our shall should so such than that the their them then there these they
    this those to under up upon was we were what when where which while who whom why will with within would you your
    any all also about after before per each other more most many much am like else let lets please hi hello""".split()
)


def normalize_whitespace(text: str) -> str:
    text = unicodedata.normalize("NFKC", text)
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    text = "\n".join(_WS.sub(" ", line).strip() for line in text.split("\n"))
    return _MULTI_NL.sub("\n\n", text).strip()


def tokenize_words(text: str) -> list[str]:
    return [t.lower().strip(".") for t in WORD_RE.findall(text)]


def content_terms(text: str) -> list[str]:
    return [t for t in tokenize_words(text) if t not in STOPWORDS and len(t) > 1]


def split_sentences(text: str) -> list[str]:
    parts = [p.strip(" -•\t") for p in SENT_SPLIT.split(text)]
    return [p for p in parts if len(p) > 2]


def extract_numbers(text: str) -> set[str]:
    out = set()
    for m in NUMBER_RE.findall(text):
        v = re.sub(r"[\s,]", "", m.lower())
        v = v.replace("mins", "minutes").replace("min", "minute") if "min" in v else v
        out.add(v.rstrip("s") if v.endswith("days") or v.endswith("weeks") else v)
    return out


@lru_cache(maxsize=1)
def _encoder():
    try:  # tiktoken needs to fetch its BPE table once; fall back gracefully offline
        import tiktoken

        return tiktoken.get_encoding("cl100k_base")
    except Exception:  # noqa: BLE001
        return None


def count_tokens(text: str) -> int:
    enc = _encoder()
    if enc is not None:
        return len(enc.encode(text))
    # Empirical approximation for English policy text (~1.33 tokens/word,
    # punctuation and numbers counted separately).
    return max(1, int(len(re.findall(r"\w+|[^\w\s]", text)) * 1.1))


def token_counter_name() -> str:
    return "tiktoken:cl100k_base" if _encoder() is not None else "heuristic"


try:  # Snowball stemmer (bundled with fastembed); simple suffix stripping otherwise
    from py_rust_stemmers import SnowballStemmer as _Snowball

    _snow = _Snowball("english")

    def stem(word: str) -> str:
        return _snow.stem_word(word.lower())
except Exception:  # noqa: BLE001  pragma: no cover

    def stem(word: str) -> str:
        w = word.lower()
        for suf in ("ations", "ation", "ments", "ment", "ings", "ing", "ies", "ed", "es", "s"):
            if len(w) > len(suf) + 3 and w.endswith(suf):
                return w[: -len(suf)]
        return w


def linearize_tables(text: str) -> list[str]:
    """Split chunk text into readable units, rendering each Markdown table row
    together with its column headers ("SEV1 — Acknowledge within: 15 minutes")
    so a row can be scored or quoted on its own."""
    out: list[str] = []
    header: list[str] | None = None
    for line in text.split("\n"):
        if line.startswith("|"):
            cells = [c.strip() for c in line.strip().strip("|").split("|")]
            if all(re.fullmatch(r":?-{2,}:?", c) for c in cells if c):
                continue
            if header is None:
                header = cells
                continue
            pairs = [f"{h}: {v}" for h, v in zip(header[1:], cells[1:], strict=False) if v]
            out.append(f"{cells[0]} — " + "; ".join(pairs))
        else:
            header = None
            out.extend(split_sentences(line))
    return [u for u in out if u.strip()]

"""Information-retrieval metrics.

Relevance labels are graded: 2 = passage states the answer, 1 = supporting
context, 0 = not relevant.

* Hit Rate@K, MRR, Recall@K and Precision@K use *binary* relevance where only
  grade-2 ("answer-bearing") passages count as relevant.
    Hit@K       = 1 if any relevant passage is in the top K
    MRR         = 1 / rank of the first relevant passage (0 if none retrieved
                  within the evaluated list)
    Recall@K    = |relevant ∩ top K| / |relevant|
    Precision@K = |relevant ∩ top K| / K
* nDCG@K uses the graded labels with gain (2^g - 1) and log2 discount,
  normalised by the ideal ordering of all labelled passages.
Metrics are averaged over questions that have at least one grade-2 passage
(abstention questions are scored separately).
"""

from __future__ import annotations

import math


def hit_at_k(ranked: list[str], relevant: set[str], k: int) -> float:
    return 1.0 if any(c in relevant for c in ranked[:k]) else 0.0


def reciprocal_rank(ranked: list[str], relevant: set[str]) -> float:
    for i, c in enumerate(ranked, start=1):
        if c in relevant:
            return 1.0 / i
    return 0.0


def recall_at_k(ranked: list[str], relevant: set[str], k: int) -> float:
    if not relevant:
        return 0.0
    return len(set(ranked[:k]) & relevant) / len(relevant)


def precision_at_k(ranked: list[str], relevant: set[str], k: int) -> float:
    return len(set(ranked[:k]) & relevant) / k


def ndcg_at_k(ranked: list[str], grades: dict[str, int], k: int) -> float:
    def dcg(gs: list[int]) -> float:
        return sum((2**g - 1) / math.log2(i + 2) for i, g in enumerate(gs))

    actual = dcg([grades.get(c, 0) for c in ranked[:k]])
    ideal = dcg(sorted(grades.values(), reverse=True)[:k])
    return actual / ideal if ideal > 0 else 0.0


def retrieval_metrics(ranked: list[str], grades: dict[str, int], ks: tuple[int, ...] = (1, 3, 5, 10)) -> dict:
    relevant = {c for c, g in grades.items() if g >= 2}
    out = {"mrr": reciprocal_rank(ranked, relevant)}
    for k in ks:
        out[f"hit@{k}"] = hit_at_k(ranked, relevant, k)
        out[f"recall@{k}"] = recall_at_k(ranked, relevant, k)
        out[f"precision@{k}"] = precision_at_k(ranked, relevant, k)
        out[f"ndcg@{k}"] = ndcg_at_k(ranked, grades, k)
    return out


def mean(values: list[float]) -> float:
    return sum(values) / len(values) if values else 0.0


def percentile(values: list[float], p: float) -> float:
    if not values:
        return 0.0
    s = sorted(values)
    idx = min(len(s) - 1, max(0, int(round(p / 100 * (len(s) - 1)))))
    return s[idx]

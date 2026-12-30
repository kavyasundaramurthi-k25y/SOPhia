import math

import pytest

from app.services.evaluation.metrics import (
    hit_at_k,
    ndcg_at_k,
    precision_at_k,
    recall_at_k,
    reciprocal_rank,
    retrieval_metrics,
)

RANKED = ["a", "b", "c", "d", "e"]


def test_hit_and_mrr():
    assert hit_at_k(RANKED, {"c"}, 2) == 0.0
    assert hit_at_k(RANKED, {"c"}, 3) == 1.0
    assert reciprocal_rank(RANKED, {"c", "e"}) == pytest.approx(1 / 3)
    assert reciprocal_rank(RANKED, {"z"}) == 0.0


def test_recall_and_precision():
    assert recall_at_k(RANKED, {"b", "z"}, 5) == 0.5
    assert precision_at_k(RANKED, {"a", "b"}, 5) == pytest.approx(0.4)


def test_ndcg_graded():
    grades = {"b": 2, "d": 1}
    dcg = (2**2 - 1) / math.log2(3) + (2**1 - 1) / math.log2(5)
    idcg = (2**2 - 1) / math.log2(2) + (2**1 - 1) / math.log2(3)
    assert ndcg_at_k(RANKED, grades, 5) == pytest.approx(dcg / idcg)
    assert ndcg_at_k(["b", "d"], grades, 2) == pytest.approx(1.0)


def test_binary_metrics_only_count_grade_two():
    m = retrieval_metrics(["x", "y"], {"x": 1, "y": 2}, (1, 2))
    assert m["hit@1"] == 0.0 and m["hit@2"] == 1.0 and m["mrr"] == 0.5


@pytest.mark.parametrize("name", ["holdout_v2", "holdout_v3"])
def test_heldout_datasets_are_frozen(name):
    """These held-out sets were frozen before any prediction was made on it;
    editing it (e.g. to fit model output) must be a deliberate, visible act."""
    import hashlib
    from pathlib import Path

    d = Path(__file__).resolve().parents[2] / "evaluation" / "golden_dataset"
    data = (d / f"{name}_dataset.json").read_bytes().replace(b"\r\n", b"\n")
    expected = (d / f"{name}_dataset.sha256").read_text().split()[0]
    assert hashlib.sha256(data).hexdigest() == expected

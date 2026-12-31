"""These numerical tests require real NumPy and FAISS but no model."""

from dataclasses import replace

import numpy as np
import pytest

from app.ingestion import SourceDocument
from app.retrieval.encoder import DIMENSION
from app.retrieval.evidence import Budget, Tokens, document_page, prepare
from app.retrieval.index import ExactIndex


def row(*coords):
    result = np.zeros(DIMENSION, dtype=np.float32)
    result[: len(coords)] = coords
    return result


def records(*names):
    page = document_page(SourceDocument(title="t", text="same"))
    (r,) = prepare([page], Budget(lambda value: Tokens(3, ((0, len(value)),)), 256))
    return tuple(replace(r, occurrence_id=name) for name in names)


def test_full_scores_include_negative_cosines_and_oversized_k():
    index = ExactIndex(records("a", "b", "c"), np.stack([row(-1), row(0, 1), row(0.6, 0.8)]))
    q = row(1)[None, :]
    hits = index.search(q, 99)
    assert [h.record.occurrence_id for h in hits] == ["c", "b", "a"]
    assert [h.score for h in hits] == pytest.approx([0.6, 0, -1])
    assert index.compare(q, 2)["max_abs_error"] < 1e-6


def test_ties_across_cutoff_use_occurrence_id_after_reordering():
    names = records("c", "b", "a")
    matrix = np.stack([row(1), row(1), row(1)])
    for order in (names, names[::-1]):
        index = ExactIndex(order, matrix)
        assert [h.record.occurrence_id for h in index.search(row(1)[None, :], 2)] == ["a", "b"]
        assert index.compare(row(1)[None, :], 2)["top_k_equal"]


def test_near_tie_reports_membership_difference_without_hiding_scores():
    # Equal float32 inner products. The direct cosine favors the slightly shorter row.
    index = ExactIndex(records("a", "b"), np.stack([row(0.6, 0.8000001), row(0.6, 0.8)]))
    check = index.compare(row(1)[None, :], 1)
    assert check["rows"] == 2 and check["cutoff_differences"] == ["a", "b"]
    assert not check["top_k_equal"] and 0 < check["max_abs_error"] < 1e-5


def test_empty_index_and_invalid_k():
    index = ExactIndex((), np.empty((0, DIMENSION), np.float32))
    query = row(1)[None, :]
    assert index.search(query) == [] and index.compare(query)["rows"] == 0
    for k in (0, -1, True, 2.5):
        with pytest.raises(ValueError, match="positive"):
            index.search(query, k)


@pytest.mark.parametrize(
    "bad",
    [
        row(0)[None, :],
        row(2)[None, :],
        row(np.nan)[None, :],
        row(np.inf)[None, :],
        row(1),
        row(1)[None, :-1],
        row(1)[None, :].astype(np.float64),
        np.ones((1, DIMENSION * 2), np.float32)[:, ::2],
    ],
)
def test_reject_malformed_index_and_query(bad):
    with pytest.raises(ValueError):
        ExactIndex(records("x"), bad)
    index = ExactIndex(records("x"), row(1)[None, :])
    with pytest.raises(ValueError):
        index.search(bad)


def test_invalid_positions_and_non_top_row_error_detected(monkeypatch):
    index = ExactIndex(records("a", "b"), np.stack([row(1), row(0, 1)]))
    for ids in [[0, -1], [1, 1], [0, 2]]:
        monkeypatch.setattr(
            index.flat, "search", lambda q, n, ids=ids: (np.array([[1, 0]]), np.array([ids]))
        )
        with pytest.raises(ValueError, match="invalid rows"):
            index.search(row(1)[None, :], 1)
    monkeypatch.setattr(
        index.flat, "search", lambda q, n: (np.array([[1, 0.001]]), np.array([[0, 1]]))
    )
    with pytest.raises(ValueError, match="parity"):
        index.compare(row(1)[None, :], 1)

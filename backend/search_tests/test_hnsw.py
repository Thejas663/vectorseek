"""Exercise real FAISS, including failures at the native row boundary."""

from dataclasses import replace
from unittest.mock import patch

import faiss
import numpy as np
import pytest

from app.ingestion import SourceDocument
from app.retrieval.encoder import DIMENSION
from app.retrieval.evidence import Hit, document_page, prepare
from app.retrieval.hnsw import GraphConfig, HNSWIndex, Neighbors, map_neighbors
from app.retrieval.vectors import document_vectors
from examples.ann_reference import Oracle
from examples.search_corpus import cricket_pages, questions
from tests.retrieval.reference import records


def matrix(*values):
    rows = np.zeros((len(values), DIMENSION), np.float32)
    rows[:, 0] = values
    return rows


def test_bounded_graph_without_flat_fallback():
    rows = records("same", "same", "negative")
    a = replace(rows[0], source=replace(rows[0].source, page_number=3))
    rows = (rows[1], a, rows[2])
    vectors = matrix(1, 1, -1)
    with (
        patch.object(faiss, "IndexFlatIP", side_effect=AssertionError("flat")),
        patch("app.retrieval.index.ExactIndex", side_effect=AssertionError("exact")),
    ):
        graph = HNSWIndex(rows, vectors, GraphConfig(8, 64, 1))
        assert graph.native.metric_type == faiss.METRIC_INNER_PRODUCT
        assert graph.native.hnsw.efConstruction == 64 and graph.native.hnsw.nb_neighbors(1) == 8
        with patch.object(graph.native, "search", wraps=graph.native.search) as scan:
            first = graph.search(matrix(1), 1)
            assert len(first.hits) == 1 and first.ef_search == 1
            assert scan.call_count == 1 and scan.call_args.args[1] == 1
            result = graph.search(matrix(1), 200)
            assert scan.call_count == 2 and scan.call_args.args[1] == 3
        assert result.effective_k == result.ef_search == 3 and result.requested == 200
        assert [hit.record.source.page_number for hit in result.hits] == [3, 1, 1]
        assert [hit.score for hit in result.hits] == [1, 1, -1]
        assert graph.search(matrix(1), 1).ef_search == 1


def test_empty_singleton_and_excluded_recall():
    empty = HNSWIndex((), matrix())
    with patch.object(empty.native, "search", side_effect=AssertionError("empty search")):
        result = empty.search(matrix(1), 3)
    assert result.hits == () and result.effective_k == 0 and not result.warning
    summary = Oracle((), matrix(), matrix(1), 3).measure([result])
    assert summary["excluded_empty"] == 1 and summary["prefixes"][3]["strict"]["mean"] is None
    graph = HNSWIndex(records("one"), matrix(-1))
    assert graph.search(matrix(1), 5).hits[0].score == -1


def test_shortage_preserves_denominator_and_never_retries():
    rows = records("first", "last")
    graph = HNSWIndex(rows, matrix(1, -1))
    raw = np.array([[1, -np.inf]]), np.array([[0, -1]])
    with patch.object(graph.native, "search", return_value=raw) as scan:
        result = graph.search(matrix(1), 5)
    assert scan.call_count == 1 and scan.call_args.args[1] == 2
    assert result.warning and result.hits == (Hit(rows[0], 1),)
    metrics = Oracle(rows, matrix(1, -1), matrix(1), 3).measure([result])
    assert metrics["underfilled"] == 1
    assert metrics["prefixes"][3]["strict"] == {
        "mean": 0.5,
        "imperfect": 1,
        "worst": 0.5,
        "queries": 1,
    }


@pytest.mark.parametrize(
    "ids,values",
    [
        ([0, 0], [1, 1]),
        ([0, -2], [1, 0]),
        ([2, 0], [0, 1]),
        ([0, 1], [0, np.nan]),
        ([0, 1], [np.inf, 0]),
        ([0.0, 1.0], [1, 1]),
        ([0], [1, 1]),
    ],
)
def test_bad_native_response(ids, values):
    with pytest.raises(ValueError, match="FAISS"):
        map_neighbors(records("one", "two"), (np.array([values]), np.array([ids])), 2)


def test_direct_cosine_rejects_wrong_row_score_and_revision():
    rows = records("north", "south")
    oracle = Oracle(rows, matrix(1, -1), matrix(1), 3)
    for bad in (Hit(rows[1], 1), Hit(rows[1], -0.99), Hit(replace(rows[0], text="wrong"), 1)):
        with pytest.raises(ValueError):
            oracle.verify(0, Neighbors((bad,), 1, 1, 32))


def test_reject_before_native_allocation():
    rows = records("same", "same")
    with patch.object(faiss, "IndexHNSWFlat", side_effect=AssertionError("native allocation")):
        for settings in (
            (1, 128, 32),
            (65, 128, 32),
            (16, 15, 32),
            (16, 513, 32),
            (True, 128, 32),
            (16, False, 32),
            (16, 128, True),
            (16.5, 128, 32),
            (16, 128.0, 32),
            (16, 128, 1.5),
            (16, 128, 0),
            (16, 128, 8193),
        ):
            with pytest.raises(ValueError):
                HNSWIndex(rows, matrix(1, 1), GraphConfig(*settings))
        with pytest.raises(ValueError):
            HNSWIndex((rows[0], rows[0]), matrix(1, 1))
        for bad in (
            matrix(1),
            matrix(1, 0),
            matrix(1, np.nan),
            matrix(1, np.inf),
            matrix(1, 1)[:, :-1],
            matrix(1, 1).astype(np.float64),
            matrix(1, 1)[::-1],
        ):
            with pytest.raises(ValueError):
                HNSWIndex(rows, bad)


def test_invalid_queries_and_runtime_drift():
    graph = HNSWIndex(records("one"), matrix(1))
    with patch.object(graph.native, "search", side_effect=AssertionError("native search")):
        for bad in (False, True, 0, -2, 1.2, "1"):
            with pytest.raises(ValueError):
                graph.search(matrix(1), bad)
            with pytest.raises(ValueError):
                graph.search(matrix(1), ef_search=bad)
        for q in (matrix(1, 1), matrix(np.nan), matrix(0), matrix(1)[:, :-1]):
            with pytest.raises(ValueError):
                graph.search(q)
        graph.native.hnsw.efConstruction = 63
        with pytest.raises(ValueError, match="Unexpected"):
            graph.search(matrix(1))


def test_model_rows_and_children_with_graph_only(model):
    pages = cricket_pages()
    label = questions(pages)[3]
    page = document_page(SourceDocument(title="Overflow", text="x " * 270 + "scarlet telescope"))
    subset = (pages[2], page)
    rows = prepare(subset, model.budget)
    assert len(rows) == 3 and rows[1].child_id != rows[2].child_id
    vectors, _ = document_vectors(rows, model)
    graph = HNSWIndex(rows, vectors)
    query = model.query(label["query"])
    result = graph.search(query, 2)
    assert 0 < len(result.hits) <= 2
    assert Oracle(rows, vectors, query, 3).verify(0, result) <= 1e-5
    sources = {p.source: p.original for p in subset}
    for record in graph.records:
        assert record.excerpt == sources[record.source][record.source_start : record.source_end]

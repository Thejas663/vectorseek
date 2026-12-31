"""Check all rows against exhaustive BM25, float64 cosine and separate array arithmetic."""

from unittest.mock import patch

import numpy as np

from app.ingestion import SourceDocument
from app.retrieval.comparison import CompareSearch
from app.retrieval.evidence import document_page, prepare
from app.retrieval.index import Search
from app.retrieval.weights import tokenizer_budget
from examples.compare_search import evaluate_comparison
from examples.search_corpus import cricket_pages, questions
from examples.search_output import comparison_output
from tests.retrieval.reference import exhaustive


def test_verified_tokenizer_produces_identical_windows_and_independent_children(model):
    budget = tokenizer_budget()
    value = "\ufeffಕನ್ನಡ  खेलो 🏏 Cafe\u0301\r\n" + ("x " * 270) + "scarlet telescope"
    pages = (document_page(SourceDocument(title="Overflow", text=value)),)
    search = Search.build(pages, model)
    rows = search.index.records
    assert budget.limit == model.budget.limit
    for text in [value, "x " * 600, "[UNK] café 36_24", "unaffordable?!"]:
        assert budget.tokenize(text) == model.budget.tokenize(text)
    assert rows == prepare(pages, budget)
    assert len(rows) == 2 and rows[0].passage_id == rows[1].passage_id
    assert rows[0].child_id != rows[1].child_id
    result = CompareSearch(search).score("telescope")
    assert [h.record for h in result.lexical.hits] == [rows[1]]
    assert {h.record for h in result.channels.rank()} == set(rows)
    assert prepare(cricket_pages(), budget) == prepare(cricket_pages(), model.budget)


def test_evaluation_reuses_one_pair_and_a_single_forward_per_query(model):
    pages = cricket_pages()
    labels = questions(pages)
    engine = CompareSearch(Search.build(pages, model))
    before = model.query_calls
    index = engine.search.index
    with (
        patch.object(index.flat, "search", wraps=index.flat.search) as scan,
        patch.object(engine.lexical, "score", wraps=engine.lexical.score) as lookups,
    ):
        report = evaluate_comparison(engine, labels)
    assert model.query_calls - before == scan.call_count == lookups.call_count == 15
    assert report["parity"]["endpoint_checks"] == 30
    assert report["parity"]["scores"] == 225 and report["parity"]["equal_top_3"] == 15
    assert report["alpha"] == 0.5 and report["covered"] == report["indexed_records"] == 15
    assert [r["semantic"] for r in report["results"]] == [
        5,
        7,
        1,
        1,
        1,
        7,
        1,
        3,
        1,
        1,
        12,
        7,
        2,
        1,
        1,
    ]
    assert [x["alpha"] for x in report["sensitivity"]] == [0, 0.25, 0.5, 0.75, 1]
    for mode, i in (("lexical", 0), ("semantic", 4), ("hybrid", 2)):
        stats = report["modes"][mode]
        for field in ("queries", "hit_at_1", "hit_at_3", "mrr"):
            assert stats[field] == report["sensitivity"][i][field]


def test_coverage_never_promotes_missing_lexical_hits_or_dropped_spans(model):
    pages = cricket_pages()
    engine = CompareSearch(Search.build(pages, model))
    target = questions(pages)[0]["target"]
    label = {"id": "covered", "query": "zzzzquux", "target": target}
    missing = {**label, "id": "absent", "target": {**target, "source_end": 10000}}
    result = evaluate_comparison(engine, [label, missing])
    assert result["queries"] == 2 and result["coverage_failures"] == ["absent"]
    assert result["modes"]["lexical"]["mrr"] == 0
    assert all(r["lexical"] is None for r in result["results"])
    first, last = result["results"]
    assert first["semantic"] == first["hybrid"] and first["hybrid"] is not None
    assert last["hybrid"] is last["semantic"] is None
    assert result["modes"]["hybrid"]["mrr"] == 0.5 / first["semantic"]


def _scaled(values, *, lexical=False):
    base = 0 if lexical else values.min()
    width = values.max() - base
    return (values - base) / width if width else np.zeros_like(values)


def _ordered(ids, values, *, positive_only=False):
    order = np.lexsort((ids, -values))
    return [ids[i] for i in order if not positive_only or values[i] > 0]


def test_all_frozen_scores_and_orders(model):
    pages = cricket_pages()
    labels = questions(pages)
    search = Search.build(pages, model)
    engine = CompareSearch(search)
    records = search.index.records
    ids = [r.occurrence_id for r in records]
    matrix = search.index.rows.astype(np.float64)
    errors = {"BM25": 0, "cosine": 0, "fusion": 0, "sum": 0, "end_to_end": 0}
    pairs = blended = orders = 0
    for label in labels:
        query = label["query"]
        with patch.object(search.index, "search", wraps=search.index.search) as scan:
            result = engine.score(query)
        vector = scan.call_args.args[0][0].astype(np.float64)
        reference = np.array(exhaustive(records, query))
        cosine = (matrix @ vector) / (np.linalg.norm(matrix, axis=1) * np.linalg.norm(vector))
        channel = result.channels
        raw = np.array([channel.scores[key].cosine for key in ids])
        lexical = np.array([channel.scores[key].bm25 for key in ids])
        errors["BM25"] = max(errors["BM25"], abs(lexical - reference).max())
        errors["cosine"] = max(errors["cosine"], abs(raw - cosine).max())
        pairs += len(ids)
        for alpha in (0, 0.25, 0.5, 0.75, 1):
            # Isolate fusion arithmetic using the actual float32 search scores.
            left = (1 - alpha) * _scaled(reference, lexical=True)
            expected = left + alpha * _scaled(raw)
            independent = left + alpha * _scaled(cosine)
            scores = reference if alpha == 0 else cosine if alpha == 1 else independent
            expected_ids = _ordered(ids, scores, positive_only=alpha == 0)
            report = comparison_output(engine.lexical, result, "hybrid", alpha, len(records))
            hits = report["hits"]
            assert [hit["record"]["occurrence_id"] for hit in hits] == expected_ids
            orders += 1
            if alpha in (0, 1):
                endpoint = (
                    result.lexical.hits
                    if alpha == 0
                    else search.index.search(scan.call_args.args[0], len(records))
                )
                assert channel.rank(alpha, 99) == list(endpoint)
                continue
            for hit in hits:
                row = ids.index(hit["record"]["occurrence_id"])
                actual = hit["score"]
                assert hit["sum"] == actual
                terms = sum(m["contribution"] for m in hit["matches"])
                assert abs(terms - reference[row]) < 1e-12
                errors["fusion"] = max(errors["fusion"], abs(expected[row] - actual))
                errors["end_to_end"] = max(errors["end_to_end"], abs(independent[row] - actual))
                errors["sum"] = max(
                    errors["sum"],
                    abs(actual - (hit["lexical_weighted"] + hit["semantic_weighted"])),
                    abs(left[row] - hit["lexical_weighted"]),
                    abs(alpha * _scaled(raw)[row] - hit["semantic_weighted"]),
                )
                blended += 1
    print(
        "Pairs, mixed scores, full orders",
        pairs,
        blended,
        orders,
        "max errors",
        {k: float(v) for k, v in errors.items()},
    )
    assert (pairs, blended, orders) == (225, 675, 75)
    assert max(errors["BM25"], errors["fusion"], errors["sum"]) < 1e-12
    assert max(errors["cosine"], errors["end_to_end"]) < 1e-5

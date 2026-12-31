"""Explicit offline integration suite. Missing packages or weights fail this run."""

import socket
import sys
from unittest.mock import patch

import numpy as np
import pytest
from threadpoolctl import threadpool_info

from app.ingestion import SourceDocument
from app.ingestion.files import SourceFile, ingest_file
from app.retrieval.encoder import MiniLM
from app.retrieval.evidence import document_page, file_pages
from app.retrieval.index import Search
from examples.evaluate_search import evaluate
from examples.file_samples import CALL, coaching_pdf
from examples.search_corpus import cricket_pages, questions


@pytest.fixture(scope="module")
def model():
    # Even the initial load must work without Python socket connections.
    with patch.object(socket.socket, "connect", side_effect=AssertionError("Unexpected network")):
        yield MiniLM()


def test_genuine_corpus_inference_and_cache(model, tmp_path):
    pages = cricket_pages()
    labels = questions(pages)
    cache = tmp_path / "public.vectors"
    search = Search.build(pages, model, cache=cache)
    if sys.platform == "darwin":
        runtimes = [entry for entry in threadpool_info() if entry["internal_api"] == "openmp"]
        assert len(runtimes) == 1 and runtimes[0]["num_threads"] == 1
    assert search.index.rows.shape == (15, 384)
    assert search.stats.document_calls == 2 and search.stats.recomputed_vectors == 15
    reload = Search.build(pages, model, cache=cache)
    assert reload.stats.reused_rows == 15 and reload.stats.document_calls == 0
    assert np.array_equal(search.index.rows, reload.index.rows)
    before = model.query_calls
    result = evaluate(reload, labels)
    assert model.query_calls - before == 15
    assert result["covered"] == 15
    assert result["parity"]["scores"] == 225
    assert result["parity"]["max_abs_error"] <= 1e-5
    assert result["parity"]["equal_top_3"] == 15
    assert result["queries"] == 15 and 0 <= result["mrr"] <= 1
    print("Development ranks", [q["rank"] for q in result["results"]], result["parity"])


def test_real_token_limit_and_untruncated_suffix(model):
    assert model.budget.limit == 256
    assert model.budget.tokenize("x " * 254).count == 256
    assert model.budget.tokenize("x " * 600).count == 602
    with pytest.raises(ValueError, match="257 tokens"):
        model.query("x " * 255)
    with pytest.raises(ValueError, match="over-budget"):
        model.documents(["x " * 255])
    phrase = "scarlet telescope"
    text = "\ufeffಕನ್ನಡ  खेलो 🏏 Cafe\u0301\r\n" + ("x " * 270) + phrase
    page = document_page(SourceDocument(title="Overflow", text=text))
    (parent,) = page.passages
    assert model.budget.tokenize(parent.text).count > 256
    # Observe real BERT inputs so the evidence strings cannot mask a truncated forward pass.
    bert = model.model[0].model
    with patch.object(bert, "forward", wraps=bert.forward) as forward:
        search = Search.build((page,), model)
    actual = []
    for call in forward.call_args_list:
        ids = call.kwargs["input_ids"]
        masks = call.kwargs["attention_mask"]
        actual.extend(seq[mask.bool()].tolist() for seq, mask in zip(ids, masks, strict=True))
    expected = [
        model.model.tokenizer(r.text, truncation=False)["input_ids"] for r in search.index.records
    ]
    assert sorted(actual) == sorted(expected)
    first, last = search.index.records
    assert first.token_count == 256 and last.token_count <= 256
    assert first.unknown_tokens > 0
    assert first.child_id != last.child_id and last.passage_id == parent.passage_id
    assert first.normalized_end >= last.normalized_start
    assert text[last.source_start : last.source_end].endswith(phrase)
    assert last.text.endswith(phrase)
    assert {h.record for h in search.search(phrase, 10)} == {first, last}
    print(
        "Oversized parent",
        model.budget.tokenize(parent.text).count,
        "tokens, child counts",
        first.token_count,
        last.token_count,
        "unknown tokens",
        first.unknown_tokens,
    )


def test_three_page_pdf_and_identical_text_occurrences(model):
    for data, unique in [(coaching_pdf(), 2), (coaching_pdf(((CALL,), None, (CALL,))), 1)]:
        pages = file_pages(ingest_file(SourceFile(filename="local.pdf", data=data)))
        search = Search.build(pages, model)
        assert search.pages[1].warnings == ("NO_EXTRACTABLE_TEXT_ON_PAGE",)
        assert search.stats.recomputed_vectors == unique
        assert len(search.index.records) == 2
        for r, n in zip(search.index.records, (1, 3), strict=True):
            assert r.source.page_number == n
            assert CALL in pages[n - 1].original[r.source_start : r.source_end]
        v = model.query(CALL)
        assert search.index.compare(v, 1)["top_k_equal"]
        hits = search.index.search(v, 3)
        assert len({h.record.occurrence_id for h in hits}) == 2
        if unique == 1:
            assert hits[0].score == hits[1].score


def test_quote_crossing_children_counts_as_a_miss(model):
    # A separate synthetic label spanning the entire parent cannot fit in either child.
    text = "x " * 270 + "finish"
    pages = file_pages(ingest_file(SourceFile(filename="overflow.txt", data=text.encode())))
    search = Search.build(pages, model)
    target = {
        "filename": "overflow.txt",
        "page_number": 1,
        "file_revision": pages[0].source.file_revision,
        "source_start": 0,
        "source_end": len(text),
    }
    result = evaluate(search, [{"id": "synthetic", "query": "finish", "target": target}])
    assert result["coverage_failures"] == ["synthetic"]
    assert result["queries"] == 1 and result["results"][0]["rank"] is None
    assert result["hit_at_1"] == result["hit_at_3"] == result["mrr"] == 0

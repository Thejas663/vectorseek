"""Model-free BM25 arithmetic, indexing and raw text limits."""

from dataclasses import replace

import pytest

from app.retrieval.lexical import BM25, analyze
from tests.retrieval.reference import exhaustive, records


def test_analyzer():
    assert analyze("Cafe\u0301 STRAẞE 36_24 long-on he's he\u2019s 中文测试 ३६ 👍") == [
        "café",
        "strasse",
        "36",
        "24",
        "long",
        "on",
        "he",
        "s",
        "he",
        "s",
        "中文测试",
        "३६",
    ]
    assert analyze("a\u0338b") == ["a", "b"]
    assert analyze("A, a! A") == ["a", "a", "a"]


def test_hand_check():
    a, b, c = records("bat bat pad", "bat run", "run")
    index = BM25((c, b, a))
    assert index.n == 3 and index.avgdl == 2
    assert index.lengths == {"A": 3, "B": 2, "C": 1}
    assert index.postings["bat"] == {"A": 2, "B": 1}
    result = index.score("bat pad")
    assert result == index.score("pad BAT bat") == BM25((a, b, c)).score("bat pad")
    assert [h.record for h in result.hits] == [a, b]
    assert [h.score for h in result.hits] == pytest.approx(
        [1.38085305957, 0.47000362925], rel=0, abs=1e-11
    )
    terms = result.matches["A"]
    assert [(m.term, m.tf, m.df) for m in terms] == [("bat", 2, 2), ("pad", 1, 1)]
    assert [m.contribution for m in terms] == pytest.approx(
        [0.56657971745, 0.81427334212], rel=0, abs=1e-11
    )


def test_exhaustive_including_zero_rows():
    error = count = 0
    for texts in [
        (),
        ("!?",),
        ("!", "___"),
        ("bat bat pad", "bat run", "run"),
        ("36_24", "36-24", "!!!", "Ó o\u0301 36"),
        ("the", "the the", "the", "the bat"),
    ]:
        rows = records(*texts)
        index = BM25(rows)
        for query in ("bat pad", "bat bat", "36 24 24", "O\u0301", "??", "hidden", "the"):
            expected = exhaustive(rows, query)
            hits = index.search(query, k=100)
            actual = {h.record.occurrence_id: h.score for h in hits}
            assert len(hits) == sum(v > 0 for v in expected)
            for row, score in zip(rows, expected, strict=True):
                error = max(error, abs(actual.get(row.occurrence_id, 0) - score))
                count += 1
    print("Tiny BM25 pairs", count, "max error", error)
    assert error < 1e-12


def test_no_metadata_or_excerpt_and_explicit_empty_reasons():
    a, b = records("ball", "ball")
    index = BM25((b, replace(a, excerpt="Look elsewhere")))
    assert [h.record.occurrence_id for h in index.search("ball", 99)] == ["A", "B"]
    for q in ("elsewhere", "confidential hidden txt page revision", "balls"):
        assert not index.search(q) and "No matching" in index.score(q).reason
    assert not index.search("...") and "No lexical terms" in index.score("...").reason
    with pytest.raises(ValueError):
        BM25((a, a))
    index.postings["ball"]["Z"] = 1
    with pytest.raises(ValueError, match="Unknown"):
        index.search("ball")


def test_input_limits():
    index = BM25(records("ball"))
    for value in ("", " ", "\ufeff ", "\x00invalid", "\ud800", "x" * 4097, False, None):
        with pytest.raises(ValueError):
            index.score(value)
    for k in (True, False, 0, -1, 1.5, None):
        with pytest.raises(ValueError):
            index.search("ball", k)
    assert index.search("\ufeff BALL") == index.search("ball")

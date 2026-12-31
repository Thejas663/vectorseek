"""Independent cutoff, identity and endpoint tests without optional packages."""

import math
from dataclasses import replace
from itertools import permutations

import pytest

from app.retrieval.evidence import Hit
from app.retrieval.fusion import Channels
from tests.retrieval.reference import records


def scored(rows, scores):
    return [Hit(r, s) for r, s in zip(rows, scores, strict=True)]


def test_shuffled_cutoff_and_endpoints():
    rows = records("same", "same", "same")
    lex = scored(rows, [2, 0.5, 0])
    sem = scored(rows, [-0.2, 0.3, 0.8])
    expected = scored((rows[0], rows[2], rows[1]), [0.5, 0.5, 0.375])
    for left in permutations(lex):
        for right in permutations(sem):
            channels = Channels(rows[::-1], left, right)
            assert channels.rank(0) == lex[:2]
            assert channels.rank(1) == sem[::-1]
            assert channels.scores["A"].cosine == -0.2
            assert channels.scores["C"].bm25 == 0
            for k in (1, 2, 3, 12):
                assert channels.rank(0.5, k) == expected[:k]


def test_below_both_cutoffs_wins_and_missing_postings_are_zero():
    rows = records(*(["same"] * 7))
    lex = scored(rows[:4], [10, 9, 8, 7])
    sem = scored(rows, [0, 0, 0, 0.7, 1, 0.9, 0.8])
    channels = Channels(rows, lex, sem)
    assert channels.rank(0) == lex[:3] and channels.rank(1) == sem[4:]
    assert channels.rank(k=1) == [Hit(rows[3], 0.7)]
    assert channels.scores["E"].weighted(0.5) == (0, 0.5)
    assert len(channels.rank(k=100)) == 7


def test_empty_singleton_and_constant_channels():
    empty = Channels((), [], [])
    for a in (0, 0.1, 1):
        assert empty.rank(a) == []
    rows = records("A", "B")
    a, b = rows
    singleton = Channels((a,), [], [Hit(a, -0.1)])
    assert singleton.rank(0) == []
    assert singleton.rank() == [Hit(a, 0)]
    assert singleton.rank(1) == [Hit(a, -0.1)]
    assert all(bounds["constant"] for bounds in singleton.ranges.values())
    sem = scored(rows, [-0.3, -0.3])
    equal = Channels(rows, scored(rows, [3, 3]), sem[::-1])
    assert equal.rank() == scored(rows, [0.5, 0.5])
    assert all(bounds["constant"] for bounds in equal.ranges.values())
    assert Channels(rows, [Hit(b, 2)], sem).rank() == [Hit(b, 0.5), Hit(a, 0)]
    assert Channels(rows, [], sem[::-1]).rank() == scored(rows, [0, 0])


def test_endpoint_and_no_overlap_preserve_raw_near_ties():
    rows = records("a", "b", "c", "d")
    lex = scored(rows, [1e-300, 2e-300, 2e100, 0])
    sem = scored(rows, [0, math.nextafter(0, 1), 1, -1])
    pair = Channels(rows, lex, sem)
    assert pair.rank(0) == [lex[2], lex[1], lex[0]]
    assert pair.rank(1) == [sem[2], sem[1], sem[0]]
    for absent in ([], scored(rows, [0] * 4)):
        zero = Channels(rows, absent, sem)
        assert zero.rank(0) == []
        assert [h.record for h in zero.rank()] == [rows[2], rows[1], rows[0]]
        assert zero.ranges["bm25"]["constant"]


def test_validate_join_before_cutoff():
    rows = records("same", "same")
    a, b = rows
    valid = scored(rows, [0.2, 0.3])
    changed = replace(b, source=replace(b.source, file_revision="changed"))
    for invalid in (
        [*valid, valid[-1]],
        [Hit(replace(a, occurrence_id="unknown"), 0.1)],
        [valid[0], Hit(changed, 0.1)],
        [valid[0], Hit(replace(b, source_start=3), 0.2)],
        *[scored(rows, [1, x]) for x in (math.nan, math.inf, -math.inf)],
    ):
        with pytest.raises(ValueError):
            Channels(rows, invalid, valid)
        with pytest.raises(ValueError):
            Channels(rows, valid, invalid)
    with pytest.raises(ValueError, match="unique"):
        Channels((a, a), [], [])
    with pytest.raises(ValueError, match="Missing"):
        Channels(rows, [], valid[:1])
    with pytest.raises(ValueError, match="negative"):
        Channels(rows, [Hit(a, -0.1)], valid)


def test_invalid_parameters():
    channels = Channels((), [], [])
    for a in (True, False, -0.01, 1.01, math.nan, math.inf, -math.inf, None, "0.5"):
        with pytest.raises(ValueError, match="alpha"):
            channels.rank(a)
    for k in (True, False, 0, -1, 1.5, "1", None):
        with pytest.raises(ValueError, match="positive"):
            channels.rank(k=k)

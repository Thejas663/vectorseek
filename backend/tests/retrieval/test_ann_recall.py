"""The tie policy and synthetic workload are testable with just the development lock."""

import pytest

from examples.ann_recall import EPSILON, Cutoff
from examples.ann_workload import ordered_hash, workload


def test_boundary_credit_cannot_replace_required_neighbors():
    cutoff = Cutoff.from_order([("A", 0.90), ("B", 0.80), ("C", 0.70), ("D", 0.70)], 3)
    assert cutoff.exact == ("A", "B", "C")
    assert cutoff.recall(["A", "B", "D"]) == (2 / 3, 1)
    assert cutoff.recall(["A", "C", "D"]) == (2 / 3, 2 / 3)
    assert cutoff.recall(["A", "B"]) == (2 / 3, 2 / 3)
    assert cutoff.recall(["A", "A", "D", "B"]) == (1 / 3, 2 / 3)
    assert cutoff.recall([]) == (0, 0)


def test_prefix_and_inclusive_epsilon():
    cutoff = Cutoff.from_order([("X", EPSILON), ("Y", 0), ("Z", -EPSILON)], 2)
    assert cutoff.recall(["Y", "Z", "X"]) == (0.5, 1)
    assert Cutoff.from_order([], 1).recall([]) is None
    assert Cutoff.from_order([("only", -0.5)], 9).recall(["only"]) == (1, 1)
    with pytest.raises(ValueError):
        Cutoff.from_order([], True)


def test_workload_is_distinct_stable_and_nested():
    documents, queries = workload(8192, 128)
    assert len(set(documents)) == 8192 and len(set(queries)) == 128
    assert not set(documents).intersection(queries)
    assert workload(256, 16) == (documents[:256], queries[:16])
    assert workload(1024, 128) == (documents[:1024], queries)
    assert ordered_hash(documents) == (
        "ec4a3d304f425cf7c7f820b04124eb5ec3f4cc1c731e38331ea88eb99b961cca"
    )
    assert ordered_hash(queries) == (
        "085581e0f0943b58345a3ee72b49e17464cbb9f1bbed355ebd12433a906de9f6"
    )
    with pytest.raises(ValueError):
        workload(8193, 128)

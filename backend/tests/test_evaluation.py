"""Weight-free inputs, metric arithmetic and tamper detection."""

import copy
from types import SimpleNamespace

import pytest

from evaluation.check_record import recount
from evaluation.fixture import MODES, inputs
from evaluation.metrics import first, key, measure, parity, summary, totals, validate


def test_inputs_and_overlap():
    dev, cricket, engineering = inputs()
    assert [len(s.labels) for s in (dev, cricket, engineering)] == [15, 24, 12]
    assert "viewer\u2019s" in engineering.pages[10].original
    t = cricket.labels[21]["target"]
    assert (
        sum(
            p.source_start <= t["source_start"] and p.source_end >= t["source_end"]
            for p in cricket.pages[10].passages
        )
        == 2
    )


def test_counts_include_miss_and_full_rank_four():
    assert summary([1, 3, None, 4]) == dict(n=4, hit1=1, hit3=2, miss3=2, found=3, mrr=19 / 48)


def span(a, b, **changes):
    return {
        **dict(
            filename="fish.txt", page_number=1, file_revision="abc", source_start=a, source_end=b
        ),
        **changes,
    }


def test_full_containment_and_emoji():
    target = span(1, 3)
    assert "🐟ab"[1:3] == "ab"
    refs = [
        span(0, 2),
        span(0, 3, page_number=2),
        span(0, 3, file_revision="old"),
        span(0, 3, filename="copy.txt"),
        target,
        span(0, 3),
    ]
    assert first(list(enumerate(range(6))), refs, target) == 5
    assert first([[i, 1] for i in range(4)], refs, target) is None
    assert measure([], refs, target, "lexical")["rr"] == 0


def test_tie_permutation_does_not_change_policy():
    result = parity([[0, -0.1], [1, -0.1]], [[1, -0.1], [0, -0.1]], 2, "semantic")
    assert result["moved"] == [1, 2] and result["cutoff"] == {"1": True, "3": False}
    with pytest.raises(ValueError):
        parity([[0, 0.1], [1, 0.1]], [[1, 0.10000001], [0, 0.1]], 2, "semantic")


@pytest.mark.parametrize(
    "order", [[[0, 1]], [[0, float("nan")], [1, 0]], [[0, 0.1], [0, 0.1]], [[1, -0.1], [0, 0.3]]]
)
def test_invalid_rankings(order):
    with pytest.raises(ValueError):
        validate(order, 2, "semantic")


def tiny():
    target = span(1, 3)
    s = SimpleNamespace(
        fingerprint="test",
        labels=[dict(id="X", target=target)],
        pages=[
            SimpleNamespace(
                source=SimpleNamespace(filename="fish.txt", file_revision="abc"),
                passages=[SimpleNamespace(source_start=0, source_end=3)],
            )
        ],
    )
    sources = [span(0, 3)]
    values = {"lexical": [], "semantic": [[0, -0.2]], "hybrid": [[0, 0.0]]}
    rows = [
        dict(
            id="X",
            label=list(key(target)),
            results={m: measure(values[m], sources, target, m) for m in MODES},
        )
    ]
    return s, dict(
        manifest_sha256="test",
        sources=sources,
        queries=rows,
        audit={"ties": []},
        coverage=1,
        **totals(rows),
    )


def test_independent_recount_rejects_edits():
    split, valid = tiny()
    recount(split, valid)
    for change in (
        lambda d: d["queries"].clear(),
        lambda d: d["metrics"]["semantic"].update(mrr=0.1),
        lambda d: d["queries"][0]["label"].pop(),
        lambda d: d["queries"][0]["results"]["semantic"].update(rr=0.2),
    ):
        data = copy.deepcopy(valid)
        change(data)
        with pytest.raises(ValueError):
            recount(split, data)

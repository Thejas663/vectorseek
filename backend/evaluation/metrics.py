"""Ranks count occurrences. Each question contributes at most one hit."""

import math

from .fixture import MODES, require


def key(e):
    return tuple(
        e[k] for k in ("filename", "file_revision", "page_number", "source_start", "source_end")
    )


def source_table(split):
    # Preflight confirms no tokenizer splits on these exact bytes.
    return [
        dict(
            filename=p.source.filename,
            file_revision=p.source.file_revision,
            page_number=p.source.page_number,
            source_start=r.source_start,
            source_end=r.source_end,
        )
        for p in split.pages
        for r in p.passages
    ]


def first(order, sources, target):
    f, r, p, a, b = key(target)
    for position, (idx, _) in enumerate(order, 1):
        name, revision, page, left, right = key(sources[idx])
        if (name, revision, page) == (f, r, p) and left <= a < b <= right:
            return position
    return None


def validate(order, depth, mode):
    require(
        len(order) <= depth and (mode == "lexical" or len(order) == depth),
        "Truncated or oversized ranking",
    )
    seen = set()
    previous = math.inf
    for idx, score in order:
        require(
            type(idx) is int and 0 <= idx < depth and idx not in seen,
            "Unknown or duplicate reference",
        )
        require(
            type(score) in (int, float) and math.isfinite(score) and score <= previous,
            "Invalid score order",
        )
        require(
            {"lexical": score > 0, "semantic": abs(score) <= 1.00001, "hybrid": 0 <= score <= 1}[
                mode
            ],
            "Invalid score units",
        )
        seen.add(idx)
        previous = score


def parity(expected, actual, depth, mode):
    """Score tolerances never authorize a rank change. Only exact tie blocks may move."""
    for order in (expected, actual):
        validate(order, depth, mode)
    a, b = dict(expected), dict(actual)
    require(a.keys() == b.keys(), "Different occurrence sets")
    errors = [abs(a[i] - b[i]) for i in a]
    require(
        max(errors, default=0) <= (1e-9 if mode == "lexical" else 1e-5), "Numerical discrepancy"
    )
    moved = []
    for pos, ((i, _), (j, _)) in enumerate(zip(expected, actual, strict=True), 1):
        if i != j:
            require(a[i] == a[j] and b[i] == b[j], "Order changed outside a verified tie")
            moved.append(pos)
    return dict(
        max_error=max(errors, default=0),
        moved=moved,
        cutoff={str(k): set(list(a)[:k]) != set(list(b)[:k]) for k in (1, 3)},
    )


def measure(order, sources, target, mode):
    validate(order, len(sources), mode)
    rank = first(order, sources, target)
    return dict(
        order=order,
        count=len(order),
        rank=rank,
        rr=1 / rank if rank else 0,
        hit1=rank == 1,
        hit3=rank in (1, 2, 3),
    )


def summary(ranks):
    n = len(ranks)
    hits = sum(r in (1, 2, 3) for r in ranks)
    return dict(
        n=n,
        hit1=ranks.count(1),
        hit3=hits,
        miss3=n - hits,
        found=n - ranks.count(None),
        mrr=math.fsum(1 / r for r in ranks if r) / n,
    )


def totals(rows):
    metrics = {}
    pairs = {}
    for m in MODES:
        values = [q["results"][m] for q in rows]
        metrics[m] = dict(
            **summary([v["rank"] for v in values]), empty=sum(v["count"] == 0 for v in values)
        )
        if m == "hybrid":
            continue
        groups = {"both": [], "gained": [], "lost": [], "neither": []}
        for q in rows:
            left, right = q["results"]["hybrid"]["hit3"], q["results"][m]["hit3"]
            name = ("both" if right else "gained") if left else ("lost" if right else "neither")
            groups[name].append(q["id"])
        require(sum(map(len, groups.values())) == len(rows), "Pair counts disagree")
        pairs[m] = groups
    return dict(metrics=metrics, pairs=pairs)

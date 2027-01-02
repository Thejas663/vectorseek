"""Independent offline recount. No ranking, report or metric helpers and no ML imports."""

import json
import math
import re
from fractions import Fraction

from examples.search_corpus import FIXTURE_SHA256

from .fixture import BASE, HERE, MODEL, MODES, SETTINGS, SHA, digest, inputs, require


def recount(split, data):
    expected = [
        (p.source.filename, p.source.file_revision, 1, r.source_start, r.source_end)
        for p in split.pages
        for r in p.passages
    ]
    fields = ("filename", "file_revision", "page_number", "source_start", "source_end")
    require(
        data["manifest_sha256"] == split.fingerprint
        and [tuple(s[k] for k in fields) for s in data["sources"]] == expected,
        "Invalid evidence manifest",
    )
    rows = data["queries"]
    n = len(split.labels)
    require(n == len(rows) == data["coverage"], "Incomplete coverage")
    ranks = {m: [] for m in MODES}
    ties = []
    for query, row in zip(split.labels, rows, strict=True):
        t = query["target"]
        require(
            row["id"] == query["id"] and row["label"] == [t[k] for k in fields], "Altered label"
        )
        eligible = {
            i
            for i, (f, sha, p, a, b) in enumerate(expected)
            if f == t["filename"]
            and sha == t["file_revision"]
            and p == t["page_number"]
            and a <= t["source_start"]
            and b >= t["source_end"]
        }
        require(eligible and set(row["results"]) == set(MODES), "Missing label or method")
        for m in MODES:
            evidence = row["results"][m]
            order = evidence["order"]
            ids = [i for i, _ in order]
            scores = [s for _, s in order]
            require(
                len(ids) == len(set(ids)) == evidence["count"]
                and all(type(i) is int and 0 <= i < len(expected) for i in ids),
                "Invalid count or reference",
            )
            require(m == "lexical" or len(ids) == len(expected), "Truncated ranking")
            require(
                sorted(scores, reverse=True) == scores
                and all(
                    math.isfinite(s)
                    and (
                        s > 0
                        if m == "lexical"
                        else -1.00001 <= s <= 1.00001
                        if m == "semantic"
                        else 0 <= s <= 1
                    )
                    for s in scores
                ),
                "Invalid scores",
            )
            if len(scores) != len(set(scores)):
                ties.append([row["id"], m])
            r = min((ids.index(i) + 1 for i in eligible.intersection(ids)), default=None)
            require(
                evidence
                == dict(
                    order=order,
                    rank=r,
                    rr=1 / r if r else 0,
                    hit1=r == 1,
                    hit3=bool(r and r <= 3),
                    count=len(ids),
                ),
                "Invalid query metric",
            )
            ranks[m].append(r)
        lex, sem, mix = (dict(row["results"][m]["order"]) for m in MODES)
        peak = max(lex.values(), default=0)
        a, b = min(sem.values()), max(sem.values())
        for i, v in sem.items():
            score = (lex.get(i, 0) / peak if peak else 0) / 2 + (
                (v - a) / (b - a) if b > a else 0
            ) / 2
            require(abs(mix[i] - score) < 1e-12, "Corrupt blend")
    require(ties == data["audit"]["ties"], "Tie mismatch")
    require(
        set(data["metrics"]) == set(MODES) and set(data["pairs"]) == {"semantic", "lexical"},
        "Incomplete statistics",
    )
    for m, values in ranks.items():
        h3 = sum(x is not None and x <= 3 for x in values)
        rr = sum(Fraction(1, x) for x in values if x) / n
        metrics = data["metrics"][m]
        require(abs(metrics["mrr"] - float(rr)) < 1e-15, "Incorrect MRR")
        require(
            metrics
            == dict(
                n=n,
                hit1=values.count(1),
                hit3=h3,
                miss3=n - h3,
                mrr=metrics["mrr"],
                found=sum(x is not None for x in values),
                empty=sum(not q["results"][m]["order"] for q in rows),
            ),
            "Incorrect totals",
        )
        if m != "hybrid":
            for group, mask in [
                ("both", (True, True)),
                ("neither", (False, False)),
                ("gained", (True, False)),
                ("lost", (False, True)),
            ]:
                ids = [
                    row["id"]
                    for row, left, right in zip(rows, ranks["hybrid"], values, strict=True)
                    if (left in (1, 2, 3), right in (1, 2, 3)) == mask
                ]
                require(data["pairs"][m][group] == ids, "Incorrect paired comparison")


def check(report):
    meta = report["provenance"]
    require(
        report["schema"] == "vectorseek.quality.v1"
        and re.fullmatch("[0-9a-f]{40}", meta["freeze"])
        and meta["baseline"] == BASE
        and meta["fixture"] == SHA
        and meta["development"] == FIXTURE_SHA256
        and meta["settings"] == SETTINGS
        and meta["model_revision"] == MODEL,
        "Invalid provenance",
    )
    splits = inputs()
    require(
        list(report["splits"]) == [s.name for s in splits]
        and set(report["probes"]) == {"cricket", "engineering"},
        "Wrong collections",
    )
    for s in splits:
        recount(s, report["splits"][s.name])
        if s.name != "development":
            probe = report["probes"][s.name]
            require(set(probe) == set(MODES), "Incomplete probe")
            for m, order in probe.items():
                require(
                    len(order) <= 3
                    and (m == "lexical" or len(order) == 3)
                    and all(0 <= i < s.depth and math.isfinite(v) for i, v in order),
                    "Invalid diagnostic",
                )


def stored():
    raw = (HERE / "quality-v1.json").read_bytes()
    require(
        digest(raw) == (HERE / "quality-v1.sha256").read_text().strip(),
        "Stored evidence checksum mismatch",
    )
    report = json.loads(raw)
    check(report)
    return report


if __name__ == "__main__":
    stored()
    print("Verified source manifests, all 51 IDs, labels, rankings, blend, metrics and pairs.")

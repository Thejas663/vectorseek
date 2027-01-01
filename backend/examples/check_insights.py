"""Independent checks over real API responses and the immutable production matrix."""

import json
import math
import os
import re
import resource
import subprocess
import sys
import unicodedata
from collections import Counter
from pathlib import Path
from statistics import median
from tempfile import TemporaryDirectory
from time import perf_counter

import numpy as np
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import create_app
from app.retrieval.projection import CAP, fit, sample
from app.workspace.contracts import MapPoint, Projection
from examples.search_corpus import EXAMPLES, NOTES, cricket_pages, questions
from examples.workspace_http import V1

WEIGHTS = (0, 0.25, 0.4, 0.45, 0.5, 0.75, 1)
Q4 = "03-facing-yorkers.txt"
OTHER = "11-running-between-wickets.txt"


def memory():
    return int(subprocess.check_output(["ps", "-o", "rss=", "-p", str(os.getpid())])) / 1024


def elapsed(start):
    return (perf_counter() - start) * 1000


def stress():
    rng = np.random.default_rng(809)
    rows = rng.standard_normal((8192, 384), dtype=np.float32)
    rows /= np.linalg.norm(rows, axis=1, keepdims=True)
    rows.flags.writeable = False
    before = memory()
    start = perf_counter()
    geometry = fit(rows)
    duration = elapsed(start)
    after = memory()
    times = []
    for i in range(100):
        start = perf_counter()
        geometry.transform(rows[i : i + 1])
        times.append(elapsed(start))
    keys = [f"occ_{i:064x}" for i in range(len(rows))]
    pinned = {keys[0], *keys[-60:]}
    shown = sample(keys, pinned)
    assert len(shown) == CAP and pinned <= shown
    similarity = rows @ rows[0]
    order = np.argsort(-similarity, kind="stable")
    rank = np.empty_like(order)
    rank[order] = np.arange(1, len(rows) + 1)
    points = [
        MapPoint(
            occurrence_id=key,
            document_id="d" * 32,
            version=1,
            title="synthetic",
            page_number=1,
            source_start=i,
            xy=geometry.positions[i].tolist(),
            semantic_rank=int(rank[i]),
            cosine=float(similarity[i]),
        )
        for i, key in enumerate(keys)
        if key in shown
    ]
    points.sort(key=lambda p: p.semantic_rank)
    wire = Projection(
        snapshot_id="s" * 32,
        collection_revision=1,
        model_revision="m" * 40,
        count=len(rows),
        displayed=CAP,
        sampled=True,
        variance=geometry.shares.tolist(),
        retained=float(geometry.shares.sum()),
        query_xy=geometry.positions[0].tolist(),
        points=points,
        timing_ms={},
    )
    peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    print(
        json.dumps(
            dict(
                synthetic_rows=len(rows),
                input_bytes=rows.nbytes,
                fit_ms=duration,
                transform_median_ms=median(times),
                trials=len(times),
                rss_mib=[before, after],
                process_peak_mib=peak / (1024**2 if sys.platform == "darwin" else 1024),
                example_bytes=len(wire.model_dump_json().encode()),
                sample=len(points),
            )
        )
    )


def reference_geometry(rows, query, geometry, keys):
    """Thin SVD and pairwise diagnostics restricted to the tiny development corpus."""
    assert rows.shape == (15, 384)
    x = rows.astype(float)
    centered = x - x.mean(0)
    _, s, vt = np.linalg.svd(centered, full_matrices=False)
    directions = vt[:2].T.copy()
    directions *= np.sign((directions * geometry.axes).sum(0))
    shares = s[:2] ** 2 / (s @ s)
    positions = centered @ directions
    delta = positions[:, None] - positions[None, :]
    distances = np.linalg.norm(delta, axis=2)
    xy = geometry.positions
    errors = {
        "orthogonality": np.max(abs(geometry.axes.T @ geometry.axes - np.eye(2))),
        "shares": np.max(abs(shares - geometry.shares)),
        "centering": np.max(abs(xy.mean(0))),
        "coordinates": np.max(abs(positions - xy)),
        "distances": np.max(abs(distances - np.linalg.norm(xy[:, None] - xy[None, :], axis=2))),
        "query": np.max(abs((query[0] - x.mean(0)) @ directions - geometry.transform(query))),
    }
    assert max(errors.values()) < 1e-10, errors
    unit = x / np.linalg.norm(x, axis=1, keepdims=True)
    full = -(unit @ unit.T)

    def neighbors(i, cost):
        return sorted((j for j in range(15) if i != j), key=lambda j: (cost[i, j], keys[j]))

    pairs = [(neighbors(i, full), neighbors(i, distances)) for i in range(15)]
    same = sum(a[0] == b[0] for a, b in pairs)
    overlap = sum(len(set(a[:3]) & set(b[:3])) for a, b in pairs)
    assert (same, overlap) == (1, 25)
    return dict(
        shares=shares.tolist(),
        total=float(sum(shares)),
        same_top1=same,
        shared_top3=overlap,
        errors=errors,
    )


def words(s):
    # Separate analyzer using Unicode character predicates instead of the posting index.
    folded = unicodedata.normalize("NFC", s).casefold()
    return "".join(c if c.isalnum() else " " for c in folded).split()


def independently_score(records, query):
    counts = [Counter(words(r.text)) for r in records]
    n = len(counts)
    average = sum(c.total() for c in counts) / n
    values = []
    for counts_here in counts:
        parts = {}
        for term in set(words(query)).intersection(counts_here):
            tf = counts_here[term]
            df = sum(term in c for c in counts)
            idf = math.log((n + 1) / (df + 0.5))
            contribution = (
                idf * tf * 2.2 / (tf + 1.2 * (0.25 + 0.75 * counts_here.total() / average))
            )
            parts[term] = (tf, df, idf, contribution)
        values.append((math.fsum(p[-1] for p in parts.values()), parts))
    return values


def key(hit):
    return hit["evidence"]["occurrence_id"]


def verify_order(rows, keys, bm, cos, a):
    """Rebuild each order before comparing rank numbers, including raw endpoints."""
    cosine = dict(zip(keys, cos, strict=True))
    lexical = dict(zip(keys, bm, strict=True))
    low, high = min(cos), max(cos)

    def order(scores):
        return sorted(scores, key=lambda k: (-scores[k], k))

    keyword = order({k: v for k, v in lexical.items() if v > 0})
    meaning = order(cosine)
    blended = keyword if a == 0 else meaning
    if 0 < a < 1 and keyword:
        blended = order(
            {k: (1 - a) * lexical[k] / max(bm) + a * (cosine[k] - low) / (high - low) for k in keys}
        )
    for name, expected in dict(lexical=keyword, semantic=meaning, hybrid=blended).items():
        assert [(key(h), h["rank"]) for h in rows[name]] == list(
            zip(expected, range(1, len(expected) + 1), strict=True)
        )


def body(api, path, **params):
    reply = api.post(V1 + path, json=params)
    assert reply.status_code == 200, (reply.status_code, reply.text[:180])
    assert reply.headers["cache-control"] == "no-store"
    return reply


def run(api):
    for name in NOTES:
        r = api.post(
            V1 + "documents/file",
            files={"file": (name, (EXAMPLES / "cricket" / name).read_bytes())},
        )
        assert r.status_code == 201
    queries = questions(cricket_pages())
    q4 = queries[3]["query"]
    params = dict(query=q4, mode="compare", top_k=10, alpha=0.5, save_history=False)
    lean = body(api, "search", **params, explain=False)
    rich = body(api, "search", **params, explain=True)
    result = rich.json()
    state = api.app.state.worker.workspace
    snapshot = state.snapshot
    assert snapshot.geometry is None and not snapshot.matrix.flags.writeable
    keys = [r.occurrence_id for r in snapshot.records]
    ref = dict(
        snapshot_id=result["snapshot_id"],
        collection_revision=result["collection_revision"],
        occurrence_id=key(result["rankings"]["semantic"][0]),
    )
    rss0 = memory()
    before = state.status().runtime
    start = perf_counter()
    projected = body(api, "workspace/projection", query=q4, **ref)
    duration = elapsed(start)
    rss1 = memory()
    data = projected.json()
    assert data["count"] == data["displayed"] == 15
    assert not re.search("excerpt|file_revision|embedding|source_end", projected.text)
    other = body(api, "workspace/projection", query=queries[10]["query"], **ref).json()

    def positions(d):
        return {p["occurrence_id"]: p["xy"] for p in d["points"]}

    assert positions(data) == positions(other) and data["query_xy"] != other["query_xy"]
    assert body(api, "search", **params, explain=True).json()["rankings"] == result["rankings"]
    after = state.status().runtime
    assert after.projection_builds == 1 and after.query_calls - before.query_calls == 3
    assert after.vector_builds == after.exact_builds == 1
    report = dict(
        map_bytes=len(projected.content),
        lean_bytes=len(lean.content),
        enriched_bytes=len(rich.content),
        server_rss_mib=[rss0, rss1],
        map_http_ms=duration,
        first=data["timing_ms"],
        second=other["timing_ms"],
        before=before.model_dump(),
        after=after.model_dump(),
        sweep={},
    )
    x = snapshot.matrix.astype(float)
    totals = Counter()
    errors = Counter()

    def check(name, a, b, tol=1e-9):
        errors[name] = max(errors[name], abs(float(a) - float(b)))
        assert abs(a - b) <= tol, (name, a, b)

    for item in queries:
        query = item["query"]
        vector = state.encoder.query(query)
        v = vector[0].astype(float)
        cos = (x @ v) / (np.linalg.norm(x, axis=1) * np.linalg.norm(v))
        terms = independently_score(snapshot.records, query)
        bm = [a for a, _ in terms]
        if query == q4:
            report["pca"] = reference_geometry(snapshot.matrix, vector, snapshot.geometry, keys)
            for p in data["points"]:
                i = keys.index(p["occurrence_id"])
                np.testing.assert_allclose(p["xy"], snapshot.geometry.positions[i], atol=1e-12)
                check("map_cosine", p["cosine"], cos[i], 1e-5)
        for a in WEIGHTS:
            args = dict(query=query, mode="compare", alpha=a, explain=True)
            full = body(api, "search", top_k=15, **args).json()
            top = body(api, "search", top_k=3, **args).json()
            rows = full["rankings"]
            verify_order(rows, keys, bm, cos, a)
            for name, hits in rows.items():
                assert hits[:3] == top["rankings"][name]
                if a == 0.5:
                    totals[name] += len(hits)
            if a == 0.5:
                plain = body(api, "search", top_k=15, **{**args, "explain": False}).json()
                for name, hits in rows.items():
                    assert [{**h, "explanation": None} for h in hits] == plain["rankings"][name]
            lo, hi = float(cos.min()), float(cos.max())
            check("peak", full["normalization"]["bm25"]["max"], max(bm))
            check("minimum", full["normalization"]["cosine"]["min"], lo, 1e-5)
            check("maximum", full["normalization"]["cosine"]["max"], hi, 1e-5)
            raw = {key(h): h["score"] for h in rows["semantic"]}
            assert set(raw) == set(keys)
            ranks = {name: {key(h): h["rank"] for h in hits} for name, hits in rows.items()}
            for hits in rows.values():
                for h in hits:
                    oid = key(h)
                    i = keys.index(oid)
                    e = h["explanation"]
                    for name, lookup in ranks.items():
                        assert e[name + "_rank"] == lookup.get(oid)
                    check("cosine", e["cosine"], cos[i], 1e-5)
                    check("bm25", e["bm25"], bm[i])
                    assert len(e["matches"]) == len(terms[i][1])
                    for t in e["matches"]:
                        for label, value in zip(
                            ("tf", "df", "idf", "contribution"), terms[i][1][t["term"]], strict=True
                        ):
                            check(label, t[label], value)
                    b = bm[i] / max(bm) if max(bm) else 0
                    low, high = min(raw.values()), max(raw.values())
                    s = (raw[oid] - low) / (high - low) if high > low else 0
                    check("scaled_cosine", s, (cos[i] - lo) / (hi - lo) if hi > lo else 0, 1e-5)
                    check("keyword", e["lexical_normalized"], b)
                    check("meaning", e["semantic_normalized"], s)
                    check("keyword_part", e["lexical_weighted"], (1 - a) * b)
                    check("meaning_part", e["semantic_weighted"], a * s)
                    check("sum", e["sum"], (1 - a) * b + a * s)
                    check(
                        "headline",
                        h["score"],
                        dict(cosine=raw[oid], bm25=bm[i], hybrid=(1 - a) * b + a * s)[
                            h["score_type"]
                        ],
                    )
            if query == queries[10]["query"] and a == 0.5:
                ranks11 = [
                    next(
                        h["rank"]
                        for h in rows[method]
                        if h["evidence"]["filename"] == "09-wicketkeeping.txt"
                    )
                    for method in ("lexical", "semantic", "hybrid")
                ]
                assert ranks11 == [5, 12, 9]
                report["wicketkeeping"] = ranks11
            if query == q4:
                leaders = rows["hybrid"]

                def target(filename, start, leaders=leaders):
                    return next(
                        h
                        for h in leaders
                        if h["evidence"]["filename"] == filename
                        and h["evidence"]["source_start"] == start
                    )

                facing, running = target(Q4, 0), target(OTHER, 383)
                assert leaders[0] == (running if a <= 0.4 else facing)
                report["sweep"][str(a)] = [
                    running["score"],
                    facing["score"],
                    leaders[0]["score_type"],
                ]
                if a == 0.5:
                    report["yorker"] = facing["explanation"]
    assert totals == dict(lexical=221, semantic=225, hybrid=225)
    assert state.status().history == 0 and state.runtime.projection_builds == 1
    report.update(totals=totals, maximum_errors=errors)
    print(json.dumps(report))


if __name__ == "__main__":
    if "--stress" in sys.argv:
        stress()
    else:
        with TemporaryDirectory() as directory:
            config = Settings(
                _env_file=None,
                workspace_enabled=True,
                workspace_db=Path(directory) / "scratch.sqlite3",
            )
            with TestClient(create_app(config)) as client:
                run(client)

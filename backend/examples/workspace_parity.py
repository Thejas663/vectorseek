"""Benchmark HTTP, then compare every returned span against the CLI engine offline."""

import json
import subprocess
from collections import defaultdict
from statistics import median, quantiles
from time import perf_counter

from .search_corpus import EXAMPLES, NOTES, cricket_pages, questions
from .workspace_http import ROOT, elapsed, server


def measure(api, labels):
    rss = {"before_model": api.rss_mib()}
    start = perf_counter()
    cold = api.search(labels[0]["query"])
    first = elapsed(start)
    before = api.runtime()
    assert cold["index"] == "exact" and cold["requested"] == 3
    assert before["exact_builds"] == before["vector_builds"] == before["snapshot_builds"] == 1
    samples = defaultdict(list)
    for iteration in range(6):
        for q in labels:
            start = perf_counter()
            response = api.search(q["query"])
            total = elapsed(start)
            assert response["collection_revision"] == 12 and response["returned"]["semantic"] == 3
            if iteration:
                samples["http"].append(total)
                for stage, value in response["timing_ms"].items():
                    samples[stage].append(value)
    after = api.runtime()
    rss["warm_exact"] = api.rss_mib()
    assert after == {**before, "query_calls": before["query_calls"] + 90}
    for _ in range(75):
        start = perf_counter()
        api.call("GET", "health")
        samples["health_http"].append(elapsed(start))
    stats = {
        name: dict(
            n=len(values),
            median=median(values),
            p95=quantiles(values, n=100, method="inclusive")[94],
        )
        for name, values in samples.items()
    }
    return dict(
        cold_ms={"http": first, **cold["timing_ms"]},
        warm_ms=stats,
        before=before,
        after=after,
        rss_mib=rss,
    )


def key(e):
    return (e["filename"], e["file_revision"], e["page_number"], e["source_start"], e["source_end"])


def rank(hits, target):
    name, revision, page, start, end = key(target)
    for hit in hits:
        f, r, p, a, b = key(hit["evidence"])
        if (f, r, p) == (name, revision, page) and a <= start < end <= b:
            return hit["rank"]
    return None


def compare(pages, labels, rankings, reference):
    from app.retrieval.comparison import CompareSearch
    from app.retrieval.encoder import MiniLM
    from app.retrieval.index import TOLERANCE, Search

    from .compare_search import _metrics

    engine = CompareSearch(Search.build(pages, MiniLM()))
    deltas = []
    differences = {}
    ranks = defaultdict(list)
    for q, groups, expected in zip(labels, rankings, reference["results"], strict=True):
        assert expected["id"] == q["id"]
        full = engine.score(q["query"], verify=True).rankings(k=15)
        for mode, hits in groups.items():
            actual = rank(hits, q["target"])
            ranks[mode].append(actual)
            assert actual == expected[mode], (q["id"], mode, actual, expected[mode])
            cli = {}
            for hit in full[mode]:
                record = hit.record
                source = record.source
                cli[
                    source.filename,
                    source.file_revision,
                    source.page_number,
                    record.source_start,
                    record.source_end,
                ] = hit
            keys = [key(h["evidence"]) for h in hits]
            assert len(cli) == len(keys) and set(keys) == set(cli)
            if list(cli) != keys:
                differences.setdefault(q["id"], []).append(mode)
            for i, h in enumerate(hits):
                match = cli[key(h["evidence"])]
                assert match.record.excerpt == h["evidence"]["excerpt"]
                assert abs(full[mode][i].score - h["score"]) <= TOLERANCE
                deltas.append(abs(match.score - h["score"]))
    assert max(deltas) <= TOLERANCE
    return dict(
        metrics={m: _metrics(rs) for m, rs in ranks.items()},
        target_ranks=ranks,
        spans=len(deltas),
        max_score_delta=max(deltas),
        order_differences=differences,
    )


def parity(path):
    pages = cricket_pages()
    labels = questions(pages)
    rankings = []
    neighbors = {}
    with server(path) as (api, startup):
        for name in NOTES:
            data = (EXAMPLES / "cricket" / name).read_bytes()
            api.call("POST", "documents/file", 201, files={"file": (name, data, "text/plain")})
        status = api.status()
        assert (status["documents"], status["occurrences"], status["indexed_revision"]) == (
            12,
            15,
            None,
        )
        stats = measure(api, labels)
        for q in labels:
            result = api.search(q["query"], mode="compare", top_k=15, explain=True)
            graph = api.search(q["query"], index="hnsw")
            assert result["collection_revision"] == graph["collection_revision"] == 12
            groups = result["rankings"]
            rankings.append(groups)
            exact = {key(h["evidence"]) for h in groups["semantic"][:3]}
            ann = {key(h["evidence"]) for h in graph["rankings"]["semantic"]}
            neighbors[q["id"]] = len(exact & ann)
            if q["id"] == "Q04":
                sample = api.search(q["query"], explain=True)
                hit = sample["rankings"]["semantic"][0]
                api.citation(hit)
                assert hit["evidence"] == groups["semantic"][0]["evidence"]
        assert api.status()["history"] == 0
        runtime = api.runtime()
        stats["rss_mib"]["both_indexes"] = api.rss_mib()
        assert runtime["graph_builds"] == runtime["vector_builds"] == 1

    # Stop the server before loading another encoder. No workspace data goes to the CLI.
    cli = json.loads(
        subprocess.check_output(
            [ROOT / "scripts/demo-search.sh", "--evaluate", "--compare", "--json"]
        )
    )["evaluation"]
    comparison = compare(pages, labels, rankings, cli)
    return dict(
        startup_ms=startup, **stats, **comparison, hnsw_at_3=neighbors, q04=hit, runtime=runtime
    )

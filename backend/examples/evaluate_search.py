"""Measure frozen evidence labels separately from the numerical reference."""

from dataclasses import asdict
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter

import numpy as np

from app.ingestion.files import SourceFile, ingest_file
from app.retrieval.encoder import MiniLM
from app.retrieval.evidence import Page, file_pages
from app.retrieval.index import TOLERANCE, Search
from app.retrieval.weights import BACKEND

from .search_corpus import qualifies


def evaluate(search: Search, labels: list[dict]) -> dict:
    records = search.index.records
    parents = {p.passage_id for page in search.pages for p in page.passages}
    if parents != {r.passage_id for r in records} or search.index.flat.ntotal != len(records):
        raise ValueError("The index lost a source passage.")
    coverage = {q["id"]: any(qualifies(r, q["target"]) for r in records) for q in labels}
    results = []
    checks = []
    for q in labels:
        query = search.encoder.query(q["query"])
        hits = search.index.search(query, len(records))
        parity = search.index.compare(query, 3)
        checks.append(parity)
        target = q["target"]
        rank = next((i for i, h in enumerate(hits, 1) if qualifies(h.record, target)), None)
        best = hits[0]
        results.append(
            {
                "id": q["id"],
                "covered": coverage[q["id"]],
                "rank": rank,
                "target": target["filename"],
                "top_filename": best.record.source.filename,
                "top_span": [best.record.source_start, best.record.source_end],
                "top_score": best.score,
                "target_score": hits[rank - 1].score if rank else None,
                "cutoff_differences": parity["cutoff_differences"],
            }
        )
    n = len(results)
    reciprocal = sum(1 / r["rank"] for r in results if r["rank"])
    return {
        "queries": n,
        "indexed_records": len(records),
        "covered": sum(coverage.values()),
        "coverage_failures": [key for key, value in coverage.items() if not value],
        "hit_at_1": sum(r["rank"] == 1 for r in results),
        "hit_at_3": sum(r["rank"] in (1, 2, 3) for r in results),
        "misses_at_3": [r["id"] for r in results if r["rank"] not in (1, 2, 3)],
        "reciprocal_rank_sum": reciprocal,
        "mrr": reciprocal / n,
        "parity": {
            "tolerance": TOLERANCE,
            "scores": sum(c["rows"] for c in checks),
            "max_abs_error": max(c["max_abs_error"] for c in checks),
            "equal_top_3": sum(c["top_k_equal"] for c in checks),
        },
        "results": results,
    }


def _summary(times: list[float]) -> dict:
    return {
        "samples": len(times),
        "median_ms": float(np.median(times)),
        "p95_ms": float(np.percentile(times, 95)),
    }


def benchmark(pages: tuple[Page, ...], encoder: MiniLM, labels: list[dict]) -> dict:
    """Isolate the public cache experiment from ordinary CLI searches."""
    root = BACKEND / "embeddings"
    root.mkdir(exist_ok=True)
    with TemporaryDirectory(dir=root) as temp:
        cache = Path(temp) / "benchmark.vectors"
        cold = Search.build(pages, encoder, cache=cache)
        warm = Search.build(pages, encoder, cache=cache)
        if not np.array_equal(cold.index.rows, warm.index.rows):
            raise ValueError("Reloaded rows differ from the cold index.")
        query_times, search_times = [], []
        warm.search(labels[0]["query"])
        for _ in range(5):
            for q in labels:
                start = perf_counter()
                vector = encoder.query(q["query"])
                middle = perf_counter()
                warm.index.search(vector, 3)
                end = perf_counter()
                query_times.append((middle - start) * 1000)
                search_times.append((end - middle) * 1000)

        # One public note is edited only in memory, after the timed queries.
        original = pages[2]
        changed = file_pages(
            ingest_file(
                SourceFile(
                    filename=original.source.filename,
                    data=(original.original + "\nPractice again.").encode(),
                )
            )
        )
        edited = Search.build(pages[:2] + changed + pages[3:], encoder, cache=cache)
        previous = encoder.batch_size
        try:
            encoder.batch_size = 4
            config = Search.build(pages[:2] + changed + pages[3:], encoder, cache=cache)
        finally:
            encoder.batch_size = previous
        return {
            "cold": asdict(cold.stats),
            "warm": asdict(warm.stats),
            "edited": asdict(edited.stats),
            "batch_size_4": asdict(config.stats),
            "query_encoding": _summary(query_times),
            "index_search": _summary(search_times),
        }

"""Frozen native top-ten experiment. No application full-sort timings enter the ratios."""

import hashlib
from dataclasses import dataclass
from random import Random
from time import perf_counter_ns

import faiss
import numpy as np

from app.retrieval.encoder import DIMENSION, MiniLM
from app.retrieval.evidence import Record
from app.retrieval.hnsw import GraphConfig, HNSWIndex, map_neighbors
from app.retrieval.vectors import validate

from .ann_reference import Oracle
from .ann_workload import SEED

K = 10
PASSES = 5
GRAPHS = {"A": (8, 64), "B": (16, 128), "C": (32, 128)}
BREADTHS = (16, 32, 64, 128)
REPRESENTATIVE = "B64"
MIN_RECALL = 0.95


@dataclass(frozen=True)
class Setting:
    native: faiss.Index
    graph: HNSWIndex | None = None
    ef: int | None = None

    def activate(self) -> None:
        if self.graph is not None:
            if self.graph.configure(K, self.ef) != self.ef:
                raise ValueError("Unexpected search breadth.")
        elif (
            self.native.d != DIMENSION
            or self.native.metric_type != faiss.METRIC_INNER_PRODUCT
            or faiss.omp_get_max_threads() != 1
        ):
            raise ValueError("Unexpected flat index configuration.")


def _cost(index: faiss.Index, elapsed_ms: float) -> dict:
    serialized = faiss.serialize_index(index)
    return {
        "build_ms": elapsed_ms,
        "serialized_bytes": serialized.nbytes,
        "sha256": hashlib.sha256(serialized).hexdigest(),
    }


def _build(records, rows, full):
    validate(rows, len(records))
    faiss.omp_set_num_threads(1)
    start = perf_counter_ns()
    flat = faiss.IndexFlatIP(DIMENSION)
    flat.add(rows)
    elapsed = (perf_counter_ns() - start) / 1e6
    if flat.ntotal != len(records):
        raise ValueError("Flat index lost rows.")
    costs = {"flat": _cost(flat, elapsed)}
    settings = {"flat": Setting(flat)}
    for name in GRAPHS if full else ["B"]:
        graph = HNSWIndex(records, rows, GraphConfig(*GRAPHS[name]))
        costs[name] = {
            **_cost(graph.native, graph.build_ms),
            "m": graph.config.m,
            "ef_construction": graph.config.ef_construction,
        }
        for ef in BREADTHS if full else (64,):
            settings[f"{name}{ef}"] = Setting(graph.native, graph, ef)
    return settings, costs


def _schedule(names, count):
    """Fix the same query order for every setting in each independently shuffled pass."""
    rng = Random(SEED)
    for iteration in range(PASSES + 1):
        configs, queries = list(names), list(range(count))
        rng.shuffle(configs)
        rng.shuffle(queries)
        yield iteration, configs, queries


def _latency(nanoseconds: list[int]) -> dict:
    median, p95 = np.percentile(nanoseconds, [50, 95])
    return {
        "samples": len(nanoseconds),
        "median_us": float(median / 1000),
        "p95_us": float(p95 / 1000),
    }


def _timings(settings, records, queries, oracle, *, texts=None, encoder=None):
    """One native call per text or vector. Verify every sample after stopping its timer."""
    times = {name: ([], [], []) for name in settings}
    checked = {name: {"scores": 0, "max_abs_error": 0, "underfilled": 0} for name in settings}
    for iteration, names, order in _schedule(settings, len(queries)):
        for name in names:
            setting = settings[name]
            setting.activate()
            native = setting.native
            lookup, mapping, total = times[name]
            results = []
            for i in order:
                if encoder is None:
                    vector = queries[i]
                    start = ready = perf_counter_ns()
                else:
                    start = perf_counter_ns()
                    vector = encoder.query(texts[i])
                    validate(vector, 1)
                    ready = perf_counter_ns()
                raw = native.search(vector, K)
                found = perf_counter_ns()
                result = map_neighbors(records, raw, K, setting.ef)
                end = perf_counter_ns()
                if iteration:
                    lookup.append(found - ready)
                    mapping.append(end - found)
                    total.append(end - start)
                results.append((i, result))
            stats = checked[name]
            for i, result in results:
                stats["scores"] += len(result.hits)
                stats["max_abs_error"] = max(stats["max_abs_error"], oracle.verify(i, result))
                stats["underfilled"] += int(result.warning is not None)
    return {
        name: {
            "lookup": _latency(lookup),
            "mapping": _latency(mapping),
            "total": _latency(total),
            "verified_including_warmup": checked[name],
        }
        for name, (lookup, mapping, total) in times.items()
    }


def _neighbors(setting, records, queries):
    setting.activate()
    return [map_neighbors(records, setting.native.search(q, K), K, setting.ef) for q in queries]


def _decision(quality, timings):
    eligible = [
        key
        for key, result in quality.items()
        if key != "flat" and result["prefixes"][K]["strict"]["mean"] >= MIN_RECALL
    ]
    best = min(eligible, key=lambda key: timings[key]["lookup"]["p95_us"], default=None)
    exact = timings["flat"]["lookup"]["p95_us"]
    winner = best if best and timings[best]["lookup"]["p95_us"] < exact else "flat"
    return {
        "threshold": MIN_RECALL,
        "eligible": eligible,
        "best_eligible": best,
        "lowest_p95_including_flat": winner,
    }


def experiment(
    records: tuple[Record, ...],
    rows: np.ndarray,
    vectors: np.ndarray,
    texts: list[str],
    encoder: MiniLM,
    *,
    full: bool,
    largest: bool,
) -> dict:
    validate(vectors, len(texts))
    queries = [vectors[i : i + 1] for i in range(len(texts))]
    oracle = Oracle(records, rows, vectors, K)
    settings, costs = _build(records, rows, full)
    quality = {}
    for name, setting in settings.items():
        results = _neighbors(setting, records, queries)
        quality[name] = oracle.measure(results)
        if name == REPRESENTATIVE:
            original = results
    timings = _timings(settings, records, queries, oracle)
    baseline = timings["flat"]["lookup"]["median_us"]
    for timing in timings.values():
        timing["speedup"] = baseline / timing["lookup"]["median_us"]
    report = {
        "synthetic": True,
        "rows": len(records),
        "raw_vector_bytes": rows.nbytes,
        "builds": costs,
        "quality": quality,
        "native": timings,
    }
    if full and largest:
        report["decision"] = _decision(quality, timings)
        pair = {name: settings[name] for name in ("flat", REPRESENTATIVE)}
        before = encoder.query_calls
        report["text_to_results"] = _timings(
            pair, records, queries, oracle, texts=texts, encoder=encoder
        )
        report["text_query_calls"] = encoder.query_calls - before
        # Drop all sweep graphs before rebuilding the representative.
        del settings, setting, pair
        repeated = HNSWIndex(records, rows, GraphConfig(*GRAPHS["B"]))
        cost = _cost(repeated.native, repeated.build_ms)
        again = _neighbors(Setting(repeated.native, repeated, 64), records, queries)
        report["repeat_B64"] = {
            **cost,
            "same_serialization": costs["B"]["sha256"] == cost["sha256"],
            "identical_results": sum(x == y for x, y in zip(original, again, strict=True)),
            "quality": oracle.measure(again),
        }
    return report

"""Bounded inner-product graph search over the same final evidence as exact retrieval."""

import math
from dataclasses import dataclass
from time import perf_counter_ns

import faiss
import numpy as np

from .encoder import DIMENSION
from .evidence import MAX_RECORDS, Hit, Record, check_k
from .vectors import validate

GRAPH_SEED = 1729


def _bounded(name: str, value: int, low: int, high: int) -> None:
    if type(value) is not int or not low <= value <= high:
        raise ValueError(f"{name} must be an integer between {low} and {high}.")


@dataclass(frozen=True)
class GraphConfig:
    m: int = 16
    ef_construction: int = 128
    ef_search: int = 32

    def __post_init__(self) -> None:
        _bounded("M", self.m, 2, 64)
        _bounded("efConstruction", self.ef_construction, self.m, 512)
        _bounded("efSearch", self.ef_search, 1, MAX_RECORDS)


@dataclass(frozen=True)
class Neighbors:
    hits: tuple[Hit, ...]
    requested: int
    effective_k: int
    ef_search: int | None

    @property
    def warning(self) -> str | None:
        if len(self.hits) < self.effective_k:
            return f"Underfilled search returned {len(self.hits)} of {self.effective_k} neighbors."
        return None


def map_neighbors(
    records: tuple[Record, ...],
    native: tuple[np.ndarray, np.ndarray],
    k: int,
    ef_search: int | None = None,
) -> Neighbors:
    """Validate the entire bounded native response before using any row as an index."""
    check_k(k)
    count = min(k, len(records))
    distances, indices = native
    if distances.shape != (1, count) or indices.shape != (1, count) or indices.dtype.kind != "i":
        raise ValueError("Invalid FAISS result shape or ID type.")
    rows = {}
    for i, score in zip(indices[0].tolist(), distances[0].tolist(), strict=True):
        if i == -1:
            continue
        if i < 0 or i >= len(records) or i in rows or not math.isfinite(score):
            raise ValueError("Invalid FAISS row, repeated ID or non-finite score.")
        rows[i] = score
    hits = [Hit(records[i], value) for i, value in rows.items()]
    hits.sort(key=lambda h: (-h.score, h.record.occurrence_id))
    return Neighbors(tuple(hits), k, count, ef_search)


class HNSWIndex:
    """One graph with an immutable row tuple. Configure and use on one thread."""

    def __init__(
        self, records: tuple[Record, ...], vectors: np.ndarray, config: GraphConfig = GraphConfig()
    ):
        if not isinstance(config, GraphConfig):
            raise ValueError("Expected a GraphConfig.")
        if len(records) > MAX_RECORDS or len({r.occurrence_id for r in records}) != len(records):
            raise ValueError("Expected a bounded collection of unique occurrences.")
        validate(vectors, len(records))
        self.records = tuple(records)
        self.config = config
        faiss.omp_set_num_threads(1)
        start = perf_counter_ns()
        self.native = faiss.IndexHNSWFlat(DIMENSION, config.m, faiss.METRIC_INNER_PRODUCT)
        graph = self.native.hnsw
        graph.rng = faiss.RandomGenerator(GRAPH_SEED)
        graph.efConstruction = config.ef_construction
        graph.efSearch = config.ef_search
        if records:
            self.native.add(vectors)
        self.build_ms = (perf_counter_ns() - start) / 1e6
        self._verify(config.ef_search)

    def _verify(self, ef: int) -> None:
        graph = self.native.hnsw
        if (
            self.native.d != DIMENSION
            or self.native.metric_type != faiss.METRIC_INNER_PRODUCT
            or self.native.storage.metric_type != faiss.METRIC_INNER_PRODUCT
            or self.native.ntotal != len(self.records)
            or graph.nb_neighbors(0) != 2 * self.config.m
            or graph.nb_neighbors(1) != self.config.m
            or graph.efConstruction != self.config.ef_construction
            or graph.efSearch != ef
            or faiss.omp_get_max_threads() != 1
        ):
            raise ValueError("Unexpected HNSW metric, shape, thread count or graph parameters.")

    def configure(self, k: int, ef_search: int | None = None) -> int:
        """Raise breadth to the bounded request size exactly once, before search."""
        check_k(k)
        requested = self.config.ef_search if ef_search is None else ef_search
        _bounded("efSearch", requested, 1, MAX_RECORDS)
        effective = max(requested, min(k, len(self.records)))
        self.native.hnsw.efSearch = effective
        self._verify(effective)
        return effective

    def search(self, query: np.ndarray, k: int = 3, *, ef_search: int | None = None) -> Neighbors:
        ef = self.configure(k, ef_search)
        validate(query, 1)
        if not self.records:
            return Neighbors((), k, 0, ef)
        result = self.native.search(query, min(k, len(self.records)))
        return map_neighbors(self.records, result, k, ef)

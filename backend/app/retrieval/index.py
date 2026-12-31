"""Exact small-corpus search and an independent full-row cosine check."""

from dataclasses import dataclass, field
from pathlib import Path
from time import perf_counter

import faiss
import numpy as np

from .encoder import DIMENSION, MiniLM
from .evidence import Hit, Page, Record, check_k, prepare
from .vectors import BuildStats, document_vectors, validate

TOLERANCE = 1e-5


class ExactIndex:
    def __init__(self, records: tuple[Record, ...], vectors: np.ndarray):
        if len({r.occurrence_id for r in records}) != len(records):
            raise ValueError("Occurrence IDs must be unique.")
        validate(vectors, len(records))
        self.records = tuple(records)
        self.rows = vectors.copy()
        self.rows.flags.writeable = False
        faiss.omp_set_num_threads(1)
        self.flat = faiss.IndexFlatIP(DIMENSION)
        if records:
            self.flat.add(self.rows)

    def _rank(self, scores: np.ndarray, k: int) -> list[Hit]:
        order = sorted(
            range(len(scores)), key=lambda i: (-float(scores[i]), self.records[i].occurrence_id)
        )
        return [Hit(self.records[i], float(scores[i])) for i in order[:k]]

    def _scores(self, query: np.ndarray) -> np.ndarray:
        validate(query, 1)
        n = len(self.records)
        if not n:
            return np.empty(0, np.float32)
        # Fetch the full bounded row set to resolve ties across the cutoff.
        distances, positions = self.flat.search(query, n)
        indices = positions[0]
        if not np.array_equal(np.sort(indices), np.arange(n)) or not np.isfinite(distances).all():
            raise ValueError("FAISS returned missing, repeated or invalid rows.")
        scores = np.empty(n, np.float32)
        scores[indices] = distances[0]
        return scores

    def search(self, query: np.ndarray, k: int = 3) -> list[Hit]:
        check_k(k)
        return self._rank(self._scores(query), k)

    def compare(self, query: np.ndarray, k: int = 3) -> dict:
        return self.checked_ranking(query, k)[1]

    def checked_ranking(self, query: np.ndarray, k: int = 3) -> tuple[list[Hit], dict]:
        """Return every raw hit and check top-k membership from the same FAISS call."""
        check_k(k)
        actual = self._scores(query)
        # Explicit norms and float64 accumulation, independent of FAISS.
        rows, vector = self.rows.astype(np.float64), query[0].astype(np.float64)
        reference = (rows @ vector) / (np.linalg.norm(rows, axis=1) * np.linalg.norm(vector))
        error = float(np.max(np.abs(reference - actual), initial=0))
        if error > TOLERANCE:
            raise ValueError(f"Cosine parity failed with maximum error {error}.")

        ranking = self._rank(actual, len(actual))
        changed = {h.record.occurrence_id for h in ranking[:k]} ^ {
            h.record.occurrence_id for h in self._rank(reference, k)
        }
        if changed:
            cutoff = sorted(reference, reverse=True)[k - 1]
            if any(
                abs(reference[i] - cutoff) > 2 * TOLERANCE
                for i, r in enumerate(self.records)
                if r.occurrence_id in changed
            ):
                raise ValueError("FAISS membership differs outside cutoff tolerance.")
        return ranking, {
            "rows": len(actual),
            "max_abs_error": error,
            "top_k_equal": not changed,
            "cutoff_differences": sorted(changed),
        }


@dataclass(frozen=True)
class Search:
    pages: tuple[Page, ...]
    encoder: MiniLM
    index: ExactIndex
    stats: BuildStats
    build_ms: dict[str, float] = field(default_factory=dict)

    @classmethod
    def build(
        cls, pages: tuple[Page, ...], encoder: MiniLM, *, cache: Path | None = None
    ) -> "Search":
        start = perf_counter()
        records = prepare(pages, encoder.budget)
        prepared = perf_counter()
        vectors, stats = document_vectors(records, encoder, cache)
        encoded = perf_counter()
        index = ExactIndex(records, vectors)
        return cls(
            pages,
            encoder,
            index,
            stats,
            {
                "prepare": (prepared - start) * 1000,
                "document_vectors": (encoded - prepared) * 1000,
                "faiss": (perf_counter() - encoded) * 1000,
            },
        )

    def search(self, query: str, k: int = 3) -> list[Hit]:
        check_k(k)
        return self.index.search(self.encoder.query(query), k)

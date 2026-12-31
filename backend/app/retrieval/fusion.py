"""Exact, query-relative fusion. Only cut a ranking after joining the full collection."""

import math
from collections.abc import Iterable
from dataclasses import dataclass

from .evidence import Hit, Record, check_k

PRIMARY_ALPHA = 0.5


def check_alpha(alpha: float) -> None:
    if type(alpha) not in (int, float) or not 0 <= alpha <= 1 or not math.isfinite(alpha):
        raise ValueError("Use a finite semantic weight --alpha between 0 and 1.")


@dataclass(frozen=True)
class Scores:
    bm25: float
    cosine: float
    lexical_normalized: float
    semantic_normalized: float

    def weighted(self, alpha: float) -> tuple[float, float]:
        return (1 - alpha) * self.lexical_normalized, alpha * self.semantic_normalized


def _channel(records: dict[str, Record], hits: Iterable[Hit]) -> dict[str, float]:
    scores = {}
    for hit in hits:
        key = hit.record.occurrence_id
        if key in scores:
            raise ValueError("Duplicate occurrence within a channel.")
        if records.get(key) != hit.record:
            raise ValueError("Unknown occurrence or conflicting evidence.")
        if not math.isfinite(hit.score):
            raise ValueError("Expected finite raw scores.")
        scores[key] = hit.score
    return scores


def _order(hits: Iterable[Hit]) -> list[Hit]:
    return sorted(hits, key=lambda h: (-h.score, h.record.occurrence_id))


class Channels:
    """One validated pair of score arrays, reusable for any number of weights."""

    def __init__(
        self, records: tuple[Record, ...], lexical: Iterable[Hit], semantic: Iterable[Hit]
    ):
        by_id = {r.occurrence_id: r for r in records}
        if len(by_id) != len(records):
            raise ValueError("Occurrence IDs must be unique.")
        bm25 = _channel(by_id, lexical)
        cosine = _channel(by_id, semantic)
        if len(cosine) != len(records):
            raise ValueError("Missing semantic occurrence.")
        if any(score < 0 for score in bm25.values()):
            raise ValueError("BM25 scores cannot be negative.")

        self.lexical = _order(Hit(by_id[k], v) for k, v in bm25.items() if v > 0)
        self.semantic = _order(Hit(by_id[k], v) for k, v in cosine.items())
        low, high = min(cosine.values(), default=0.0), max(cosine.values(), default=0.0)
        floor = min(bm25.values()) if bm25 and len(bm25) == len(records) else 0.0
        peak = max(bm25.values(), default=0.0)
        self.ranges = {
            "bm25": {"min": floor, "max": peak, "constant": floor == peak},
            "cosine": {"min": low, "max": high, "constant": low == high},
        }
        self.scores = {}
        for key, raw in cosine.items():
            value = bm25.get(key, 0.0)
            self.scores[key] = Scores(
                value,
                raw,
                value / peak if peak else 0.0,
                (raw - low) / (high - low) if high > low else 0.0,
            )

    def rank(self, alpha: float = PRIMARY_ALPHA, k: int = 3) -> list[Hit]:
        check_k(k)
        check_alpha(alpha)
        # Endpoints retain the original units, exact ordering and cardinality.
        if alpha == 0:
            return self.lexical[:k]
        if alpha == 1:
            return self.semantic[:k]
        hits = [
            Hit(h.record, sum(self.scores[h.record.occurrence_id].weighted(alpha)))
            for h in self.semantic
        ]
        # Preserve raw semantic order even if scaling collapses a near tie.
        return (_order(hits) if self.lexical else hits)[:k]

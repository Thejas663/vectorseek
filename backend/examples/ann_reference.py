"""Independent exhaustive cosine and neighbor checks, outside timed operations."""

from dataclasses import dataclass

import numpy as np

from app.retrieval.evidence import Record, check_k
from app.retrieval.hnsw import Neighbors

from .ann_recall import EPSILON, Cutoff


@dataclass(frozen=True)
class Reference:
    scores: np.ndarray
    cutoffs: dict[int, Cutoff]


class Oracle:
    def __init__(self, records: tuple[Record, ...], rows: np.ndarray, queries: np.ndarray, k: int):
        self.records = records
        self.row = {r.occurrence_id: i for i, r in enumerate(records)}
        if len(self.row) != len(records) or len(records) != len(rows):
            raise ValueError("Invalid oracle row mapping.")
        check_k(k)
        self.prefixes = sorted(p for p in {1, 3, k} if p <= k)
        self.references = []
        # Only the double precision document matrix and one query are needed to score.
        matrix = rows.astype(np.float64)
        norms = np.linalg.norm(matrix, axis=1)
        keys = [r.occurrence_id for r in records]
        by_id = np.array(sorted(range(len(keys)), key=keys.__getitem__), dtype=np.intp)
        for query in queries:
            vector = query.astype(np.float64)
            scores = (matrix @ vector) / (norms * np.linalg.norm(vector))
            if not np.isfinite(scores).all():
                raise ValueError("Invalid direct cosine.")
            # Stable sorting over ID order makes exact score ties deterministic.
            order = by_id[np.argsort(-scores[by_id], kind="stable")]
            ordered = []
            if len(order):
                floor = scores[order[min(k, len(order)) - 1]] - EPSILON
                for i in order:
                    if scores[i] < floor:
                        break
                    ordered.append((keys[i], float(scores[i])))
            cutoffs = {p: Cutoff.from_order(ordered, p) for p in self.prefixes}
            self.references.append(Reference(scores, cutoffs))

    def verify(self, i: int, result: Neighbors) -> float:
        ref = self.references[i]
        error = 0.0
        for hit in result.hits:
            position = self.row[hit.record.occurrence_id]
            if self.records[position] != hit.record or not np.isfinite(hit.score):
                raise ValueError("Returned evidence or score is invalid.")
            error = max(error, abs(hit.score - float(ref.scores[position])))
        if error > EPSILON:
            raise ValueError(f"Returned score differs from direct cosine by {error}.")
        return error

    def measure(self, results: list[Neighbors]) -> dict:
        metrics = {p: [] for p in self.prefixes}
        max_error = scores = underfilled = excluded = 0
        first_miss = None
        for i, (ref, result) in enumerate(zip(self.references, results, strict=True)):
            max_error = max(max_error, self.verify(i, result))
            underfilled += int(result.warning is not None)
            scores += len(result.hits)
            ids = [h.record.occurrence_id for h in result.hits]
            if not result.effective_k:
                excluded += 1
                continue
            for p, cutoff in ref.cutoffs.items():
                metrics[p].append(cutoff.recall(ids))
            exact = ref.cutoffs[self.prefixes[-1]].exact
            missing = [key for key in exact if key not in ids]
            if missing and first_miss is None:
                extra = [key for key in ids if key not in exact]

                def describe(key: str, scores=ref.scores) -> dict:
                    return {"id": key, "cosine": float(scores[self.row[key]])}

                first_miss = {
                    "query_index": i,
                    "missed": [describe(key) for key in missing],
                    "unexpected": [describe(key) for key in extra],
                    "exact": list(exact),
                    "returned": ids,
                }
        return {
            "scores": scores,
            "max_abs_error": max_error,
            "underfilled": underfilled,
            "excluded_empty": excluded,
            "first_miss": first_miss,
            "prefixes": {
                p: {
                    name: _summary([pair[j] for pair in values])
                    for j, name in enumerate(("strict", "tie_aware"))
                }
                for p, values in metrics.items()
            },
        }


def _summary(values: list[float]) -> dict:
    return {
        "queries": len(values),
        "mean": float(np.mean(values)) if values else None,
        "worst": min(values, default=None),
        "imperfect": sum(x < 1 for x in values),
    }

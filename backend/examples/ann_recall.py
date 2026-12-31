"""Identity-based recall with a fixed denominator and limited tie credit."""

from dataclasses import dataclass

from app.retrieval.evidence import check_k

EPSILON = 1e-5


@dataclass(frozen=True)
class Cutoff:
    exact: tuple[str, ...]
    required: frozenset[str]
    boundary: frozenset[str]

    @classmethod
    def from_order(cls, ordered: list[tuple[str, float]], k: int) -> "Cutoff":
        """Accept a canonical prefix including every tie through Kth score minus epsilon."""
        check_k(k)
        if not ordered:
            return cls((), frozenset(), frozenset())
        exact = tuple(key for key, _ in ordered[:k])
        threshold = ordered[len(exact) - 1][1]
        return cls(
            exact,
            frozenset(key for key, score in ordered if score > threshold + EPSILON),
            frozenset(
                key for key, score in ordered if threshold - EPSILON <= score <= threshold + EPSILON
            ),
        )

    def recall(self, returned: list[str]) -> tuple[float, float] | None:
        k = len(self.exact)
        if not k:
            return None
        found = set(returned[:k])
        strict = len(found.intersection(self.exact))
        required = len(found & self.required)
        boundary = min(len(found & self.boundary), k - len(self.required))
        return strict / k, (required + boundary) / k

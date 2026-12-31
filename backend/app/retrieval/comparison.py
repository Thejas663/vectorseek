"""Build BM25 once over the exact semantic collection and share query work."""

from dataclasses import dataclass
from time import perf_counter

from .evidence import Hit, check_k
from .fusion import PRIMARY_ALPHA, Channels, check_alpha
from .index import Search
from .lexical import BM25, LexicalResult


@dataclass(frozen=True)
class Comparison:
    lexical: LexicalResult
    channels: Channels
    parity: dict | None
    times_ms: dict[str, float]

    def rankings(self, alpha: float = PRIMARY_ALPHA, k: int = 3) -> dict[str, list[Hit]]:
        return {
            "hybrid": self.channels.rank(alpha, k),
            "lexical": self.channels.lexical[:k],
            "semantic": self.channels.semantic[:k],
        }


class CompareSearch:
    def __init__(self, search: Search, *, lexical: BM25 | None = None):
        self.search = search
        start = perf_counter()
        if lexical is not None and tuple(lexical.records.values()) != search.index.records:
            raise ValueError("Lexical index belongs to a different collection.")
        self.lexical = lexical if lexical is not None else BM25(search.index.records)
        self.build_ms = {**search.build_ms, "bm25": (perf_counter() - start) * 1000}

    def score(self, query: str, *, verify: bool = False) -> Comparison:
        index = self.search.index
        start = perf_counter()
        vector = self.search.encoder.query(query)
        embedded = perf_counter()
        if verify:
            hits, parity = index.checked_ranking(vector)
        else:
            hits, parity = index.search(vector, max(1, len(index.records))), None
        searched = perf_counter()
        lexical = self.lexical.score(query)
        matched = perf_counter()
        channels = Channels(index.records, lexical.hits, hits)
        if verify:
            n = max(1, len(index.records))
            if channels.rank(0, n) != list(lexical.hits) or channels.rank(1, n) != hits:
                raise ValueError("Fusion changed a standalone ranking or score.")
        return Comparison(
            lexical,
            channels,
            parity,
            {
                "embedding": (embedded - start) * 1000,
                "faiss": (searched - embedded) * 1000,
                "lexical_lookup": (matched - searched) * 1000,
                "join_normalize": (perf_counter() - matched) * 1000,
            },
        )

    def search_hybrid(self, query: str, alpha: float = PRIMARY_ALPHA, k: int = 3) -> list[Hit]:
        check_k(k)
        check_alpha(alpha)
        return self.score(query).channels.rank(alpha, k)

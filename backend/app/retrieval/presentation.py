"""Full-precision scores and ranks shared by the CLI and workspace API."""

from dataclasses import asdict
from typing import TYPE_CHECKING

from app.retrieval.evidence import Hit
from app.retrieval.lexical import ANALYZER, BM25, K1, B, LexicalResult

if TYPE_CHECKING:
    from app.retrieval.comparison import Comparison


def lexical_info(index: BM25, result: LexicalResult) -> dict:
    return {
        "analyzer": ANALYZER,
        "k1": K1,
        "b": B,
        "n": index.n,
        "avgdl": index.avgdl,
        "terms": result.terms,
        "reason": result.reason,
    }


def lexical_hits(index: BM25, result: LexicalResult, k: int) -> list[dict]:
    return [
        {
            **asdict(hit),
            "lexical_rank": rank,
            "bm25": hit.score,
            "length": index.lengths[hit.record.occurrence_id],
            "matches": [asdict(m) for m in result.matches[hit.record.occurrence_id]],
        }
        for rank, hit in enumerate(result.hits[:k], 1)
    ]


def _ranks(hits: list[Hit]) -> dict[str, int]:
    return {h.record.occurrence_id: i for i, h in enumerate(hits, 1)}


def comparison_output(index: BM25, result: "Comparison", mode: str, alpha: float, k: int) -> dict:
    channels = result.channels
    rankings = result.rankings(alpha, k=max(1, index.n))
    lexical = _ranks(rankings["lexical"])
    semantic = _ranks(rankings["semantic"])
    hybrid = _ranks(rankings["hybrid"])

    def describe(hit: Hit) -> dict:
        key = hit.record.occurrence_id
        values = channels.scores[key]
        left, right = values.weighted(alpha)
        return {
            **asdict(hit),
            **asdict(values),
            "lexical_rank": lexical.get(key),
            "semantic_rank": semantic[key],
            "hybrid_rank": hybrid.get(key),
            "length": index.lengths[key],
            "matches": [asdict(m) for m in result.lexical.matches.get(key, ())],
            "lexical_weighted": left,
            "semantic_weighted": right,
            "sum": left + right,
        }

    data = {
        "mode": mode,
        "alpha": alpha,
        "normalization": channels.ranges,
        "lexical": lexical_info(index, result.lexical),
    }
    if mode == "hybrid":
        data["hits"] = [describe(h) for h in rankings["hybrid"][:k]]
    else:
        data["rankings"] = {
            name: [describe(h) for h in rankings[name][:k]]
            for name in ("lexical", "semantic", "hybrid")
        }
    return data

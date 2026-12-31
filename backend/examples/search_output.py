"""Render ranks and traceable evidence. Only the terminal view rounds scores."""

from dataclasses import asdict
from textwrap import shorten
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


def display_modes(report: dict, explain: bool) -> None:
    print(f"{report['collection']} | {report['build']['occurrences']} indexed occurrences")
    if report.get("index") == "exact":
        print(
            f"Exact IP | requested {report['requested']} | effective k {report['effective_k']} | "
            f"returned {report['returned']}"
        )
    if report.get("index") == "hnsw":
        g = report["graph"]
        print(
            f"HNSW IP | {g['dimension']} dimensions | M {g['m']} | "
            f"efConstruction {g['ef_construction']} | efSearch {g['effective_ef_search']} | "
            f"requested {report['requested']} | effective k {report['effective_k']} | "
            f"returned {report['returned']}"
        )
    for w in report["warnings"]:
        print(w.get("message") or f"Page {w['page']} | {w['code']}")
    if "alpha" in report:
        print(f"Semantic weight {report['alpha']:g} | ranks L lexical · S semantic · H hybrid")
        if report["alpha"] in (0, 1):
            print("Endpoint uses raw standalone scores. Weighted sum is shown separately.")
        for channel, bounds in report["normalization"].items():
            flag = " (constant)" if bounds["constant"] else ""
            print(f"{channel} [{bounds['min']:.6f}, {bounds['max']:.6f}]{flag}")
    if reason := report.get("lexical", {}).get("reason"):
        print(reason)
    rankings = report["rankings"] if "rankings" in report else {report["mode"]: report["hits"]}
    for name, hits in rankings.items():
        print(f"\n{name.upper()}")
        for i, hit in enumerate(hits, 1):
            r = hit["record"]
            s = r["source"]
            ranks = ""
            if "hybrid_rank" in hit:
                ranks = (
                    f"L{hit['lexical_rank'] or '-'} S{hit['semantic_rank']} "
                    f"H{hit['hybrid_rank'] or '-'} | "
                )
            print(
                f"{i}. {hit['score']:.6f} | {ranks}{s['filename']} | page {s['page_number']} "
                f"[{r['source_start']}, {r['source_end']})"
            )
            print("   ", shorten(r["excerpt"], width=96, placeholder="…"))
            if explain and "matches" not in hit:
                print(f"    cosine {hit['cosine']:.6f} | inner product of unit vectors")
            if explain and "matches" in hit:
                terms = ", ".join(f"{m['term']} {m['contribution']:.6f}" for m in hit["matches"])
                print(f"    BM25 {hit['bm25']:.6f} | {terms or 'no matching terms'}")
            if explain and "sum" in hit:
                print(
                    f"    cosine {hit['cosine']:.6f} | L {hit['lexical_normalized']:.6f} "
                    f"S {hit['semantic_normalized']:.6f} | "
                    f"{hit['lexical_weighted']:.6f} + {hit['semantic_weighted']:.6f} "
                    f"= {hit['sum']:.6f}"
                )


def display_evaluation(e: dict) -> None:
    n = e["queries"]
    print(f"Development set | coverage {e['covered']}/{n} | primary alpha {e['alpha']}")
    print("ID    Lexical  Semantic  Hybrid")
    for r in e["results"]:
        print(
            f"{r['id']} {r['lexical'] or '-':>9} {r['semantic'] or '-':>9} "
            f"{r['hybrid'] or '-':>7}  {r['target']}"
        )
    print("Top-three gains", e["gained_at_3"], "losses", e["lost_at_3"])
    for row in e["sensitivity"]:
        print(
            f"alpha {row['alpha']:.2f} | Hit@1 {row['hit_at_1']}/{n} | "
            f"Hit@3 {row['hit_at_3']}/{n} | MRR {row['mrr']:.6f}"
        )
    print("FAISS vs NumPy", e["parity"])

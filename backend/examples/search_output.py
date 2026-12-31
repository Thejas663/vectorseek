"""CLI display and backwards-compatible score exports."""

from textwrap import shorten

from app.retrieval.presentation import comparison_output as comparison_output
from app.retrieval.presentation import lexical_hits as lexical_hits
from app.retrieval.presentation import lexical_info as lexical_info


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

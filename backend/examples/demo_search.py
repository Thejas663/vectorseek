"""Search bundled coaching notes or a single local document entirely on CPU."""

import argparse
import json
import subprocess
from dataclasses import asdict
from pathlib import Path
from time import perf_counter

from app.retrieval.evidence import check_k, prepare, query_text
from app.retrieval.fusion import PRIMARY_ALPHA, check_alpha
from app.retrieval.lexical import BM25
from app.retrieval.weights import BACKEND, MANIFEST, tokenizer_budget, verify_model

from .search_corpus import cricket_pages, local_file, questions
from .search_output import (
    comparison_output,
    display_evaluation,
    display_modes,
    lexical_hits,
    lexical_info,
)

EXAMPLE = "What should I do with my bat when a delivery lands right by my toes?"


def _graph_options(args: argparse.Namespace):
    tuning = (args.m, args.ef_construction, args.ef_search)
    if args.index != "hnsw" and any(value is not None for value in tuning):
        raise ValueError("Graph parameters require --index hnsw.")
    if args.index and (
        args.setup
        or args.evaluate
        or args.benchmark
        or args.compare
        or args.mode in ("lexical", "hybrid")
    ):
        raise ValueError("--index is for semantic queries only. Use benchmark-ann.sh for recall.")
    if args.index == "hnsw":
        from app.retrieval.hnsw import GraphConfig

        return GraphConfig(
            m=GraphConfig.m if args.m is None else args.m,
            ef_construction=GraphConfig.ef_construction
            if args.ef_construction is None
            else args.ef_construction,
            ef_search=GraphConfig.ef_search if args.ef_search is None else args.ef_search,
        )
    return None


def _graph_search(pages, encoder, cache, graph, query: str, k: int) -> dict:
    from app.retrieval.hnsw import GRAPH_SEED, HNSWIndex
    from app.retrieval.vectors import document_vectors

    encoder.budget.query(query)
    records = prepare(pages, encoder.budget)
    vectors, stats = document_vectors(records, encoder, cache)
    index = HNSWIndex(records, vectors, graph)
    neighbors = index.search(encoder.query(query), k)
    return {
        "mode": "semantic",
        "index": "hnsw",
        "build": asdict(stats),
        "native_build_ms": index.build_ms,
        "graph": {
            **asdict(graph),
            "effective_ef_search": neighbors.ef_search,
            "dimension": index.native.d,
            "threads": 1,
            "metric": "inner_product",
            "seed": GRAPH_SEED,
        },
        "requested": k,
        "effective_k": neighbors.effective_k,
        "returned": len(neighbors.hits),
        "shortage": neighbors.warning,
        "hits": [
            {**asdict(h), "cosine": h.score, "semantic_rank": rank}
            for rank, h in enumerate(neighbors.hits, 1)
        ],
        "query_calls": encoder.query_calls,
        "document_calls": encoder.document_calls,
    }


def run(args: argparse.Namespace) -> dict:
    graph = _graph_options(args)
    if args.file and args.query is None:
        raise ValueError("Use --file only with an explicit --query.")
    if args.setup and args.compare:
        raise ValueError("Use --setup separately from --compare.")
    if (args.setup or args.evaluate or args.benchmark) and (
        args.mode or args.explain or args.top_k is not None or args.alpha is not None
    ):
        raise ValueError("--mode, --explain, --top-k and --alpha are query options only.")
    if args.alpha is not None and not (args.compare or args.mode == "hybrid"):
        raise ValueError("Use --alpha with --mode hybrid or --compare.")
    if args.setup:
        verify_model(download=True)
        return {"ready": MANIFEST["model"], "revision": MANIFEST["revision"]}
    k = 3 if args.top_k is None else args.top_k
    check_k(k)
    alpha = PRIMARY_ALPHA if args.alpha is None else args.alpha
    check_alpha(alpha)
    query = args.query if args.query is not None else EXAMPLE
    query_text(query)
    pages = local_file(args.file) if args.file else cricket_pages()
    labels = questions(pages) if args.evaluate or args.benchmark else []
    collection = "local file (memory only)" if args.file else "cricket notes"
    warnings = [{"page": p.source.page_number, "code": code} for p in pages for code in p.warnings]
    if args.mode == "lexical":
        budget = tokenizer_budget()
        budget.query(query)
        index = BM25(prepare(pages, budget))
        result = index.score(query)
        return {
            "mode": "lexical",
            "collection": collection,
            "warnings": warnings,
            "build": {"occurrences": index.n},
            "lexical": lexical_info(index, result),
            "hits": lexical_hits(index, result, k),
            "document_calls": 0,
            "query_calls": 0,
        }
    start = perf_counter()
    from app.retrieval.encoder import MiniLM

    if graph is None:
        from app.retrieval.index import Search

    encoder = MiniLM()
    report = {
        "settings": encoder.settings,
        "model_load_ms": encoder.load_ms,
        "runtime_init_ms": (perf_counter() - start) * 1000,
    }
    cache = None if args.file else BACKEND / "embeddings" / "cricket.vectors"
    if graph is not None:
        result = _graph_search(pages, encoder, cache, graph, query, k)
        if shortage := result.pop("shortage"):
            warnings.append({"page": None, "code": "UNDERFILLED", "message": shortage})
        return {**report, **result, "collection": collection, "warnings": warnings}

    if args.benchmark and not args.compare:
        from .evaluate_search import benchmark

        report["benchmark"] = benchmark(pages, encoder, labels)
    else:
        if not labels:
            encoder.budget.query(query)
        search = Search.build(pages, encoder, cache=cache)
        report["build"] = asdict(search.stats)
        if args.compare or args.mode == "hybrid":
            from app.retrieval.comparison import CompareSearch

            engine = CompareSearch(search)
            report.update(mode="compare", build_ms=engine.build_ms)
            if args.evaluate:
                from .compare_search import evaluate_comparison

                report["evaluation"] = evaluate_comparison(engine, labels)
            elif args.benchmark:
                from .compare_search import benchmark_comparison

                report["benchmark"] = benchmark_comparison(engine, labels)
            else:
                mode = "compare" if args.compare else "hybrid"
                report.update(collection=collection, warnings=warnings)
                report.update(
                    comparison_output(engine.lexical, engine.score(query), mode, alpha, k)
                )
        elif args.evaluate:
            from .evaluate_search import evaluate

            report["evaluation"] = evaluate(search, labels)
        else:
            report.update(mode=collection, warnings=warnings)
            report["hits"] = [asdict(hit) for hit in search.search(query, k)]
            if args.index == "exact":
                report.update(
                    index="exact",
                    requested=k,
                    effective_k=min(k, len(search.index.records)),
                    returned=len(report["hits"]),
                )
            if args.mode or args.explain or args.index:
                report.update(mode="semantic", collection=collection)
                for rank, hit in enumerate(report["hits"], 1):
                    hit.update(semantic_rank=rank, cosine=hit["score"])
    report["query_calls"] = encoder.query_calls
    report["document_calls"] = encoder.document_calls
    return report


def display(report: dict, explain: bool = False) -> None:
    if "collection" in report:
        display_modes(report, explain)
    elif "evaluation" in report and report.get("mode") == "compare":
        display_evaluation(report["evaluation"])
    elif "evaluation" in report:
        e = report["evaluation"]
        n = e["queries"]
        print(
            f"Development set | coverage {e['covered']}/{n} | Hit@1 {e['hit_at_1']}/{n} | "
            f"Hit@3 {e['hit_at_3']}/{n} | MRR {e['mrr']:.4f}"
        )
        for result in e["results"]:
            print(result["id"], "rank", result["rank"] or "miss", result["target"])
        print("FAISS vs NumPy", e["parity"])
    elif "hits" in report:
        print(f"{report['mode']} | {report['build']['occurrences']} indexed occurrences")
        for w in report["warnings"]:
            print(f"Page {w['page']} | {w['code']}")
        for i, hit in enumerate(report["hits"], 1):
            r = hit["record"]
            s = r["source"]
            print(
                f"\n{i}. {hit['score']:.6f} | {s['filename']} | page {s['page_number']} | "
                f"source [{r['source_start']}, {r['source_end']})"
            )
            print(r["excerpt"])
    else:
        print(json.dumps(report, indent=2))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--query")
    mode.add_argument("--evaluate", action="store_true")
    mode.add_argument("--benchmark", action="store_true")
    mode.add_argument(
        "--setup", action="store_true", help="Download and verify pinned public model"
    )
    ranking = parser.add_mutually_exclusive_group()
    ranking.add_argument(
        "--mode",
        choices=("lexical", "semantic", "hybrid"),
        help="Query one mode (default semantic)",
    )
    ranking.add_argument(
        "--compare",
        action="store_true",
        help="Compare all modes for a query, evaluation or benchmark",
    )
    parser.add_argument("--alpha", type=float, help="Hybrid query semantic weight (default 0.50)")
    parser.add_argument("--index", choices=("exact", "hnsw"), help="Semantic index (default exact)")
    parser.add_argument("--m", type=int, help="HNSW M, 2 to 64 (default 16)")
    parser.add_argument(
        "--ef-construction", type=int, help="HNSW build breadth, M to 512 (default 128)"
    )
    parser.add_argument(
        "--ef-search", type=int, help="HNSW breadth, 1 to 8192, raised to effective k (default 32)"
    )
    parser.add_argument("--explain", action="store_true", help="Show query score details")
    parser.add_argument("--file", type=Path, help="One trusted PDF, TXT or Markdown with --query")
    parser.add_argument(
        "--top-k", type=int, help="Positive number of results per query (default 3)"
    )
    parser.add_argument("--json", action="store_true", help="Full precision and source evidence")
    args = parser.parse_args()
    try:
        report = run(args)
    except ImportError:
        parser.error(
            "Install backend/requirements-search.txt into backend/.venv with --require-hashes."
        )
    except (ValueError, OSError, subprocess.CalledProcessError) as exc:
        parser.error(str(exc))
    if args.json:
        print(json.dumps(report, ensure_ascii=False, allow_nan=False, indent=2))
    else:
        display(report, args.explain)


if __name__ == "__main__":
    main()

"""Search bundled coaching notes or a single local document entirely on CPU."""

import argparse
import json
import subprocess
from dataclasses import asdict
from pathlib import Path
from time import perf_counter

from app.retrieval.evidence import MAX_QUERY_CHARS
from app.retrieval.weights import BACKEND, MANIFEST, verify_model

from .search_corpus import cricket_pages, local_file, questions

EXAMPLE = "What should I do with my bat when a delivery lands right by my toes?"


def run(args: argparse.Namespace) -> dict:
    if args.file and args.query is None:
        raise ValueError("Use --file only with an explicit --query.")
    if args.setup:
        verify_model(download=True)
        return {"ready": MANIFEST["model"], "revision": MANIFEST["revision"]}
    if args.top_k <= 0:
        raise ValueError("Use a positive --top-k.")
    query = args.query if args.query is not None else EXAMPLE
    if len(query) > MAX_QUERY_CHARS or not query.strip():
        raise ValueError(f"Use a nonblank query up to {MAX_QUERY_CHARS} characters.")
    pages = local_file(args.file) if args.file else cricket_pages()
    labels = questions(pages) if args.evaluate or args.benchmark else []
    start = perf_counter()
    from app.retrieval.encoder import MiniLM
    from app.retrieval.index import Search

    encoder = MiniLM()
    report = {
        "settings": encoder.settings,
        "model_load_ms": encoder.load_ms,
        "runtime_init_ms": (perf_counter() - start) * 1000,
    }
    if args.benchmark:
        from .evaluate_search import benchmark

        report["benchmark"] = benchmark(pages, encoder, labels)
    else:
        if not args.evaluate:
            encoder.budget.query(query)
        cache = None if args.file else BACKEND / "embeddings" / "cricket.vectors"
        search = Search.build(pages, encoder, cache=cache)
        report["build"] = asdict(search.stats)
        if args.evaluate:
            from .evaluate_search import evaluate

            report["evaluation"] = evaluate(search, labels)
        else:
            report["mode"] = "local file (memory only)" if args.file else "cricket notes"
            report["warnings"] = [
                {"page": p.source.page_number, "code": code} for p in pages for code in p.warnings
            ]
            report["hits"] = [asdict(hit) for hit in search.search(query, args.top_k)]
    report["query_calls"] = encoder.query_calls
    report["document_calls"] = encoder.document_calls
    return report


def display(report: dict) -> None:
    if "evaluation" in report:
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
    parser.add_argument("--file", type=Path)
    parser.add_argument("--top-k", type=int, default=3)
    parser.add_argument("--json", action="store_true")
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
        display(report)


if __name__ == "__main__":
    main()

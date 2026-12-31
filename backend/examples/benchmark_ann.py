"""Offline MiniLM evaluation and synthetic scaling experiment on one CPU thread."""

import argparse
import hashlib
import json
import platform
import resource
import subprocess
import sys
from time import perf_counter_ns

import faiss
import numpy as np

from app.ingestion import SourceDocument
from app.ingestion.normalization import normalize
from app.retrieval.encoder import MiniLM
from app.retrieval.evidence import document_page, prepare
from app.retrieval.hnsw import GRAPH_SEED
from app.retrieval.vectors import document_vectors

from .ann_development import development
from .ann_experiment import PASSES, K, experiment
from .ann_workload import SEED, VERSION, ordered_hash, workload


def _elapsed(start):
    return (perf_counter_ns() - start) / 1e6


def _duplicates(rows):
    return len(rows) - len({hashlib.sha256(row).digest() for row in rows})


def _system():
    system = {
        "os": platform.system(),
        "machine": platform.machine(),
        "python": platform.python_version(),
        "faiss": faiss.__version__,
        "faiss_compile": faiss.get_compile_options().strip(),
        "threads": faiss.omp_get_max_threads(),
    }
    if sys.platform == "darwin":
        system["macos"] = platform.mac_ver()[0]
        system["cpu"] = subprocess.check_output(
            ["sysctl", "-n", "machdep.cpu.brand_string"], text=True
        ).strip()
    return system


def run(profile: str) -> dict:
    full = profile == "full"
    sizes, count = ((1024, 8192), 128) if full else ((256,), 16)
    start = perf_counter_ns()
    encoder = MiniLM()
    timing = {"encoder_init": _elapsed(start)}
    cricket = development(encoder)
    start = perf_counter_ns()
    texts, queries = workload(sizes[-1], count)
    timing["generation"] = _elapsed(start)
    start = perf_counter_ns()
    records = prepare(
        (document_page(SourceDocument(title="Club practice", text=text)) for text in texts),
        encoder.budget,
    )
    normalized_queries = [normalize(SourceDocument(title="Query", text=q)).text for q in queries]
    if (
        len(records) != sizes[-1]
        or [r.text for r in records] != texts
        or any(r.child_id is not None for r in records)
        or len({r.occurrence_id for r in records}) != len(records)
        or len(set(texts)) != len(texts)
        or len(set(normalized_queries)) != count
        or set(normalized_queries).intersection(texts)
        or normalized_queries != queries
    ):
        raise ValueError("Synthetic text, query or occurrence validation failed.")
    query_lengths = [encoder.budget.tokenize(q).count for q in queries]
    timing["preparation"] = _elapsed(start)
    start = perf_counter_ns()
    rows, stats = document_vectors(records, encoder)
    timing["document_vectors"] = _elapsed(start)
    timing["document_encoding"] = stats.encode_ms
    start = perf_counter_ns()
    vectors = np.vstack([encoder.query(q) for q in queries])
    timing["query_encoding"] = _elapsed(start)
    report = {
        "profile": profile,
        "system": _system(),
        "encoder": encoder.settings,
        "stage_ms": timing,
        "development": cricket,
        "synthetic": {
            "version": VERSION,
            "seed": SEED,
            "graph_seed": GRAPH_SEED,
            "k": K,
            "warmup_passes": 1,
            "measured_passes": PASSES,
            "query_count": len(queries),
            "query_hash": ordered_hash(queries),
            "query_vector_duplicates": _duplicates(vectors),
            "query_tokens": [min(query_lengths), max(query_lengths)],
            "document_calls": stats.document_calls,
            "query_document_overlap": 0,
            "sizes": [],
        },
    }
    for n in sizes:
        subset = records[:n]
        lengths = [r.token_count for r in subset]
        result = experiment(
            subset, rows[:n], vectors, queries, encoder, full=full, largest=n == sizes[-1]
        )
        result.update(
            text_hash=ordered_hash(texts[:n]),
            document_tokens=[min(lengths), max(lengths)],
            vector_hash=hashlib.sha256(rows[:n]).hexdigest(),
            vector_duplicates=_duplicates(rows[:n]),
            occurrences=len(subset),
            text_duplicates=n - len(set(texts[:n])),
        )
        report["synthetic"]["sizes"].append(result)
    report.update(query_calls=encoder.query_calls, document_calls=encoder.document_calls)
    rss = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    report["process_peak_rss_bytes"] = rss if sys.platform == "darwin" else rss * 1024
    return report


def display(report):
    dev = report["development"]
    print(f"Development evidence covered {dev['covered']}/{dev['queries']}")
    for mode, metrics in dev["modes"].items():
        print(
            f"{mode} Hit@1 {metrics['hit_at_1']} Hit@3 {metrics['hit_at_3']} "
            f"MRR@3 {metrics['mrr_at_3']:.6f}"
        )
    print("Changed top three", dev["changed_top_three"])
    for size in report["synthetic"]["sizes"]:
        print(f"\nSynthetic | {size['rows']} rows | raw vectors {size['raw_vector_bytes']} bytes")
        for name, cost in size["builds"].items():
            print(f"{name} build {cost['build_ms']:.3f} ms | {cost['serialized_bytes']} bytes")
        print("Index     R@1    R@3   R@10   tie10   median us    p95 us   speedup")
        for name, times in size["native"].items():
            recall = size["quality"][name]["prefixes"]
            means = " ".join(f"{recall[k]['strict']['mean']:6.3f}" for k in (1, 3, K))
            print(
                f"{name:6} {means}  {recall[K]['tie_aware']['mean']:.4f} "
                f"{times['lookup']['median_us']:10.2f} {times['lookup']['p95_us']:10.2f} "
                f"{times['speedup']:7.2f}x"
            )
        if "decision" in size:
            print("Synthetic decision", size["decision"])
    print("Whole-process peak RSS bytes", report["process_peak_rss_bytes"])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--profile", choices=("smoke", "full"), default="smoke")
    parser.add_argument("--json", action="store_true", help="Print the full measured report")
    args = parser.parse_args()
    report = run(args.profile)
    if args.json:
        print(json.dumps(report, allow_nan=False, indent=2))
    else:
        display(report)


if __name__ == "__main__":
    main()

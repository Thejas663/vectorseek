"""Evaluate fixed weights and time independent searches separately from shared work."""

from collections import defaultdict
from time import perf_counter

from app.retrieval.comparison import CompareSearch
from app.retrieval.fusion import PRIMARY_ALPHA
from app.retrieval.index import TOLERANCE
from app.retrieval.weights import tokenizer_budget

from .evaluate_search import _summary
from .search_corpus import qualifies

WEIGHTS = (0.0, 0.25, PRIMARY_ALPHA, 0.75, 1.0)


def _metrics(ranks: list[int | None]) -> dict:
    return {
        "queries": len(ranks),
        "hit_at_1": ranks.count(1),
        "hit_at_3": sum(r in (1, 2, 3) for r in ranks),
        "mrr": sum(1 / r for r in ranks if r) / len(ranks),
    }


def evaluate_comparison(engine: CompareSearch, labels: list[dict]) -> dict:
    search = engine.search
    records = search.index.records
    parents = {p.passage_id for page in search.pages for p in page.passages}
    if parents != {r.passage_id for r in records} or search.index.flat.ntotal != len(records):
        raise ValueError("The index lost a source passage.")
    results, checks = [], []
    ranks = {weight: [] for weight in WEIGHTS}
    gained, lost = [], []
    for q in labels:
        target = q["target"]
        covered = any(qualifies(r, target) for r in records)
        result = engine.score(q["query"], verify=True)
        checks.append(result.parity)
        channels = result.channels
        for weight in WEIGHTS:
            hits = channels.rank(weight, max(1, len(records)))
            rank = next((i for i, h in enumerate(hits, 1) if qualifies(h.record, target)), None)
            ranks[weight].append(rank)
        semantic, hybrid = ranks[1][-1], ranks[PRIMARY_ALPHA][-1]
        was_hit = semantic in (1, 2, 3)
        now_hit = hybrid in (1, 2, 3)
        if now_hit and not was_hit:
            gained.append(q["id"])
        if was_hit and not now_hit:
            lost.append(q["id"])
        results.append(
            {
                "id": q["id"],
                "target": target["filename"],
                "covered": covered,
                "lexical": ranks[0][-1],
                "semantic": semantic,
                "hybrid": hybrid,
            }
        )
    covered = sum(row["covered"] for row in results)
    modes = {"lexical": 0, "semantic": 1, "hybrid": PRIMARY_ALPHA}
    return {
        "alpha": PRIMARY_ALPHA,
        "queries": len(labels),
        "indexed_records": len(records),
        "covered": covered,
        "coverage_failures": [r["id"] for r in results if not r["covered"]],
        "modes": {name: {"covered": covered, **_metrics(ranks[a])} for name, a in modes.items()},
        "sensitivity": [{"alpha": a, **_metrics(ranks[a])} for a in WEIGHTS],
        "gained_at_3": gained,
        "lost_at_3": lost,
        "results": results,
        "parity": {
            "tolerance": TOLERANCE,
            "scores": sum(c["rows"] for c in checks),
            "max_abs_error": max(c["max_abs_error"] for c in checks),
            "equal_top_3": sum(c["top_k_equal"] for c in checks),
            "endpoint_checks": 2 * len(results),
        },
    }


def benchmark_comparison(engine: CompareSearch, labels: list[dict]) -> dict:
    """One warmup and five measured passes per path. No formatting or evaluation."""
    search = engine.search
    budget = tokenizer_budget()
    queries = [q["query"] for q in labels]
    stages = defaultdict(list)

    def shared(query: str, *, timed: bool) -> None:
        result = engine.score(query)
        start = perf_counter()
        result.rankings()
        ranking_ms = (perf_counter() - start) * 1000
        if timed:
            for stage in ("lexical_lookup", "embedding", "faiss"):
                stages[stage].append(result.times_ms[stage])
            stages["fusion"].append(result.times_ms["join_normalize"] + ranking_ms)

    paths = {
        "lexical": lambda q: engine.lexical.search(budget.query(q)),
        "semantic": search.search,
        "hybrid": engine.search_hybrid,
    }
    totals = {}
    for name in (*paths, "shared"):
        calls = search.encoder.query_calls
        elapsed = []
        for iteration in range(6):
            for query in queries:
                start = perf_counter()
                if name == "shared":
                    shared(query, timed=iteration > 0)
                else:
                    paths[name](query)
                if iteration:
                    elapsed.append((perf_counter() - start) * 1000)
        totals[name] = {
            **_summary(elapsed),
            "query_calls": search.encoder.query_calls - calls,
        }
    return {
        "alpha": PRIMARY_ALPHA,
        "k": 3,
        "warmup_passes": 1,
        "measured_passes": 5,
        "queries_per_pass": len(queries),
        "totals": totals,
        "shared_stages": {name: _summary(values) for name, values in stages.items()},
    }

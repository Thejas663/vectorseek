"""Labeled cricket test. Keep evidence quality separate from graph recall."""

import numpy as np

from app.retrieval.encoder import MiniLM
from app.retrieval.evidence import prepare
from app.retrieval.hnsw import HNSWIndex, Neighbors
from app.retrieval.index import ExactIndex
from app.retrieval.vectors import document_vectors

from .ann_reference import Oracle
from .search_corpus import cricket_pages, qualifies, questions


def development(encoder: MiniLM) -> dict:
    pages = cricket_pages()
    labels = questions(pages)
    records = prepare(pages, encoder.budget)
    rows, stats = document_vectors(records, encoder)
    exact = ExactIndex(records, rows)
    graph = HNSWIndex(records, rows)
    queries = np.vstack([encoder.query(q["query"]) for q in labels])
    oracle = Oracle(records, rows, queries, 3)
    details, checked = [], []
    results = {"exact": [], "hnsw": []}
    for i, label in enumerate(labels):
        query = queries[i : i + 1]
        ranking, check = exact.checked_ranking(query, 3)
        checked.append(check)
        results["exact"].append(Neighbors(tuple(ranking[:3]), 3, 3, None))
        results["hnsw"].append(graph.search(query, 3))
        target = label["target"]
        row = {
            "id": label["id"],
            "covered": any(qualifies(r, target) for r in records),
            "target": target["filename"],
            "full_exact_rank": next(
                (j for j, h in enumerate(ranking, 1) if qualifies(h.record, target)), None
            ),
        }
        for name, lists in results.items():
            hits = lists[-1].hits
            row[name] = {
                "rank_at_3": next(
                    (j for j, h in enumerate(hits, 1) if qualifies(h.record, target)), None
                ),
                "top": [
                    {
                        "id": h.record.occurrence_id,
                        "file": h.record.source.filename,
                        "page": h.record.source.page_number,
                        "span": [h.record.source_start, h.record.source_end],
                        "score": h.score,
                    }
                    for h in hits
                ],
            }
        details.append(row)
    modes = {}
    for name, lists in results.items():
        ranks = [r[name]["rank_at_3"] for r in details]
        modes[name] = {
            "hit_at_1": ranks.count(1),
            "hit_at_3": sum(r is not None for r in ranks),
            "mrr_at_3": sum(1 / r for r in ranks if r) / len(labels),
            "neighbors": oracle.measure(lists),
        }
    return {
        "queries": len(labels),
        "records": len(records),
        "document_calls": stats.document_calls,
        "covered": sum(row["covered"] for row in details),
        "modes": modes,
        "exact_scores": sum(c["rows"] for c in checked),
        "exact_max_error": max(c["max_abs_error"] for c in checked),
        "changed_top_three": [
            row["id"]
            for row in details
            if [x["id"] for x in row["exact"]["top"]] != [x["id"] for x in row["hnsw"]["top"]]
        ],
        "results": details,
    }

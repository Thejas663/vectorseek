"""Map production rankings to versioned citations without exposing unrelated source text."""

from dataclasses import asdict
from time import perf_counter
from typing import TYPE_CHECKING

from app.retrieval.lexical import ANALYZER, K1, B
from app.retrieval.presentation import comparison_output, lexical_hits
from app.retrieval.weights import MANIFEST

from .contracts import Evidence, Explanation, Result, SearchRequest, SearchResponse

if TYPE_CHECKING:
    from .service import Snapshot


def evidence(state, r) -> Evidence:
    source = r["source"]
    doc = state.owners[source["file_id"]]
    if doc.file_revision != source["file_revision"]:
        raise ValueError("Stale record.")
    return Evidence(
        document_id=doc.id,
        version=doc.version,
        title=doc.title,
        filename=doc.filename,
        file_id=doc.file_id,
        file_revision=doc.file_revision,
        page_id=source["page_id"],
        page_number=source["page_number"],
        page_text_revision=source["page_text_revision"],
        extractor_version=doc.extractor_version,
        processing_version=r["processing_version"],
        passage_id=r["passage_id"],
        child_id=r["child_id"],
        occurrence_id=r["occurrence_id"],
        normalized_start=r["normalized_start"],
        normalized_end=r["normalized_end"],
        source_start=r["source_start"],
        source_end=r["source_end"],
        excerpt=r["excerpt"],
    )


def _hit(state, data, rank, kind, explain):
    fields = {k: data[k] for k in Explanation.model_fields if k in data}
    return Result(
        rank=rank,
        score=data["score"],
        score_type=kind,
        evidence=evidence(state, data["record"]),
        explanation=Explanation(**fields) if explain else None,
    )


def rank(state: "Snapshot", request: SearchRequest, encoder) -> SearchResponse:
    mode, query, k = request.mode, request.query, request.top_k
    mixed = mode in ("compare", "hybrid")
    graph = request.index == "hnsw"
    warnings = []
    times = {}
    ranges = None
    ef = None
    if not state.records:
        names = ("lexical", "semantic", "hybrid") if mode == "compare" else (mode,)
        raw = {name: [] for name in names}
        warnings.append("Empty collection.")
        if graph:
            ef = request.ef_search or 32
    elif mode == "lexical":
        lexical = state.lexical.score(query)
        raw = {mode: lexical_hits(state.lexical, lexical, k)}
        if lexical.reason:
            warnings.append(lexical.reason)
    elif mixed:
        comparison = state.exact.score(query)
        times.update(comparison.times_ms)
        output = comparison_output(state.lexical, comparison, mode, request.weight, k)
        raw = output["rankings"] if mode == "compare" else {mode: output["hits"]}
        ranges = output["normalization"]
        if comparison.lexical.reason:
            warnings.append(comparison.lexical.reason)
    else:
        start = perf_counter()
        vector = encoder.query(query)
        middle = perf_counter()
        if graph:
            neighbors = state.graph.search(vector, k, ef_search=request.ef_search)
            ef = neighbors.ef_search
            if neighbors.warning:
                warnings.append(neighbors.warning)
            hits = neighbors.hits
        else:
            hits = state.exact.search.index.search(vector, k)
        times.update(embedding=(middle - start) * 1000, lookup=(perf_counter() - middle) * 1000)
        raw = {
            mode: [
                {**asdict(h), "cosine": h.score, "semantic_rank": i} for i, h in enumerate(hits, 1)
            ]
        }
    kinds = {
        "lexical": "bm25",
        "semantic": "cosine",
        "hybrid": {0: "bm25", 1: "cosine"}.get(request.weight, "hybrid"),
    }
    rankings = {
        name: [_hit(state, h, i, kinds[name], request.explain) for i, h in enumerate(hits, 1)]
        for name, hits in raw.items()
    }
    return SearchResponse(
        corpus_size=len(state.records),
        snapshot_id=state.snapshot_id,
        collection_revision=state.revision,
        mode=mode,
        index="bm25" if mode == "lexical" else request.index,
        alpha=request.weight if mixed else None,
        ef_search=ef,
        graph_m=16 if graph else None,
        ef_construction=128 if graph else None,
        model_revision=MANIFEST["revision"] if mode != "lexical" else None,
        analyzer=ANALYZER if mode != "semantic" else None,
        k1=K1 if mode != "semantic" else None,
        b=B if mode != "semantic" else None,
        average_length=state.lexical.avgdl if mode != "semantic" else None,
        requested=k,
        returned={name: len(hits) for name, hits in rankings.items()},
        warnings=warnings,
        rankings=rankings,
        normalization=ranges,
        timing_ms=times,
    )

"""One read-only view of an existing exact search snapshot."""

from dataclasses import asdict
from time import perf_counter
from typing import TYPE_CHECKING

from app.retrieval.weights import MANIFEST

from .contracts import MapPoint, OccurrenceRequest, Projection, ProjectionRequest
from .errors import Failure
from .ranking import evidence

if TYPE_CHECKING:
    from .service import Workspace

MAP_BYTES = 512 * 1024


def _resolve(workspace: "Workspace", request: OccurrenceRequest):
    state = workspace._current(workspace.db.revision())
    if (
        not state
        or state.revision != request.collection_revision
        or request.snapshot_id != state.snapshot_id
        or state.exact is None
    ):
        raise Failure(409, "STALE_MAP", "Search again before opening this map.")
    if request.occurrence_id not in state.lexical.records:
        raise Failure(409, "STALE_MAP", "Choose a current passage.")
    return state


def occurrence(workspace: "Workspace", request: OccurrenceRequest):
    state = _resolve(workspace, request)
    result = evidence(state, asdict(state.lexical.records[request.occurrence_id]))
    workspace._check_revision(state)
    return result


def project(workspace: "Workspace", request: ProjectionRequest) -> Projection:
    state = _resolve(workspace, request)
    pins = {request.occurrence_id, *request.include}
    if not pins.issubset(state.lexical.records):
        raise Failure(409, "STALE_MAP", "Search again to refresh this selection.")
    try:
        workspace._budget().query(request.query)
    except ValueError:
        raise Failure(422, "INVALID_QUERY", "Check the query token limit.") from None
    try:
        from app.retrieval.projection import fit, sample

        start = perf_counter()
        fresh = state.geometry is None
        if fresh:
            state.geometry = fit(state.matrix)
            workspace.runtime.projection_builds += 1
        geometry = state.geometry
        fitted = perf_counter()
        query = workspace.encoder.query(request.query)
        encoded = perf_counter()
        xy = geometry.transform(query)
        transformed = perf_counter()
        # Same exact scorer, tie rules and immutable row order as Meaning.
        hits = state.exact.search.index.search(query, len(state.records))
        pins.add(hits[0].record.occurrence_id)
        indices = {r.occurrence_id: i for i, r in enumerate(state.records)}
        shown = sample(list(indices), pins)
        points = []
        for rank, hit in enumerate(hits, 1):
            record = hit.record
            key = record.occurrence_id
            if key not in shown:
                continue
            doc = state.owners[record.source.file_id]
            points.append(
                MapPoint(
                    occurrence_id=key,
                    document_id=doc.id,
                    version=doc.version,
                    title=doc.title,
                    page_number=record.source.page_number,
                    source_start=record.source_start,
                    xy=geometry.positions[indices[key]].tolist(),
                    semantic_rank=rank,
                    cosine=hit.score,
                )
            )
        result = Projection(
            collection_revision=state.revision,
            snapshot_id=state.snapshot_id,
            model_revision=MANIFEST["revision"],
            count=len(hits),
            displayed=len(points),
            sampled=len(points) < len(hits),
            variance=geometry.shares.tolist(),
            retained=float(geometry.shares.sum()),
            query_xy=xy.tolist(),
            points=points,
            timing_ms={
                "fit": (fitted - start) * 1000 if fresh else 0,
                "encoding": (encoded - fitted) * 1000,
                "transform": (transformed - encoded) * 1000,
            },
        )
        if len(result.model_dump_json().encode()) > MAP_BYTES:
            raise Failure(413, "MAP_TOO_LARGE", "Map exceeds its response budget.")
    except Failure:
        raise
    except Exception:
        # A failed projection must never evict the working search index.
        state.geometry = None
        raise Failure(503, "MAP_UNAVAILABLE", "Could not compute the passage map.") from None
    workspace._check_revision(state)
    return result

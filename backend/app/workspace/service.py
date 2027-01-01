"""Single-worker workspace. SQLite commits first, indexes are disposable."""

import sys
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path
from time import perf_counter
from typing import TYPE_CHECKING
from uuid import uuid4

from app.ingestion import IngestionError, ProcessingConfig
from app.ingestion.files import FileLimits, SourceFile
from app.retrieval.evidence import Budget, Record, prepare
from app.retrieval.lexical import BM25
from app.retrieval.weights import tokenizer_budget

from .contracts import Mutation, Note, Runtime, SearchRequest, SearchResponse, Status, Summary
from .errors import Failure, unavailable
from .ranking import rank
from .sources import candidate, incompatible, restore
from .storage import Database

if TYPE_CHECKING:
    from numpy import ndarray

    from app.retrieval.comparison import CompareSearch
    from app.retrieval.hnsw import HNSWIndex
    from app.retrieval.projection import Geometry
    from app.retrieval.vectors import BuildStats


SEARCH_BYTES = 4 * 1024**2


@dataclass
class Snapshot:
    revision: int
    records: tuple[Record, ...]
    owners: dict[str, Summary]
    lexical: BM25
    matrix: "ndarray | None" = None
    stats: "BuildStats | None" = None
    exact: "CompareSearch | None" = None
    graph: "HNSWIndex | None" = None
    snapshot_id: str = field(default_factory=lambda: uuid4().hex)
    signature: str | None = None
    geometry: "Geometry | None" = None


class Workspace:
    def __init__(self, path: Path, limits: FileLimits):
        self.db = Database(path)
        self.limits = limits
        self.snapshot: Snapshot | None = None
        self.budget: Budget | None = None
        self.encoder = None
        self.runtime = Runtime()

    def _budget(self) -> Budget:
        if self.budget is None:
            try:
                self.budget = tokenizer_budget()
            except (ImportError, ValueError, OSError):
                raise Failure(
                    503, "TOKENIZER_UNAVAILABLE", "Verify the local tokenizer setup."
                ) from None
        return self.budget

    def _encoder(self):
        if self.encoder is None:
            try:
                import faiss
                from threadpoolctl import threadpool_info

                from app.retrieval.encoder import MiniLM

                faiss.omp_set_num_threads(1)
                encoder = MiniLM()
                pools = [p for p in threadpool_info() if p["internal_api"] == "openmp"]
                threads = faiss.omp_get_max_threads()
                if (
                    threads != 1
                    or (sys.platform == "darwin" and len(pools) != 1)
                    or any(p["num_threads"] != 1 for p in pools)
                ):
                    raise ValueError("Invalid native runtime.")
            except Exception:
                raise Failure(
                    503, "MODEL_UNAVAILABLE", "Check the offline model and launcher."
                ) from None
            self.encoder = encoder
            self.runtime.openmp_runtimes = len(pools)
            self.runtime.threads = threads
            self.runtime.encoder_initializations += 1
        return self.encoder

    def save(
        self,
        uid: str | None,
        expected: int | None,
        source: Note | SourceFile,
        config: ProcessingConfig,
    ) -> Mutation:
        uid = uid if uid is not None else uuid4().hex
        try:
            saved = candidate(uid, (expected or 0) + 1, source, config, self.limits, self._budget())
        except (IngestionError, Failure):
            raise
        except ValueError:
            raise Failure(
                422, "INVALID_DOCUMENT", "The source cannot be represented within the limits."
            ) from None
        result = self.db.save(saved, expected)
        self.snapshot = None
        return result

    def delete(self, uid: str, expected: int) -> Mutation:
        result = self.db.delete(uid, expected)
        self.snapshot = None
        return result

    def _current(self, revision: int) -> Snapshot | None:
        state = self.snapshot
        if state and (
            state.revision != revision
            or (state.signature and (not self.encoder or state.signature != self.encoder.signature))
        ):
            self.snapshot = None
        return self.snapshot

    def status(self) -> Status:
        counts = self.db.counts()
        state = self._current(counts["collection_revision"])
        exact = bool(state and state.exact)
        if self.encoder:
            self.runtime.document_calls = self.encoder.document_calls
            self.runtime.query_calls = self.encoder.query_calls
        return Status(
            enabled=True,
            snapshot_id=state.snapshot_id if state else None,
            **counts,
            indexed_revision=state.revision if state else None,
            ready={
                "lexical": state is not None,
                "semantic": exact,
                "hybrid": exact,
                "compare": exact,
                "hnsw": bool(state and state.graph),
            },
            runtime=self.runtime.model_copy(),
        )

    def _prepare(self) -> Snapshot:
        revision, saved = self.db.sources()
        pages = (page for doc in saved for page in restore(doc))
        records = prepare(pages, self._budget())
        owners = {doc.meta.summary.file_id: doc.meta.summary for doc in saved}
        counts = Counter(r.source.page_id for r in records)
        if (
            len(owners) != len(saved)
            or any(
                counts[page.page_id] != page.occurrences for doc in saved for page in doc.meta.pages
            )
            or sum(d.occurrences for d in owners.values()) != len(records)
        ):
            raise incompatible()
        return Snapshot(revision, records, owners, BM25(records))

    def _vectors(self, state):
        from app.retrieval.vectors import document_vectors

        state.matrix, state.stats = document_vectors(state.records, self.encoder)
        state.signature = self.encoder.signature
        self.runtime.vector_builds += 1

    def _build(self, state: Snapshot, index: str):
        if state.matrix is None:
            self._vectors(state)
        if index == "hnsw":
            if state.graph is None:
                from app.retrieval.hnsw import HNSWIndex

                state.graph = HNSWIndex(state.records, state.matrix)
                self.runtime.graph_builds += 1
        elif state.exact is None:
            from app.retrieval.comparison import CompareSearch
            from app.retrieval.index import ExactIndex, Search

            flat = ExactIndex(state.records, state.matrix)
            state.matrix = flat.rows
            search = Search((), self.encoder, flat, state.stats)
            state.exact = CompareSearch(search, lexical=state.lexical)
            self.runtime.exact_builds += 1

    def _check_revision(self, state: Snapshot):
        if self.db.revision() != state.revision:
            self.snapshot = None
            raise unavailable("REVISION_CHANGED")

    def search(self, request: SearchRequest) -> SearchResponse:
        try:
            self._budget().query(request.query)
        except ValueError:
            raise Failure(
                422, "INVALID_QUERY", "Use 1 to 256 recognizable tokens including special tokens."
            ) from None
        state = self._current(self.db.revision())
        try:
            started = perf_counter()
            if state is None:
                state = self._prepare()
                self._check_revision(state)
                self.snapshot = state
                self.runtime.snapshot_builds += 1
            prepared = perf_counter()
            neural = request.mode != "lexical" and bool(state.records)
            if neural:
                self._encoder()
            loaded = perf_counter()
            index_ms = document_ms = 0.0
            if neural and (state.graph if request.index == "hnsw" else state.exact) is None:
                encode = state.matrix is None
                self._build(state, request.index)
                index_ms = (perf_counter() - loaded) * 1000
                if encode:
                    document_ms = state.stats.encode_ms
                self._check_revision(state)
            built = perf_counter()
            result = rank(state, request, self.encoder)
            finished = perf_counter()
        except Failure:
            raise
        except Exception:
            # Fail closed. The next query will reconstruct only the committed collection.
            self.snapshot = None
            raise Failure(
                503, "INDEX_UNAVAILABLE", "Could not build or search this revision. Retry."
            ) from None
        result.timing_ms.update(
            prepare=(prepared - started) * 1000,
            encoder_init=(loaded - prepared) * 1000,
            index=index_ms,
            document_encoding=document_ms,
            ranking=(finished - built) * 1000,
        )
        if len(result.model_dump_json().encode()) > SEARCH_BYTES:
            raise Failure(413, "RESULT_TOO_LARGE", "Use fewer results or disable explanations.")
        self._check_revision(state)
        if request.save_history:
            result.history_id = self.db.remember(request, state.revision, result.returned)
        return result

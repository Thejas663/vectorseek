"""Strict inputs and typed public projections. No database or neural imports."""

from typing import Annotated, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.ingestion import ProcessingConfig, SourceDocument
from app.ingestion.documents import MAX_TEXT_CHARS, Contract
from app.ingestion.files.contracts import FileWarning
from app.retrieval.evidence import MAX_QUERY_CHARS, query_text
from app.retrieval.fusion import PRIMARY_ALPHA

MAX_HISTORY = 50
MAX_K = 20
Mode = Literal["lexical", "semantic", "hybrid", "compare"]


class Note(Contract):
    title: str = Field(min_length=1, max_length=200, examples=["Batting drill"])
    text: str = Field(
        min_length=1,
        max_length=MAX_TEXT_CHARS,
        repr=False,
        examples=["🏏 Keep the bat close to the front pad."],
    )
    config: ProcessingConfig = Field(default_factory=ProcessingConfig)

    @model_validator(mode="after")
    def validate_note(self) -> Self:
        SourceDocument(title=self.title, text=self.text)
        return self


class SearchRequest(Contract):
    model_config = ConfigDict(
        json_schema_extra={
            "examples": [
                {
                    "query": "What should I do with my bat when a delivery lands right by my toes?",
                    "mode": "semantic",
                    "top_k": 3,
                    "explain": True,
                    "save_history": False,
                }
            ]
        }
    )
    query: str = Field(
        max_length=MAX_QUERY_CHARS,
        repr=False,
        examples=["What should I do with my bat when a delivery lands right by my toes?"],
    )
    mode: Mode = "semantic"
    index: Literal["exact", "hnsw"] = "exact"
    top_k: int = Field(default=3, ge=1, le=MAX_K)
    alpha: float | None = Field(default=None, ge=0, le=1, allow_inf_nan=False)
    ef_search: int | None = Field(default=None, ge=1, le=8192)
    explain: bool = False
    save_history: bool = False

    @field_validator("query")
    @classmethod
    def valid_text(cls, value: str) -> str:
        return query_text(value)

    @model_validator(mode="after")
    def check_options(self) -> Self:
        if self.index == "hnsw" and self.mode != "semantic":
            raise ValueError("HNSW requires standalone semantic search.")
        if self.ef_search is not None and self.index != "hnsw":
            raise ValueError("ef_search requires HNSW.")
        if self.alpha is not None and self.mode not in ("hybrid", "compare"):
            raise ValueError("alpha requires hybrid or compare.")
        return self

    @property
    def weight(self) -> float:
        return PRIMARY_ALPHA if self.alpha is None else self.alpha


class Error(BaseModel):
    code: str
    message: str
    retry_after: int | None = None


class Summary(Contract):
    id: str
    version: int
    title: str
    filename: str | None
    kind: Literal["text", "txt", "markdown", "pdf"]
    file_id: str
    file_revision: str
    byte_size: int
    extractor_version: str
    processing_version: str
    page_count: int
    characters: int
    passages: int
    occurrences: int


class PageSummary(Contract):
    number: int
    page_id: str
    page_text_revision: str
    characters: int
    passages: int
    occurrences: int


class Detail(Summary):
    collection_revision: int
    config: ProcessingConfig
    pages: list[PageSummary]
    warnings: list[FileWarning]


class PageContent(PageSummary):
    document_id: str
    version: int
    file_revision: str
    text: str


class Documents(BaseModel):
    collection_revision: int
    total: int
    items: list[Summary]


class Mutation(BaseModel):
    id: str
    version: int
    collection_revision: int
    indexed_revision: int | None = None
    deleted: bool = False


class HistoryEntry(BaseModel):
    id: int
    created_at: str
    collection_revision: int
    request: SearchRequest
    returned: dict[str, int]


class History(BaseModel):
    total: int
    items: list[HistoryEntry]


class Removed(BaseModel):
    removed: int


class Runtime(BaseModel):
    projection_builds: int = 0
    encoder_initializations: int = 0
    snapshot_builds: int = 0
    vector_builds: int = 0
    exact_builds: int = 0
    graph_builds: int = 0
    document_calls: int = 0
    query_calls: int = 0
    openmp_runtimes: int | None = None
    threads: int | None = None


class Status(BaseModel):
    score_details: bool = True
    snapshot_id: str | None = None
    enabled: bool
    collection_revision: int
    indexed_revision: int | None
    documents: int
    characters: int
    occurrences: int
    history: int
    ready: dict[str, bool]
    runtime: Runtime


class Evidence(BaseModel):
    document_id: str
    version: int
    title: str
    filename: str | None
    file_id: str
    file_revision: str
    page_id: str
    page_number: int
    page_text_revision: str
    extractor_version: str
    processing_version: str
    passage_id: str
    child_id: str | None
    occurrence_id: str
    source_start: int
    source_end: int
    normalized_start: int
    normalized_end: int
    excerpt: str


class Term(BaseModel):
    term: str
    tf: int
    df: int
    idf: float
    contribution: float


class Explanation(BaseModel):
    lexical_rank: int | None = None
    semantic_rank: int | None = None
    hybrid_rank: int | None = None
    matches: list[Term] | None = None
    length: int | None = None
    bm25: float | None = None
    cosine: float | None = None
    lexical_normalized: float | None = None
    semantic_normalized: float | None = None
    lexical_weighted: float | None = None
    semantic_weighted: float | None = None
    sum: float | None = None


class Result(BaseModel):
    rank: int
    score: float
    score_type: Literal["bm25", "cosine", "hybrid"]
    evidence: Evidence
    explanation: Explanation | None = None


class Bounds(BaseModel):
    min: float
    max: float
    constant: bool


class SearchResponse(BaseModel):
    model_config = ConfigDict(allow_inf_nan=False)
    snapshot_id: str | None = None
    corpus_size: int | None = None
    collection_revision: int
    mode: Mode
    index: Literal["bm25", "exact", "hnsw"]
    alpha: float | None
    ef_search: int | None
    graph_m: int | None = None
    ef_construction: int | None = None
    model_revision: str | None = None
    analyzer: str | None = None
    k1: float | None = None
    b: float | None = None
    average_length: float | None = None
    requested: int
    returned: dict[str, int]
    warnings: list[str]
    rankings: dict[str, list[Result]]
    normalization: dict[str, Bounds] | None
    history_id: int | None = None
    timing_ms: dict[str, float]


OccurrenceId = Annotated[str, Field(min_length=1, max_length=128)]


class OccurrenceRequest(Contract):
    collection_revision: int = Field(ge=0)
    snapshot_id: str = Field(min_length=1, max_length=64)
    occurrence_id: OccurrenceId


class ProjectionRequest(OccurrenceRequest):
    query: str = Field(max_length=MAX_QUERY_CHARS, repr=False)
    include: list[OccurrenceId] = Field(default_factory=list, max_length=3 * MAX_K)

    @field_validator("query")
    @classmethod
    def valid_text(cls, value: str) -> str:
        return query_text(value)


class MapPoint(BaseModel):
    model_config = ConfigDict(allow_inf_nan=False)
    occurrence_id: str
    document_id: str
    version: int
    title: str
    page_number: int
    source_start: int
    xy: tuple[float, float]
    semantic_rank: int
    cosine: float


class Projection(BaseModel):
    model_config = ConfigDict(allow_inf_nan=False)
    method: Literal["pca"] = "pca"
    dimensions: Literal[384] = 384
    model_revision: str
    collection_revision: int
    snapshot_id: str
    count: int
    displayed: int
    sampled: bool
    variance: tuple[float, float]
    retained: float
    query_xy: tuple[float, float]
    points: list[MapPoint]
    timing_ms: dict[str, float]

"""Stateless orchestration for a single source or a bounded, in-memory batch."""

from collections.abc import Iterable
from dataclasses import dataclass
from typing import Literal

from .chunking import windows
from .documents import (
    MAX_COLLECTION_CHARS,
    MAX_DOCUMENTS,
    IngestionError,
    IngestionResult,
    IngestionWarning,
    Passage,
    ProcessingConfig,
    SourceDocument,
    identifier,
)
from .normalization import normalize

DEFAULT_CONFIG = ProcessingConfig()


def ingest(source: SourceDocument, config: ProcessingConfig = DEFAULT_CONFIG) -> IngestionResult:
    revision = source.revision
    document_id = source.document_id(revision)
    normalized = normalize(source)
    passages: list[Passage] = []
    warnings: list[IngestionWarning] = []
    if source.source_id is None and source.source_ref is None:
        warnings.append(
            IngestionWarning(
                code="anonymous_source",
                message="Supply a source ID or reference to keep identity across edits.",
            )
        )

    hard_split = False
    for ordinal, (start, end) in enumerate(windows(normalized.text, config)):
        original_start, original_end = normalized.source_span(start, end)
        if end < len(normalized.text) and not normalized.text[end].isspace():
            hard_split = True
        passages.append(
            Passage(
                passage_id=identifier(
                    "psg", document_id, revision, config.version, ordinal, start, end
                ),
                document_id=document_id,
                revision=revision,
                ordinal=ordinal,
                text=normalized.text[start:end],
                source_start=original_start,
                source_end=original_end,
                normalized_start=start,
                normalized_end=end,
                page_number=source.page_number,
                processing_version=config.version,
            )
        )

    if hard_split:
        warnings.append(
            IngestionWarning(
                code="hard_split",
                message="At least one boundary falls inside an unbroken sequence of characters.",
            )
        )
    return IngestionResult(
        document_id=document_id,
        revision=revision,
        title=source.title,
        source_id=source.source_id,
        source_type=source.source_type,
        source_ref=source.source_ref,
        page_number=source.page_number,
        config=config,
        original_char_count=len(source.text),
        normalized_char_count=len(normalized.text),
        passages=tuple(passages),
        warnings=tuple(warnings),
    )


@dataclass(frozen=True, slots=True)
class CollectionEntry:
    source: SourceDocument
    status: Literal["accepted", "new_revision", "duplicate"]
    result: IngestionResult | None
    duplicate_of: int | None = None


def ingest_collection(
    sources: Iterable[SourceDocument], config: ProcessingConfig = DEFAULT_CONFIG
) -> tuple[CollectionEntry, ...]:
    entries: list[CollectionEntry] = []
    seen: dict[str, dict[str, int]] = {}
    total = 0
    for index, source in enumerate(sources):
        total += len(source.text)
        if index >= MAX_DOCUMENTS or total > MAX_COLLECTION_CHARS:
            raise IngestionError(
                "collection_limit", "Collection exceeds document or character limit"
            )
        revision = source.revision
        revisions = seen.setdefault(source.document_id(revision), {})
        if revision in revisions:
            entries.append(CollectionEntry(source, "duplicate", None, revisions[revision]))
            continue
        result = ingest(source, config)
        entries.append(CollectionEntry(source, "new_revision" if revisions else "accepted", result))
        revisions[revision] = index
    return tuple(entries)

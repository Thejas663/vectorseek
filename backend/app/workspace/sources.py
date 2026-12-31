"""Reconstruct page-local ingestion from stored text, never from a client path."""

from collections import Counter
from dataclasses import dataclass
from hashlib import sha256

from app.ingestion import ProcessingConfig
from app.ingestion.documents import Contract, identifier, text_revision
from app.ingestion.files import FileLimits, FilePreview, SourceFile, ingest_file
from app.ingestion.files.contracts import FileWarning
from app.ingestion.files.extraction import Extraction
from app.ingestion.files.pipeline import process_pages
from app.retrieval.evidence import OVERLAP, Budget, Page, file_pages, prepare
from app.retrieval.weights import MANIFEST

from .contracts import Note, PageSummary, Summary
from .errors import Failure

WINDOWS = f"windows-v1:{MANIFEST['revision']}:256:{OVERLAP}"


class Metadata(Contract):
    summary: Summary
    limits: FileLimits
    config: ProcessingConfig
    pages: list[PageSummary]
    warnings: list[FileWarning]
    window_policy: str


@dataclass(frozen=True)
class Saved:
    meta: Metadata
    texts: tuple[str, ...]


def incompatible() -> Failure:
    return Failure(503, "SOURCE_MISMATCH", "Stored evidence could not be reconstructed.")


def _note(uid: str, note: Note, limits: FileLimits) -> FilePreview:
    data = note.text.encode()
    extraction = Extraction(
        identifier("file", "source", uid),
        sha256(data).hexdigest(),
        "note.txt",
        note.title,
        "txt",
        len(data),
        "utf8-verbatim-v1",
        limits,
        (note.text,),
    )
    return process_pages(extraction, note.config)


def candidate(
    uid: str,
    version: int,
    source: Note | SourceFile,
    config: ProcessingConfig,
    limits: FileLimits,
    budget: Budget,
) -> Saved:
    if isinstance(source, Note):
        preview = _note(uid, source, limits)
        kind, filename = "text", None
    else:
        preview = ingest_file(source.model_copy(update={"source_id": uid}), config, limits)
        kind, filename = preview.file_type, preview.filename
    records = prepare(file_pages(preview), budget)
    counts = Counter(r.source.page_number for r in records)
    pages = [
        PageSummary(
            number=p.page_number,
            page_id=p.page_id,
            page_text_revision=p.page_text_revision,
            characters=p.extracted_char_count,
            passages=len(p.passages),
            occurrences=counts[p.page_number],
        )
        for p in preview.pages
    ]
    summary = Summary(
        id=uid,
        version=version,
        title=preview.title,
        filename=filename,
        kind=kind,
        file_id=preview.file_id,
        file_revision=preview.file_revision,
        byte_size=preview.byte_size,
        extractor_version=preview.extractor_version,
        processing_version=preview.config.version,
        page_count=preview.page_count,
        characters=preview.extracted_char_count,
        passages=preview.passage_count,
        occurrences=len(records),
    )
    meta = Metadata(
        summary=summary,
        limits=limits,
        config=preview.config,
        pages=pages,
        warnings=list(preview.warnings),
        window_policy=WINDOWS,
    )
    return Saved(meta, tuple(p.extracted_text for p in preview.pages))


def restore(saved: Saved) -> tuple[Page, ...]:
    meta = saved.meta
    doc = meta.summary
    if (
        meta.window_policy != WINDOWS
        or doc.processing_version != meta.config.version
        or doc.file_id != identifier("file", "source", doc.id)
        or len(saved.texts) != doc.page_count
        or len(meta.pages) != doc.page_count
    ):
        raise incompatible()
    for p, text in zip(meta.pages, saved.texts, strict=True):
        if len(text) != p.characters or text_revision(text) != p.page_text_revision:
            raise incompatible()
    extraction = Extraction(
        doc.file_id,
        doc.file_revision,
        doc.filename or "note.txt",
        doc.title,
        "txt" if doc.kind == "text" else doc.kind,
        doc.byte_size,
        doc.extractor_version,
        meta.limits,
        saved.texts,
    )
    preview = process_pages(extraction, meta.config)
    if list(preview.warnings) != meta.warnings or any(
        p.page_id != stored.page_id
        or p.page_number != stored.number
        or len(p.passages) != stored.passages
        for p, stored in zip(preview.pages, meta.pages, strict=True)
    ):
        raise incompatible()
    return file_pages(preview)

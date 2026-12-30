"""Attach file provenance to the existing one-document-per-page engine."""

from ..documents import (
    IngestionError,
    ProcessingConfig,
    SourceDocument,
    source_document_id,
    text_revision,
)
from ..pipeline import DEFAULT_CONFIG, ingest
from .contracts import (
    DEFAULT_LIMITS,
    ExtractedPage,
    FileError,
    FileLimits,
    FilePassage,
    FilePreview,
    FileWarning,
    SourceFile,
)
from .extraction import Extraction, extract_file


def process_pages(file: Extraction, config: ProcessingConfig = DEFAULT_CONFIG) -> FilePreview:
    pages: list[ExtractedPage] = []
    warnings: list[FileWarning] = []
    count = 0
    for number, text in enumerate(file.texts, 1):
        passages: tuple[FilePassage, ...] = ()
        normalized_count = 0
        if text.removeprefix("\ufeff").strip():
            source = SourceDocument(
                source_id=file.file_id, title=file.title, text=text, page_number=number
            )
            try:
                result = ingest(source, config)
            except IngestionError as exc:
                code = (
                    "PASSAGE_LIMIT_EXCEEDED"
                    if exc.code == "passage_limit"
                    else "EXPANSION_LIMIT_EXCEEDED"
                )
                raise FileError(code, str(exc)) from None
            count += result.passage_count
            if count > file.limits.max_passages:
                raise FileError("PASSAGE_LIMIT_EXCEEDED", "Too many passages across pages.")
            page_id, revision = result.document_id, result.revision
            normalized_count = result.normalized_char_count
            passages = tuple(
                FilePassage(**dict(passage), file_id=file.file_id, file_revision=file.file_revision)
                for passage in result.passages
            )
            warnings.extend(
                FileWarning(page_number=number, code=warning.code, message=warning.message)
                for warning in result.warnings
            )
        else:
            page_id = source_document_id(file.file_id, number)
            revision = text_revision(text)
            warnings.append(
                FileWarning(
                    page_number=number,
                    code="NO_EXTRACTABLE_TEXT_ON_PAGE",
                    message="This page has no extractable text. OCR is unavailable.",
                )
            )
        pages.append(
            ExtractedPage(
                file_id=file.file_id,
                file_revision=file.file_revision,
                page_id=page_id,
                page_number=number,
                page_text_revision=revision,
                extractor_version=file.extractor_version,
                extracted_text=text,
                status="extracted" if passages else "no_text",
                normalized_char_count=normalized_count,
                passages=passages,
            )
        )
    return FilePreview(
        file_id=file.file_id,
        file_revision=file.file_revision,
        filename=file.filename,
        title=file.title,
        file_type=file.file_type,
        byte_size=file.byte_size,
        extractor_version=file.extractor_version,
        limits=file.limits,
        config=config,
        pages=tuple(pages),
        warnings=tuple(warnings),
    )


def ingest_file(
    source: SourceFile,
    config: ProcessingConfig = DEFAULT_CONFIG,
    limits: FileLimits = DEFAULT_LIMITS,
) -> FilePreview:
    return process_pages(extract_file(source, limits), config)

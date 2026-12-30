"""Immutable inputs, resource policy and page-local preview results."""

from typing import Literal

from pydantic import Field, computed_field, field_validator

from ..documents import (
    MAX_COLLECTION_CHARS,
    MAX_TEXT_CHARS,
    Contract,
    DocumentRevision,
    IngestionError,
    Passage,
    ProcessingConfig,
    SourceDocument,
)


class FileError(IngestionError):
    """Only public, input-independent messages may cross this boundary."""


class FileLimits(Contract):
    """Deployments can lower the local preview ceilings."""

    max_file_bytes: int = Field(default=5 * 1024**2, ge=1, le=5 * 1024**2)
    max_pages: int = Field(default=30, ge=1, le=30)
    max_page_chars: int = Field(default=MAX_TEXT_CHARS, ge=1, le=MAX_TEXT_CHARS)
    max_total_chars: int = Field(default=MAX_COLLECTION_CHARS, ge=1, le=MAX_COLLECTION_CHARS)
    max_filename_chars: int = Field(default=200, ge=1, le=200)
    max_passages: int = Field(default=2048, ge=1, le=2048)
    max_response_bytes: int = Field(default=8 * 1024**2, ge=1, le=8 * 1024**2)

    @property
    def max_request_bytes(self) -> int:
        return self.max_file_bytes + 64 * 1024


DEFAULT_LIMITS = FileLimits()
type FileType = Literal["pdf", "txt", "markdown"]


class SourceFile(Contract):
    filename: str
    data: bytes = Field(repr=False, exclude=True)
    media_type: str | None = None
    title: str | None = Field(default=None, min_length=1, max_length=200)
    source_id: str | None = Field(default=None, min_length=1, max_length=128)

    @field_validator("source_id", "title")
    @classmethod
    def validate_metadata(cls, value: str | None) -> str | None:
        return SourceDocument.validate_metadata(value)


class FileWarning(Contract):
    page_number: int
    code: Literal["NO_EXTRACTABLE_TEXT_ON_PAGE", "hard_split"]
    message: str


class FilePassage(Passage):
    """document_id and revision identify the page and its extracted text."""

    page_number: int
    file_id: str
    file_revision: DocumentRevision


class ExtractedPage(Contract):
    file_id: str
    file_revision: DocumentRevision
    page_id: str
    page_number: int
    page_text_revision: DocumentRevision
    extractor_version: str
    extracted_text: str = Field(repr=False)
    status: Literal["extracted", "no_text"]
    normalized_char_count: int
    passages: tuple[FilePassage, ...]

    @computed_field
    @property
    def extracted_char_count(self) -> int:
        return len(self.extracted_text)


class FilePreview(Contract):
    file_id: str
    file_revision: DocumentRevision
    filename: str
    title: str
    file_type: FileType
    byte_size: int
    extractor_version: str
    limits: FileLimits
    config: ProcessingConfig
    pages: tuple[ExtractedPage, ...]
    warnings: tuple[FileWarning, ...]

    @computed_field
    @property
    def page_count(self) -> int:
        return len(self.pages)

    @computed_field
    @property
    def pages_with_text(self) -> int:
        return sum(page.status == "extracted" for page in self.pages)

    @computed_field
    @property
    def extracted_char_count(self) -> int:
        return sum(page.extracted_char_count for page in self.pages)

    @computed_field
    @property
    def normalized_char_count(self) -> int:
        return sum(page.normalized_char_count for page in self.pages)

    @computed_field
    @property
    def passage_count(self) -> int:
        return sum(len(page.passages) for page in self.pages)

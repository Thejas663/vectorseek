"""Immutable plain-text inputs and outputs. No HTTP or storage dependencies."""

import hashlib
import json
import re
from typing import Annotated, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, computed_field, field_validator, model_validator

MAX_TEXT_CHARS = 100_000
MAX_CHUNK_CHARS = 4096
MAX_PASSAGES = 1024
MAX_DOCUMENTS = 32
MAX_COLLECTION_CHARS = 500_000
# Allow tabs, LF and CR in text. Surrogates cannot be encoded as UTF-8.
_UNSUPPORTED = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f-\x9f\ud800-\udfff]")
DocumentRevision = Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]


class IngestionError(ValueError):
    """A bounded, public explanation of why processing could not finish."""

    def __init__(self, code: str, message: str):
        self.code = code
        super().__init__(message)


class Contract(BaseModel):
    model_config = ConfigDict(frozen=True, strict=True, extra="forbid", hide_input_in_errors=True)


def validate_characters(value: str) -> None:
    if _UNSUPPORTED.search(value) or value.find("\ufeff", 1) != -1:
        raise ValueError("Unsupported control, surrogate or misplaced BOM")


def text_revision(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def source_document_id(source_id: str, page_number: int | None) -> str:
    return identifier("doc", "source", source_id, page_number)


class SourceDocument(Contract):
    title: str = Field(min_length=1, max_length=200)
    text: str = Field(min_length=1, max_length=MAX_TEXT_CHARS, repr=False)
    source_id: str | None = Field(default=None, min_length=1, max_length=128)
    source_type: Literal["plain_text"] = "plain_text"
    source_ref: str | None = Field(default=None, min_length=1, max_length=512)
    page_number: int | None = Field(default=None, ge=1, le=1_000_000)

    @field_validator("source_id", "source_ref", "title")
    @classmethod
    def validate_metadata(cls, value: str | None) -> str | None:
        if value is not None and (
            not value.strip()
            or value != value.strip()
            or _UNSUPPORTED.search(value)
            or any(char in value for char in "\r\n\t\ufeff\u2028\u2029")
        ):
            raise ValueError("Use nonblank single-line metadata without surrounding whitespace")
        return value

    @field_validator("text")
    @classmethod
    def validate_text(cls, value: str) -> str:
        validate_characters(value)
        if not value.removeprefix("\ufeff").strip():
            raise ValueError("Text must contain non-whitespace content")
        return value

    @property
    def revision(self) -> str:
        return text_revision(self.text)

    def document_id(self, revision: str) -> str:
        if self.source_id is not None:
            return source_document_id(self.source_id, self.page_number)
        elif self.source_ref is not None:
            key = ("reference", self.source_ref)
        else:
            key = ("anonymous", self.title, revision)
        return identifier("doc", *key, self.page_number)


def identifier(kind: str, *parts: str | int | None) -> str:
    encoded = json.dumps(parts, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    return f"{kind}_{hashlib.sha256(encoded).hexdigest()}"


class ProcessingConfig(Contract):
    max_chunk_chars: int = Field(default=600, ge=1, le=MAX_CHUNK_CHARS)
    overlap_chars: int = Field(default=100, ge=0, le=MAX_CHUNK_CHARS // 2)

    @model_validator(mode="after")
    def check_overlap(self) -> Self:
        if self.overlap_chars * 2 > self.max_chunk_chars:
            raise ValueError("Overlap must be at most half of max_chunk_chars")
        return self

    @computed_field
    @property
    def version(self) -> str:
        return f"char-v1:{self.max_chunk_chars}:{self.overlap_chars}"


class Passage(Contract):
    passage_id: str
    document_id: str
    revision: DocumentRevision
    ordinal: int
    text: str = Field(repr=False)
    source_start: int
    source_end: int
    normalized_start: int
    normalized_end: int
    page_number: int | None
    processing_version: str

    @computed_field
    @property
    def char_count(self) -> int:
        return len(self.text)


class IngestionWarning(Contract):
    code: Literal["anonymous_source", "hard_split"]
    message: str


class IngestionResult(Contract):
    document_id: str
    revision: DocumentRevision
    title: str
    source_id: str | None
    source_type: Literal["plain_text"]
    source_ref: str | None
    page_number: int | None
    config: ProcessingConfig
    original_char_count: int
    normalized_char_count: int
    passages: tuple[Passage, ...]
    warnings: tuple[IngestionWarning, ...]

    @computed_field
    @property
    def passage_count(self) -> int:
        return len(self.passages)

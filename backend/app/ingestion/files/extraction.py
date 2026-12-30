"""Validate display metadata and extract exact, ordered source strings."""

import re
from dataclasses import dataclass, field
from hashlib import sha256

from ..documents import SourceDocument, identifier, validate_characters
from .contracts import DEFAULT_LIMITS, FileError, FileLimits, FileType, SourceFile
from .pdf import PDF_VERSION, pdf_pages


@dataclass(frozen=True, slots=True)
class Extraction:
    file_id: str
    file_revision: str
    filename: str
    title: str
    file_type: FileType
    byte_size: int
    extractor_version: str
    limits: FileLimits
    texts: tuple[str, ...] = field(repr=False)


def _detect(source: SourceFile, limits: FileLimits) -> FileType:
    name = source.filename
    try:
        SourceDocument.validate_metadata(name)
        if (
            len(name) > limits.max_filename_chars
            or re.search(r"[/\\:]|%(?:[01][0-9a-f]|2e|2f|5c|7f)", name, re.I)
            or not name.rpartition(".")[0].strip(". ")
        ):
            raise ValueError
    except ValueError:
        raise FileError(
            "INVALID_FILENAME", "Use a plain filename with a supported extension."
        ) from None

    kind: FileType
    match name.rpartition(".")[2].lower():
        case "pdf":
            kind, allowed = "pdf", ("application/pdf",)
        case "txt":
            kind, allowed = "txt", ("text/plain",)
        case "md" | "markdown":
            kind, allowed = "markdown", ("text/markdown", "text/plain", "text/x-markdown")
        case _:
            raise FileError("UNSUPPORTED_FILE_TYPE", "Use a PDF, UTF-8 TXT or Markdown file.")

    data = source.data
    mime, *params = (source.media_type or "").lower().split(";")
    mime = mime.strip()
    charsets = [
        value.strip().strip('"')
        for param in params
        for key, _, value in [param.partition("=")]
        if key.strip() == "charset"
    ]
    pdf_header = data.startswith(b"%PDF-")
    if (
        mime not in (*allowed, "", "application/octet-stream")
        or (source.media_type is not None and not mime)
        or any(charset not in ("utf-8", "utf8") for charset in charsets)
        or (kind == "pdf") != pdf_header
        or (kind != "pdf" and data.removeprefix(b"\xef\xbb\xbf").lstrip().startswith(b"%PDF-"))
        or data.startswith((b"PK\x03\x04", b"\x89PNG", b"\xff\xd8\xff", b"GIF89a", b"\x1f\x8b"))
    ):
        raise FileError("UNSUPPORTED_FILE_TYPE", "File content, type and extension must agree.")
    return kind


def extract_file(source: SourceFile, limits: FileLimits = DEFAULT_LIMITS) -> Extraction:
    data = source.data
    if not data:
        raise FileError("EMPTY_FILE", "The uploaded file is empty.")
    if len(data) > limits.max_file_bytes:
        raise FileError("FILE_TOO_LARGE", "The file exceeds the byte limit.")
    kind = _detect(source, limits)
    if kind == "pdf":
        texts = pdf_pages(data, limits)
        version = PDF_VERSION
    else:
        try:
            # Keep a leading BOM and CRLF in the same coordinate system as the caller.
            text = data.decode("utf-8")
        except UnicodeDecodeError:
            raise FileError("INVALID_TEXT_ENCODING", "Supply strict UTF-8 text.") from None
        if len(text) > min(limits.max_page_chars, limits.max_total_chars):
            raise FileError("EXTRACTED_TEXT_LIMIT_EXCEEDED", "Too much decoded text.")
        texts = (text,)
        version = "utf8-verbatim-v1"

    try:
        for text in texts:
            validate_characters(text)
    except ValueError:
        raise FileError(
            "INVALID_TEXT", "Unsupported controls or misplaced byte order mark."
        ) from None
    if not any(text.removeprefix("\ufeff").strip() for text in texts):
        raise FileError("NO_EXTRACTABLE_TEXT", "No extractable text. OCR is unavailable.")

    revision = sha256(data).hexdigest()
    file_id = (
        identifier("file", "source", source.source_id)
        if source.source_id is not None
        else identifier("file", "bytes", revision)
    )
    return Extraction(
        file_id,
        revision,
        source.filename,
        source.title or source.filename,
        kind,
        len(data),
        version,
        limits,
        texts,
    )

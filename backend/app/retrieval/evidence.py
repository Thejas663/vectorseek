"""Translate immutable ingestion results to encoder-sized occurrences."""

from collections.abc import Callable, Iterable, Iterator
from dataclasses import dataclass, field

from app.ingestion import ProcessingConfig, SourceDocument, ingest
from app.ingestion.documents import Passage, identifier, validate_characters
from app.ingestion.files import FilePreview
from app.ingestion.files.contracts import FilePassage
from app.ingestion.normalization import normalize
from app.ingestion.pipeline import DEFAULT_CONFIG

MAX_QUERY_CHARS = 4096
MAX_RECORDS = 8192
OVERLAP = 16


@dataclass(frozen=True)
class Source:
    page_id: str
    page_text_revision: str
    page_number: int | None
    title: str
    filename: str | None = None
    file_id: str | None = None
    file_revision: str | None = None
    extractor_version: str | None = None


@dataclass(frozen=True)
class Page:
    source: Source
    original: str = field(repr=False)
    passages: tuple[Passage, ...]
    warnings: tuple[str, ...]


def file_pages(preview: FilePreview) -> tuple[Page, ...]:
    """Keep every physical page, even a page contributing zero vectors."""
    return tuple(
        Page(
            Source(
                p.page_id,
                p.page_text_revision,
                p.page_number,
                preview.title,
                preview.filename,
                p.file_id,
                p.file_revision,
                p.extractor_version,
            ),
            p.extracted_text,
            p.passages,
            tuple(w.code for w in preview.warnings if w.page_number == p.page_number),
        )
        for p in preview.pages
    )


def document_page(doc: SourceDocument, config: ProcessingConfig = DEFAULT_CONFIG) -> Page:
    result = ingest(doc, config)
    return Page(
        Source(result.document_id, result.revision, doc.page_number, doc.title),
        doc.text,
        result.passages,
        tuple(w.code for w in result.warnings),
    )


@dataclass(frozen=True)
class Tokens:
    count: int  # Includes special tokens.
    offsets: tuple[tuple[int, int], ...]  # Content only, in Python code points.
    unknown: int = 0


def query_text(value: str) -> str:
    if not isinstance(value, str) or len(value) > MAX_QUERY_CHARS:
        raise ValueError(f"Use a text query of at most {MAX_QUERY_CHARS} characters.")
    validate_characters(value)
    value = value.removeprefix("\ufeff").strip()
    if not value:
        raise ValueError("Enter a nonblank query.")
    return value


@dataclass(frozen=True)
class Budget:
    tokenize: Callable[[str], Tokens]
    limit: int

    def query(self, value: str) -> str:
        value = query_text(value)
        tokens = self.tokenize(value)
        if not tokens.offsets:
            raise ValueError("Enter a query with at least one recognizable token.")
        if tokens.count > self.limit:
            raise ValueError(
                f"Query needs {tokens.count} tokens including special tokens. "
                f"Shorten it to at most {self.limit}."
            )
        return value

    def windows(self, text: str) -> Iterator[tuple[int, int, Tokens]]:
        """Cut at token boundaries, retokenizing each candidate in its new context."""
        start = previous_end = 0
        while start < len(text):
            rest = text[start:]
            end = len(rest)
            tokens = self.tokenize(rest)
            while tokens.count > self.limit:
                capacity = self.limit - (tokens.count - len(tokens.offsets))
                if capacity < 1:
                    raise ValueError("Token limit leaves no room for content.")
                # The first excluded token determines the cut. Keep intervening
                # code points, including combining marks the tokenizer ignores.
                cut = tokens.offsets[capacity][0]
                if not 0 < cut < end:
                    raise ValueError("Tokenizer returned a non-progressing boundary.")
                end = len(rest[:cut].rstrip())
                tokens = self.tokenize(rest[:end])
            if not tokens.offsets or start + end <= previous_end:
                raise ValueError("Cannot represent the entire passage within the token limit.")
            previous_end = start + end
            yield start, previous_end, tokens
            if previous_end == len(text):
                break
            overlap = min(OVERLAP, len(tokens.offsets) // 4)
            advance = tokens.offsets[-overlap][0] if overlap else end
            start += advance if 0 < advance < end else end
            while start < len(text) and text[start].isspace():
                start += 1


@dataclass(frozen=True)
class Record:
    occurrence_id: str
    source: Source
    passage_id: str
    child_id: str | None
    ordinal: int
    processing_version: str
    normalized_start: int
    normalized_end: int
    source_start: int
    source_end: int
    token_count: int
    unknown_tokens: int
    text: str = field(repr=False)
    excerpt: str = field(repr=False)


@dataclass(frozen=True)
class Hit:
    record: Record
    score: float


def check_k(k: int) -> None:
    if type(k) is not int or k < 1:
        raise ValueError("top-k must be a positive integer.")


def prepare(pages: Iterable[Page], budget: Budget) -> tuple[Record, ...]:
    records = []
    seen = set()
    for page in pages:
        if not page.passages:
            continue
        source = page.source
        doc = SourceDocument(title=source.title, text=page.original)
        normalized = normalize(doc)
        if doc.revision != source.page_text_revision:
            raise ValueError("Page revision does not match its source.")
        for p in page.passages:
            if isinstance(p, FilePassage) and (
                p.file_id != source.file_id or p.file_revision != source.file_revision
            ):
                raise ValueError("Passage belongs to a different file revision.")
            if (
                p.document_id != source.page_id
                or p.revision != source.page_text_revision
                or p.page_number != source.page_number
                or normalized.text[p.normalized_start : p.normalized_end] != p.text
            ):
                raise ValueError("Passage does not belong to this source span.")
            for left, right, tokens in budget.windows(p.text):
                a, b = p.normalized_start + left, p.normalized_start + right
                x, y = normalized.source_span(a, b)
                text, raw = p.text[left:right], page.original[x:y]
                rebuilt = normalize(SourceDocument(title=source.title, text=raw)).text
                if not p.source_start <= x < y <= p.source_end or rebuilt != text:
                    raise ValueError("Passage evidence could not be reconstructed.")
                child = None
                if left or right < len(p.text):
                    child = identifier("child", p.passage_id, a, b)
                key = identifier(
                    "occ",
                    source.file_id,
                    source.file_revision,
                    source.extractor_version,
                    child or p.passage_id,
                )
                if key in seen:
                    raise ValueError("Duplicate occurrence. Use separate source IDs for copies.")
                if len(records) >= MAX_RECORDS:
                    raise ValueError("Too many retrieval records. Use a smaller document.")
                seen.add(key)
                records.append(
                    Record(
                        key,
                        source,
                        p.passage_id,
                        child,
                        p.ordinal,
                        p.processing_version,
                        a,
                        b,
                        x,
                        y,
                        tokens.count,
                        tokens.unknown,
                        text,
                        raw,
                    )
                )
    return tuple(records)

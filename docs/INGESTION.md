# Plain-text ingestion · Phase 02A

A caller supplies Unicode text and keeps the original. VectorSeek returns a deterministic passage set with source spans. The Python package has no HTTP, database, model or filesystem dependency. Preview requests do not retain submissions.

[File ingestion](FILE_INGESTION.md) uses this contract once per text-bearing page. In that context `source_id` is the parent file ID, `document_id` is the page ID and `revision` fingerprints the extracted page text. Keep the separate raw file revision for attribution. The original JSON endpoint and its limits are unchanged.

```mermaid
flowchart LR
    A[Validate source and config] --> B[Identify source and hash raw UTF-8]
    B --> C[Normalize and record source positions]
    C --> D[Choose bounded passage windows]
    D --> E[Map spans and assign passage IDs]
    E --> F[Return passages and warnings]
```

## Try it

From the repository root, run the original [cricket collection](../backend/examples/cricket) without a server.

```sh
./scripts/demo-ingestion.sh
./scripts/demo-ingestion.sh --repeat-first --json
./scripts/demo-ingestion.sh --benchmark
```

The default run processes 12 notes containing 5,828 original and 5,815 normalized code points. It returns 15 passages. Repeating the first note produces one duplicate without increasing the processed totals. The first passage of the death-over note maps normalized `[0, 532)` to original `[0, 533)`. Two spaces after “partner.” became one.

Run the Python interface from `backend/` using the project interpreter.

```python
from app.ingestion import ProcessingConfig, SourceDocument, ingest
from app.ingestion.normalization import normalize

source = SourceDocument(title="Calling", source_id="cricket-001",
                        text="Call early.\r\n\r\nRun   hard.")
result = ingest(source, ProcessingConfig())
passage = result.passages[0]
original = source.text[passage.source_start:passage.source_end]
assert normalize(SourceDocument(title="Excerpt", text=original)).text == passage.text
```

## Contracts and identity

Inputs and results are frozen Pydantic models. Configuration accepts strict integers. Unknown properties are rejected.

| Object | Fields and behavior |
| --- | --- |
| SourceDocument | Required single-line title (1–200) and text. Optional source_id (1–128), source_ref (1–512), page_number (1–1,000,000). The only source_type is plain_text. Metadata must be nonblank with no surrounding whitespace. |
| Document revision | Lowercase SHA-256 hex digest of the original text encoded as UTF-8. Whitespace, line endings and a leading BOM affect the revision. Metadata changes alone do not. |
| ProcessingConfig | max_chunk_chars and overlap_chars. The computed version includes the algorithm and both settings, initially `char-v1:600:100`. Bump the algorithm version if normalization or boundary policy changes. |
| NormalizedDocument | Transient normalized text and a compact array of original code-point positions. The map is discarded after passage construction. |
| Passage | passage_id, document_id, revision, zero-based ordinal, text, both pairs of offsets, page_number, processing_version and computed char_count. |
| IngestionResult | Source metadata, document_id, revision, effective config, original and normalized counts, ordered passages, computed passage_count and warnings. Neither full text is copied into a separate response field. |
| IngestionWarning | A code and message for anonymous identity or a hard split. A warning describes an otherwise complete result. |

The identifier function hashes the UTF-8 encoding of a compact JSON array with no ASCII escaping. A prefix distinguishes document and passage IDs. JSON framing prevents ambiguous string concatenation.

- **Document** — Choose the first applicable tuple, then append the page number or JSON null. Use `["source", source_id]`, `["reference", source_ref]` or `["anonymous", title, revision]`. Prefix the digest with `doc_`. A page is an independent text unit in this version. Choose logical, portable IDs instead of machine paths.
- **Passage** — Hash `[document_id, revision, config.version, ordinal, normalized_start, normalized_end]` and prefix with `psg_`. Identical passages at different positions remain distinct. Changing configuration invalidates derived IDs even if the boundaries happen to agree.
- **Implications** — Different explicit IDs keep identical text separate. A stable key survives a content edit. For an anonymous submission, changing the title or raw text produces a new identity. Anonymous sources with identical titles and text on the same page cannot be distinguished. Supply a key when provenance matters.

Future storage candidates include the original revision, title, source key, reference, page, processing version, passage IDs and spans. Counts and normalized text can be derived. Passage text may be cached for retrieval. No storage layer exists yet.

### Collections

`ingest_collection(sources, config)` returns one entry per submission, in order, under one configuration. The first document ID is `accepted`. Another revision under that ID is `new_revision` and receives a complete result. A repeated ID and revision is a `duplicate`. The entry keeps its own source metadata, returns no second result and points to the first matching zero-based index via `duplicate_of`. This applies even when an explicit ID has an updated title or reference. Use distinct keys for distinct sources.

Duplicate tracking ends when the call returns. Failure raises an exception before the caller receives any partial collection. The API processes just one source and never shares a duplicate registry across requests.

## Normalization and coordinates

1. Accept an optional single leading U+FEFF. Reject misplaced BOMs, unpaired surrogates and C0/C1 controls other than tab, LF and CR. Reject empty and whitespace-only text.
2. Trim exterior whitespace. Replace each interior whitespace run without a line break with one space. CRLF is one break. LF, CR and U+2028 also count as breaks. Emit one LF for a single break, two for multiple breaks or U+2029.
3. Preserve all other code points, including case, combining marks, Kannada, Hindi, emoji, punctuation, decimals and scores such as 187/5. No case folding, Unicode composition, stemming or stop-word filtering occurs. Repeating normalization leaves the text unchanged.

All intervals are **zero-based half-open Unicode code-point offsets**. The scan records positions as it consumes source runs. For a trimmed normalized passage `[a, b)`, the original interval is `[positions[a], positions[b - 1] + 1)`. This preserves interior whitespace and locates repeated text without searching for its first occurrence. Exterior separators belong to neither trimmed passage. Use the original text of the matching revision to recover the literal source.

For example, the second passage in `"\ufeff  🏏  ಓಟ\r\n\r\n🏏\tಓಟ\r\r🏏 ಓಟ   "` with window 4 and overlap 0 has original span `[12, 16)`. The slice is `"🏏\tಓಟ"` and normalizes to `"🏏 ಓಟ"`.

JavaScript indexes strings in UTF-16 code units. An emoji such as 🏏 occupies two units and one code point. For a single excerpt use `Array.from(original).slice(start, end).join("")`. For multiple highlights build a code-point-to-UTF-16 boundary table once by iterating with `for...of` and accumulating each character's `.length`. Neither system counts visual grapheme clusters.

## Passage boundaries

The default maximum is 600 code points and overlap is **at most 100**. A window that fits the remaining text ends there. Otherwise the algorithm searches a bounded region for a good cut, generally after half the sum of the maximum and overlap. It prefers the latest paragraph boundary, then sentence-ending punctuation before whitespace, then a word boundary. A shorter whole-word cut is preferable to splitting a word. If no gap fits, split by code point. When a full window would leave a very short tail, reserve roughly a quarter-window for it where possible or balance the two unbroken fragments.

Each window must include at least one new non-whitespace character. Advance the next start by at least one position, trim whitespace and shorten overlap to avoid partial words or make room for fresh content. Separators between spans can be omitted. The engine checks passage count and emitted text size while generating, before returning any result.

Sentence boundaries are heuristic. Abbreviations, quotations and scripts without whitespace can defeat the heuristic. A hard cut can separate a combining sequence. Character counts cannot guarantee a model's token budget. A later tokenizer-aware strategy must check actual encoded lengths, reserve special tokens, map boundaries to the original text and use a new processing version before indexing.

## Preview API

Start the servers with `./scripts/dev.sh` and use [Swagger UI](http://127.0.0.1:8000/docs) or send this request.

```sh
curl -sS http://127.0.0.1:8000/api/v1/ingestion/preview \
  -H 'Content-Type: application/json' \
  --data-binary '{"source_id":"cricket-001","title":"Calling","text":"Call early.\r\n\r\nRun   hard."}'
```

The live request returned HTTP 200 with the following JSON.

```json
{
  "document_id": "doc_edbd533eed02ccb0eaa23ae0abee14902b3ac018de35005bacc0f19eb9420db4",
  "revision": "1fbf7282d56bf25aa9c21177006a2d8c1a9e075eeeb38440bdcaf239d6a59d2f",
  "title": "Calling",
  "source_id": "cricket-001",
  "source_type": "plain_text",
  "source_ref": null,
  "page_number": null,
  "config": {
    "max_chunk_chars": 600,
    "overlap_chars": 100,
    "version": "char-v1:600:100"
  },
  "original_char_count": 26,
  "normalized_char_count": 22,
  "passages": [
    {
      "passage_id": "psg_68cf74bc09f80efce27a787d74bcf9a725183b4368c646bd3a20ab60b5b92d23",
      "document_id": "doc_edbd533eed02ccb0eaa23ae0abee14902b3ac018de35005bacc0f19eb9420db4",
      "revision": "1fbf7282d56bf25aa9c21177006a2d8c1a9e075eeeb38440bdcaf239d6a59d2f",
      "ordinal": 0,
      "text": "Call early.\n\nRun hard.",
      "source_start": 0,
      "source_end": 26,
      "normalized_start": 0,
      "normalized_end": 22,
      "page_number": null,
      "processing_version": "char-v1:600:100",
      "char_count": 22
    }
  ],
  "warnings": [],
  "passage_count": 1
}
```

### Limits and failure behavior

| Limit | Enforcement |
| --- | --- |
| 512 KiB JSON body (524,288 bytes) | FastAPI's route limit checks the declared size and counts incoming bytes before JSON parsing. Oversized bodies receive HTTP 413. Encoded JSON escapes count toward the byte budget. |
| 100,000 original code points | Longer text inside the byte budget receives HTTP 422. |
| Maximum window 1–4,096 | Overlap must be nonnegative and at most half the maximum. If reducing the maximum below 200, set overlap explicitly because its default is 100. |
| 1,024 passages per document | Stop with `passage_limit` if exceeded. |
| Emitted passage characters ≤ twice the normalized length | Stop with `expansion_limit` if repeated overlap exceeds this bound. Metadata is bounded separately by field and passage limits. |
| 32 submissions and 500,000 original code points per Python batch | Both totals include duplicates. Exceeding either raises `collection_limit`. |

Python callers handle Pydantic validation errors and processing failures via `IngestionError.code`. Avoid logging raw validation inputs. HTTP clients get 400 for malformed JSON, 415 for missing or unsupported media types and 422 for invalid fields or processing limits. JSON error details identify the issue without returning the submitted document. The framework can return plain text for 413. CORS permits configured browser origins to use GET and JSON POST. It supplies no authentication or access control for other clients.

## Local processing experiment

`./scripts/demo-ingestion.sh --benchmark` constructs repeated coaching text before timing. Each size has three warmups and eleven individual timed runs of source validation and ingestion with default settings. The table reports the median on this Apple Silicon development machine using Python 3.12.16. A separate run measures peak Python allocations via tracemalloc. This excludes prebuilt input, process baseline, untracked native allocations, HTTP and response serialization.

| Input code points | Passages | Median ms | Peak traced KiB |
| ---: | ---: | ---: | ---: |
| 10,000 | 22 | 1.295 | 193.5 |
| 50,000 | 108 | 6.485 | 822.4 |
| 100,000 | 217 | 12.861 | 1,607.4 |

The scan and position storage scale linearly with input. Each source-span lookup is constant time. With P passages and a maximum of M characters, boundary scans cost at most O(P × M). This sample grew roughly in proportion to text length. Different whitespace distributions and overlap policies change passage counts and allocation costs. These observations are local measurements, with no latency guarantee or test threshold.

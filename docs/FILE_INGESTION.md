# File preview · Phase 02B

Preview one document through Python, the CLI or `POST /api/v1/ingestion/preview-file`. All three use the same extraction and [plain-text passage engine](INGESTION.md). The caller keeps the original. The preview API provides no search, storage, OCR or upload workspace. See [Retrieval](RETRIEVAL.md) for the CLI or [Workspace](WORKSPACE.md) for explicit save and search operations.

## Run it locally

Install the [development dependencies](DEVELOPMENT.md) first. From the repository root, run the standalone demo without a server.

```sh
./scripts/demo-file-ingestion.sh --sample
./scripts/demo-file-ingestion.sh --sample --json
./scripts/demo-file-ingestion.sh --file "backend/private/Practice notes.pdf"
./scripts/demo-file-ingestion.sh --benchmark
```

The [original generator](../backend/examples/file_samples.py) creates a three-page coaching PDF in memory. The CLI checks the first passage on every text-bearing page. For your own file it prints metadata, warnings and reconstruction status. Add `--json` only if you want the **complete extracted text** in terminal output. Even a summary can reveal a private filename or fingerprint.

For a real HTTP submission, run `./scripts/dev.sh`. Open [Swagger UI](http://127.0.0.1:8000/docs), expand **POST /api/v1/ingestion/preview-file**, choose **Try it out**, select one file and click **Execute**. To reproduce the sample with curl, generate it inside the ignored project directory.

```sh
mkdir -p tmp/pdfs
(cd backend && .venv/bin/python -c 'from pathlib import Path; from examples.file_samples import coaching_pdf; Path("../tmp/pdfs/Running drill.pdf").write_bytes(coaching_pdf())')
curl -sS -F 'file=@tmp/pdfs/Running drill.pdf;type=application/pdf' \
  http://127.0.0.1:8000/api/v1/ingestion/preview-file
```

To supply your own logical key and chunk settings, try this second request.

```sh
curl -sS -F 'file=@tmp/pdfs/Running drill.pdf;type=application/pdf' \
  -F 'source_id=academy-session-7' -F 'title=Turning for two' \
  -F 'max_chunk_chars=300' -F 'overlap_chars=50' \
  http://127.0.0.1:8000/api/v1/ingestion/preview-file
```

The optional `source_id` (128 characters) and `title` (200) accept single lines without surrounding whitespace. Empty form values mean omitted, as in Swagger. Title defaults to the filename. Use decimal integers for chunk settings. The default window is 600 characters with at most 100 overlap. Valid windows are 1–4,096 with overlap from zero through half the window. Set both values for small windows. Unknown or repeated parts fail validation.

## From bytes to passages

```mermaid
flowchart TD
    HTTP[Multipart request] --> Gate[Admission and streamed byte limits]
    Gate --> Input[SourceFile]
    Local[Python or CLI] --> Input
    Input --> Validate[Check filename, media type, bytes and signatures]
    Validate --> Revision[Logical file ID and SHA-256 of original bytes]
    Revision --> PDF[Strict pypdf per physical page]
    Revision --> UTF[Strict UTF-8 as one logical page]
    PDF --> Pages[Ordered extracted strings and page numbers]
    UTF --> Pages
    Pages --> Empty[Keep empty pages and warn]
    Pages --> Engine[Phase 02A ingest per text-bearing page]
    Engine --> Spans[Passages with source and normalized spans]
    Spans --> Preview[FilePreview with page results and totals]
    Empty --> Preview
    Preview --> Response[Check serialized JSON byte limit for HTTP]
```

`backend/app/ingestion/files` has no HTTP dependency. `extract_file` validates and produces bounded, ordered strings. `process_pages` invokes `ingest` independently on each text-bearing page. The composed interface is `ingest_file(SourceFile(...), config, limits)`. A page cannot contribute text to another page's passage. HTTP errors and serialization live in `backend/app/api/v1`.

| Input | Evidence and representation |
| --- | --- |
| `.pdf` | `application/pdf`, a `%PDF-` header, final `%%EOF` marker, strict parsing and a verified page count. One source string per physical page in document order. |
| `.txt` | `text/plain`, strict UTF-8 and the existing character checks. One page. Preserve BOM, CRLF, tabs, repeated spaces and combining marks in the decoded source. |
| `.md` or `.markdown` | `text/markdown`, `text/x-markdown` or `text/plain`. Same decoding as TXT. Preserve markers, links, code and embedded HTML as inert source. Normalization can collapse significant indentation. Chunks need not align with Markdown sections or fences. |

Extensions and media types are case insensitive. Absent type and `application/octet-stream` are accepted with the same content checks. Any declared charset must be UTF-8. Reject mismatched PDF headers, common binary signatures, unsupported control characters and misplaced BOMs. TXT and Markdown share a text representation, so the extension selects the convention. These checks cannot classify every possible binary format. The preview never renders markup, runs scripts, follows links or invokes a PDF renderer.

## Identity, coordinates and reuse

The [shared identifier function](../backend/app/ingestion/documents.py) hashes an unambiguous JSON tuple. Display names, timestamps, request order and local paths do not participate.

| Field | Definition |
| --- | --- |
| `file_id` | `identifier("file", "source", source_id)` when supplied. Otherwise `identifier("file", "bytes", file_revision)`. Give distinct keys to independent copies with identical bytes. |
| `file_revision` | SHA-256 of the exact upload bytes, including PDF container metadata. |
| `page_id` | The existing `doc_` identity with `source_id=file_id` and the one-based physical or logical page number. It identifies a position, including an empty one. |
| `page_text_revision` | SHA-256 of the verbatim extracted page string encoded as UTF-8, before normalization. For TXT this can equal the byte digest. |
| `extractor_version` | `pypdf-7.4.2:strict-plain-v1` or `utf8-verbatim-v1`. Change the profile when the extraction policy changes. The response also reports effective limits and chunk configuration. |
| `passage_id` | Existing `psg_` identity over page ID, page text revision, processing version, zero-based page-local ordinal and normalized bounds. Each entry repeats the parent file ID and revision. Its `document_id` and `revision` are the page ID and page text revision. |

Identical input and settings produce identical results. A rename changes only display metadata. With a stable key, changing one page changes the raw revision on every record and changes passage IDs only where page text or position changed. Metadata-only PDF edits keep page text and passage IDs. Without a key, any byte edit changes the parent identity. Identical paragraphs on different pages, under different keys or at different positions remain distinguishable.

Retrieval keys each occurrence by file ID, file revision, extractor version and child or parent passage ID. A new parser version creates a new extraction context even if every character is unchanged. A different chunking policy changes the passage ID. Key reusable embeddings by exact passage input text digest plus model revision, tokenizer, preprocessing and truncation policy. Separate occurrence records can share the same vector. No index or cache is built here.

Offsets are **zero-based, half-open Unicode code-point spans within one page**. PDF coordinates refer to the extractor string. They have no direct relation to PDF byte positions, pixels or bounding boxes. For TXT and Markdown they refer to the exact decoded string including a leading BOM. For JavaScript use code-point iteration instead of direct UTF-16 indexing. The preview returns each source string once, alongside passages and counts. Recover the normalized page with the same engine.

Run this example from `backend/`.

```python
from app.ingestion import SourceDocument
from app.ingestion.files import SourceFile, ingest_file
from app.ingestion.normalization import normalize
from examples.file_samples import coaching_pdf

result = ingest_file(SourceFile(filename="Running drill.pdf", data=coaching_pdf()))
page = result.pages[2]
assert page.page_number == 3
p = page.passages[0]
raw = page.extracted_text[p.source_start:p.source_end]
whole = normalize(SourceDocument(title="Page", text=page.extracted_text)).text
assert normalize(SourceDocument(title="Excerpt", text=raw)).text == p.text
assert whole[p.normalized_start:p.normalized_end] == p.text
assert page.extracted_text[52:90] == "Call early and run the first one hard."
```

### Generated acceptance document

The independent owner PDF was unavailable. The original equivalent above was rendered for inspection and submitted over HTTP using curl and Swagger. Its 3,740 bytes produced HTTP 200, 227 extracted and normalized characters, two text-bearing pages and two passages. The supplied sentence occurred at the following exact spans. IDs are abbreviated for display.

| Page | Passage source and normalized span | Sentence source span | Result |
| ---: | --- | --- | --- |
| 1 | `[0, 110)` | `[41, 79)` | `psg_f5db943e2af9…` |
| 2 | — | — | Diagram, `no_text` and `NO_EXTRACTABLE_TEXT_ON_PAGE` |
| 3 | `[0, 117)` | `[52, 90)` | `psg_78bfe1dc5b3c…` |

All three pages share `file_d05010bc5f6d…` and raw revision `fdb50ee378fd…`. The checks compare whole page strings with generator input and reconstruct each passage. No filename or sentence has special meaning in the engine.

## Limits and failures

`FileLimits` accepts lower ceilings in Python or via the `VECTORSEEK_FILE_LIMITS` JSON object. The HTTP concurrency setting is separate. See [configuration](DEVELOPMENT.md).

| Budget | Default and enforcement |
| --- | --- |
| HTTP body | File allowance plus 64 KiB for multipart overhead, 5,308,416 bytes by default. Check declared length and count actual ASGI chunks before forwarding them to multipart parsing. JSON preview keeps its independent 512 KiB limit. |
| Multipart | One file, up to four metadata parts of 1,024 bytes each, 8,192 bytes of combined part header names and values. |
| File | 5 MiB (5,242,880 bytes), counted while parsing and checked again on the actual bytes. Filenames are display-only basenames up to 200 characters. |
| Extraction | 30 physical pages, 100,000 extracted code points per page, 500,000 per file. Check the declared page count before walking the page tree and compare with the actual pages. Check each page immediately after extraction. |
| Passage expansion | 1,024 passages per page and 2,048 per file. Emitted text may occupy at most twice each normalized page length. |
| HTTP response | At most 8 MiB of compact UTF-8 JSON. Check after bounded model construction and encoding, before sending. |
| Concurrency | One slot per application process by default, configurable to two. Acquire before reading the body. Offload extraction, chunking and JSON encoding to a worker thread. Reject excess work immediately. |

If some pages have no readable text, return their physical numbers and `no_text` status with page-numbered warnings. The cause could be a blank, a drawing, an image or an unsupported text representation. `hard_split` flags a boundary within a word. If every page is empty, reject the document and explain that OCR is unavailable. Parser exceptions, page-count discrepancies and captured pypdf warnings fail the whole preview. A warning can signal an omitted embedded form even in strict mode. Strictness can also reject recoverable PDFs.

File errors have the shape `{"code":"EMPTY_FILE","message":"The uploaded file is empty."}`. No submitted text, paths or raw parser diagnostics belong in a failure.

| HTTP | Stable codes |
| --- | --- |
| 400 | `INVALID_MULTIPART`, `MISSING_FILE`, `UNREADABLE_UPLOAD` |
| 413 | `REQUEST_TOO_LARGE`, `FILE_TOO_LARGE` |
| 415 | `UNSUPPORTED_MEDIA_TYPE`, `UNSUPPORTED_FILE_TYPE` |
| 422 | `INVALID_FILENAME`, `INVALID_METADATA`, `INVALID_CONFIG`, `EMPTY_FILE`, `INVALID_TEXT_ENCODING`, `INVALID_TEXT`, `ENCRYPTED_PDF`, `INVALID_PDF`, `NO_EXTRACTABLE_TEXT` |
| 422 | `PAGE_LIMIT_EXCEEDED`, `EXTRACTED_TEXT_LIMIT_EXCEEDED`, `PASSAGE_LIMIT_EXCEEDED`, `EXPANSION_LIMIT_EXCEEDED`, `RESPONSE_LIMIT_EXCEEDED` |
| 503 | `EXTRACTION_BUSY`. Retry after the current preview finishes. |

### Local trust boundary

Use trusted local inputs. Starlette can spool uploads above 1 MiB to an OS temporary file. It closes partially written files on parser failures. The adapter closes the completed form in a `finally` block before running extraction. Upload names never determine storage locations. The service saves no collection, suppresses multipart diagnostics, redacts PDF warnings and returns `Cache-Control: no-store`. Clients still receive private text and may retain their own copies. Explicit CORS origins control browser reads. They provide no authentication or protection against direct requests.

The [parser decision](DECISIONS.md#pdf-extraction) favors a small pure-Python runtime. pypdf's [extraction notes](https://pypdf.readthedocs.io/en/stable/user/extract-text.html) explain content-stream memory and reading-order limits. Columns, tables, ligatures, font mapping and embedded OCR text can be ambiguous or wrong without raising a parser error. Visual highlighting and layout recovery remain future work.

The PDF profile disables the external JBIG2 decoder and lowers several [parser budgets](https://pypdf.readthedocs.io/en/stable/user/security.html), including 8 MiB output caps for individual common decoders, 256 page-tree entries and 500,000 content-stream parsing operations. Compressed streams can still expand or require substantial work before a page string is available. Threads share memory and CPU. There is no hard timeout, process memory cap or intake deadline. Additional workers multiply resource use. Unrestricted uploads would need isolation, time and memory enforcement, admission controls and independent security review.

## Local measurements

`./scripts/demo-file-ingestion.sh --benchmark` generates fixed inputs and warms each once. Median milliseconds from seven runs on this 8 GB Apple Silicon Mac, Python 3.12.16, default configuration. Extraction includes format checks, decoding or PDF parsing and file hashing. Processing includes page validation, normalization, mapping, chunking and result construction. Total uses the full elapsed interval per run, so independent medians need not add exactly.

| Sample | Bytes | Extracted chars | Passages | Extract ms | Process ms | Total ms | Peak traced KiB |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Short TXT | 48 | 48 | 1 | 0.007 | 0.027 | 0.035 | 9.1 |
| Larger TXT | 93,100 | 93,100 | 190 | 0.408 | 14.087 | 14.525 | 1,649.8 |
| 1-page PDF | 1,694 | 699 | 2 | 0.668 | 0.128 | 0.795 | 94.8 |
| 5-page PDF | 4,211 | 3,495 | 10 | 2.804 | 0.590 | 3.396 | 264.2 |
| 20-page PDF | 13,651 | 13,980 | 40 | 10.616 | 2.307 | 12.914 | 629.6 |

A separate run uses `tracemalloc` for peak traced Python allocations. This excludes the prebuilt input, process baseline and untracked native allocations. The experiment excludes generation, disk I/O, HTTP and JSON serialization. Simple generated pages do not predict worst-case PDF memory or latency.

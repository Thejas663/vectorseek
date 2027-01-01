# Local search API · Phase 06

The preview app stays stateless. For a browser and API paired on loopback, use the [live search website](WEBSITE.md). This guide describes the underlying API and its standalone launcher. Run only one workspace API per database.

## Launch

From the checkout root, create the [Python 3.12 environment](DEVELOPMENT.md#install-once). Install the optional lock and fetch the checksummed [MiniLM assets](RETRIEVAL.md#reproduce-the-demo) once.

```sh
backend/.venv/bin/python -m pip install --require-hashes -r backend/requirements-search.txt
./scripts/demo-search.sh --setup
./scripts/check-workspace.sh
```

The last command needs only local assets. It creates disposable SQLite databases, launches its own servers on OS-assigned ports, checks actual restarts, exercises controlled failures and prints JSON including [parity and performance](PROGRESS.md). Only its separate CLI reference can use the public cricket cache. No running frontend or existing workspace is needed.

For your own collection run `./scripts/workspace.sh`. Open [Swagger](http://127.0.0.1:8010/docs) or [OpenAPI](http://127.0.0.1:8010/openapi.json). Default storage is `backend/data/workspace.sqlite3`. Override `VECTORSEEK_WORKSPACE_DB` with a private absolute path and `VECTORSEEK_WORKSPACE_PORT` with a free loopback port. Use one launcher per database. Ctrl-C stops it. The launcher sets the native environment before Python imports, enables storage, disables access logs and runs one Uvicorn worker without reload.

## Walkthrough in Swagger

For an empty rehearsal separate from the default workspace, use a new directory in the same terminal. Keep the printed path private. Restart with the last command in that shell.

```sh
mkdir -p tmp
export VECTORSEEK_WORKSPACE_DB="$(mktemp -d "$PWD/tmp/rehearsal.XXXXXX")/notes.sqlite3"
(cd backend && .venv/bin/python -c 'from examples.file_samples import coaching_pdf; from pathlib import Path; import os; Path(os.environ["VECTORSEEK_WORKSPACE_DB"]).with_name("drill.pdf").write_bytes(coaching_pdf())')
echo "$VECTORSEEK_WORKSPACE_DB"
./scripts/workspace.sh
```

Use **Try it out** on the following routes under `/api/v1`. Test data in this manual directory persists until you remove it.

1. `GET /workspace/status` starts at revision 0. Both preview operations leave it unchanged. `POST /documents` with `{"title":"Practice","text":"🏏 velvetcrease — call early."}`. Keep the returned ID and ETag `"1"`.
2. `POST /documents/file` with `drill.pdf` beside the database. Save its different ID. Inspect `GET /documents/{uid}`. Page 2 has a warning and zero occurrences.
3. `POST /search` with `{"query":"call early","mode":"compare","top_k":10,"explain":true,"save_history":true}`. Read the page for each hit via `GET /documents/{uid}/pages/{number}?version=1`. Use the hit’s document ID and physical page. The PDF contributes pages 1 and 3.
4. Stop and restart with the same path. Check `GET /history`. Repeat the search with `save_history` false. The same evidence returns at revision 2.
5. `PUT /documents/{uid}` for the note with `If-Match` set to `"1"` including quotes and body `{"title":"Practice","text":"🏏 ambercrease — call early."}`. The new version is 2. The old citation now gives 409. In lexical mode `velvetcrease` returns zero and `ambercrease` finds the original ID.
6. `DELETE /documents/{uid}` for the PDF with `If-Match` set to `"1"`. Restart again. Revision 4 contains only the edited note. Check document IDs across rankings. Semantic search may still find a neighbor for a deleted phrase. `DELETE /history` clears the saved query without changing revision 4.

## Client contract

| Route under `/api/v1` | Behavior |
| --- | --- |
| GET `/workspace/status` | Revisions, counts, per-mode readiness and process counters. No model load. The disabled preview process returns `{"enabled":false}` and omits workspace routes from its schema. |
| POST `/documents` or `/documents/file` | 201 with `id`, `version`, `collection_revision`, `indexed_revision`, `deleted` and ETag. Each POST creates an independent copy. After a lost response check the list before resubmitting. |
| GET `/documents` | Summary page ordered by creation sequence. Edits preserve position. `limit` defaults to 20, range 1–50. `offset` defaults to 0, range 0–1,000,000. Check the revision across pages. |
| GET `/documents/{uid}` | Current ETag, metadata, counts, page summaries, warnings and chunk config. |
| GET `/documents/{uid}/pages/{number}` | Verbatim extracted text and identity. Omit `version` only to browse the latest page. Always supply it for citations. |
| PUT `/documents/{uid}` or `/documents/{uid}/file` | Full replacement, including metadata, with a single strong quoted `If-Match`. Returns 200, same ID and new version/ETag even if only the title changed. |
| DELETE `/documents/{uid}` | Same precondition. Returns 200 with `deleted=true` and the committed collection revision. Dependent pages cascade. No prior version archive. A repeat returns 404. |
| POST `/workspace/projection` | Read-only, exact snapshot, two principal coordinates per displayed occurrence and one question. |
| POST `/workspace/occurrence` | Read-only, one verified snapshot reference to one Evidence object. |
| POST `/search` | 200 with one revision and rankings keyed by mode. No implicit history. |
| GET `/history` | Same pagination bounds, newest ID first. Replay the returned `request` on the current collection. |
| DELETE `/history/{key}` or `/history` | Delete one numeric ID or clear all. Returns `removed`. |

JSON notes require `title` and `text`. Optional `config` accepts `max_chunk_chars` and `overlap_chars`, default 600 and 100. Multipart accepts one `file` and optional `title` and those two scalar settings. Leave out `source_id`. Upload only trusted PDF, UTF-8 TXT or Markdown. The server generates a fresh UUID per create. Filenames are display metadata.

### Search

```json
{
  "query": "What should I do with my bat when a delivery lands right by my toes?",
  "mode": "semantic",
  "top_k": 3,
  "explain": true,
  "save_history": false
}
```

- `semantic` defaults to exact normalized inner product. Scores are cosines, including negative values. Only this mode accepts `index: "hnsw"` and optional `ef_search` (1–8,192, default 32, raised to effective k). M is 16 and construction breadth is 128. Approximate results can miss neighbors.
- `lexical` uses BM25 and reports index `bm25`. No matching terms means zero hits. Saving and all query paths use the pinned tokenizer for identical child boundaries and budget checks. Lexical search does no neural forward pass.
- `hybrid` and `compare` accept finite `alpha` in [0, 1], default 0.5. Alpha weights semantic similarity. Interior weights blend normalized full-collection scores. At 0 and 1 the original BM25 and cosine scores and ranking lengths are preserved. `compare` returns all three exact rankings from one query embedding at one revision. Graph rankings never enter fusion.
- `requested` is k, `returned` gives actual counts per ranking. An empty collection returns empty arrays. `explain` adds available raw components, term contributions, ranks and weighted sums. Missing ranks are null. Use `score_type` for units. `timing_ms` stages can overlap. See [retrieval math](RETRIEVAL.md).

The [verification record](PROGRESS.md) shows a real Q04 hit from the disposable 12-note run. Every hit includes document version, title, raw revision, page and text identities, processing and extractor versions, parent passage, optional child, occurrence, normalized and original spans and the full original excerpt. Treat IDs as opaque. Discard a stale quote and rerun the search.

Offsets count Unicode code points from zero, end exclusive. Use `source_start` and `source_end` on the exact returned page, preserving CRLF, BOM and combining marks. JavaScript string indexing measures UTF-16 units.

```js
const text = "🏏 Run early."
const points = Array.from(text)
const quote = points.slice(2, 5).join("") // "Run"
const utf16Start = points.slice(0, 2).join("").length // 3 for a DOM Range
const utf16End = points.slice(0, 5).join("").length   // 6
```

### Limits and failures

One database holds 32 documents, 500,000 extracted code points and 8,192 **final** occurrences. Replacements subtract the old totals inside the transaction. Each page or note allows 100,000 characters and 1,024 parents. A file allows 5 MiB, 30 pages and 2,048 parents. Multipart adds a 64 KiB envelope allowance. JSON requests allow 512 KiB. Queries allow 4,096 raw code points and 256 tokens including special tokens. k is 1–20 per ranking. Search responses are bounded at 4 MiB. Reduce k or omit explanations if needed.

Workspace errors use `{"code":"WORKSPACE_BUSY","message":"Another operation is in progress. Retry shortly.","retry_after":1}`. HTTP 503 includes `Retry-After` in seconds. One workspace operation runs at a time, including upload. The client should serialize operations and use bounded retries.

| HTTP | Action |
| --- | --- |
| 400, 415, 422 | Correct JSON, multipart, version syntax, media type, source, tokenizer budget or incompatible options. |
| 403, 404 | Check the local origin or refresh missing resources. |
| 409 | `STALE_CITATION` requires a new search. `QUOTA_EXCEEDED` requires a smaller collection. |
| 412, 428 | Refresh a stale version or supply the required If-Match header. Never overwrite a newer edit automatically. |
| 413 | Reduce request or result size. Evidence is never cut to fit. |
| 500, 503 | Check status, revisions and the error code before retrying. Unexpected errors return a generic message. |

## Recovery and privacy

1. A successful write commits all sources and the incremented revision. `indexed_revision: null` signals pending reconstruction. A lexical snapshot can exist while semantic readiness is false. The first relevant query builds the required index. Check `ready` for each mode. Health only establishes process liveness.
2. Retry a search after `WORKSPACE_BUSY`, `STORAGE_BUSY` or `REVISION_CHANGED`. After `INDEX_UNAVAILABLE` the write remains committed. Retry search, never repeat the save to repair indexing. No disk index is needed. Restart with the same path to rebuild from SQLite.
3. For `TOKENIZER_UNAVAILABLE` or `MODEL_UNAVAILABLE` verify the search lock, explicit model setup and launcher, then restart. For startup storage failures, stop the process, preserve the database and sidecars together, and verify path, permissions and schema compatibility. Use compatible software or restore a known-good backup. Never erase an unknown schema or a damaged file to make startup pass. Investigate `SOURCE_MISMATCH` before changing processing versions.
4. SQLite holds plaintext metadata and extracted pages. Original upload bytes and workspace vectors are discarded. History is off by default. Explicit saves retain the newest 50 requests, parameters, timestamps, counts and revisions, with replay saving disabled. Edits and deletions leave prior searches intact until eviction or explicit removal. Queries can themselves contain private text. Logical deletion cannot guarantee erasure from backups, filesystem snapshots or memory.

Loopback and exact browser origins limit access. There is no authentication or encryption. Trust local processes and allowed origins. Defaults permit `http://127.0.0.1:3000` and `http://localhost:3000` plus same-origin Swagger. CORS exposes ETag and Retry-After. The service checks Origin even on simple multipart submissions. Saved data, search and history responses use `Cache-Control: no-store`. Avoid sharing shell history, Swagger screenshots or logs. Swagger assets use a CDN. The raw schema works offline. Keep public uploads disabled. [PDF resource limits](FILE_INGESTION.md#local-trust-boundary) cannot bound every parser allocation or recover text from scans.

## Read the map without saving a query

An enabled status advertises `score_details` and the current `snapshot_id` when built. A search returns the indexed occurrence count in `corpus_size` and its snapshot identifier. The browser requests explanations with that capability. API callers can still omit `explain`. A 4 MiB search size rejection happens before writing history. A lost response to an opted-in submission needs reconciliation in History.

Use an exact search with at least one result. Copy `collection_revision`, `snapshot_id` and the selected evidence's `occurrence_id` into a JSON object. These three fields alone are the request for `POST /api/v1/workspace/occurrence`. For `POST /api/v1/workspace/projection`, add the same submitted `query` and an optional `include` array of up to 60 returned occurrence IDs. Keep the text out of the URL. Both routes share origin checks, one-worker admission, validation and no-store responses. Neither accepts history writes.

The [map response](../backend/app/workspace/contracts.py) includes model revision, dimensions, variance shares, query coordinates, counts, sampling, timings and minimal point identity, position, raw cosine and full semantic rank. The cap is 512 KiB. No raw vectors or source excerpts travel in this response. An off-list selection uses the separate occurrence call followed by ordinary versioned document and page reads. An ID is a reference within a local snapshot, never an authentication credential.

A foreign reference or restart yields 409 `STALE_MAP`. A concurrent revision change fails the final check. Refresh and submit again. A 413 `MAP_TOO_LARGE` leaves ranked inspection available. A 503 `MAP_UNAVAILABLE` drops the failed fit and allows explicit retry. The browser automatically retries only safe busy operations, at most twice. Health stays responsive during a fit. Status reports busy while the worker is occupied. Inspect `runtime.projection_builds` and `runtime.query_calls` between operations. See [math, privacy and costs](INSIGHTS.md).

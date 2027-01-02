# VectorSeek architecture

## Through Phase 09 · Implemented

The monorepo contains a Next.js web app, a modular FastAPI service and independently callable Python ingestion and retrieval packages. The landing page compares hand-authored passages. The [live website](WEBSITE.md) pairs a dedicated build with a single workspace API. Swagger and the preview CLIs exercise ingestion. The following diagram shows the stateless preview.

```mermaid
flowchart LR
    Web["Next.js · 127.0.0.1 port 3000"] -->|Page, styles, SVG| Browser
    Browser -->|Keyword or Meaning| Example["Local React state"]
    Browser -->|Mount or manual check| Client["Typed health client"]
    Client -->|"GET /api/v1/health"| API["FastAPI · 127.0.0.1 port 8000"]
    API -->|JSON and allowed origin| Client
    Client -->|Validate and update| Indicator["Connection indicator"]
    Browser -->|"GET /docs or /openapi.json"| API
    Swagger -->|"POST /api/v1/ingestion/preview"| API
    Swagger -->|"POST /api/v1/ingestion/preview-file"| API
    API -->|Bounded multipart upload| Files[File extraction]
    Demo[File demo] --> Files
    Files -->|One text-bearing page at a time| Engine
    API -->|Validated source and config| Engine[Plain-text ingestion]
    CLI[Cricket demonstration] --> Engine
    Engine --> Result[Passages with source spans]
```

### Boundaries

- **Ingestion** — `backend/app/ingestion` owns validation, identity, normalization, offset mapping and passage boundaries. The HTTP adapter limits body bytes, sanitizes validation errors and calls the same Python function as the CLI. Health does no ingestion work. See [Ingestion](INGESTION.md) for the contracts and measured costs.

- **Files** — `ingestion/files` adds a parent ID and raw byte revision to page-local text identities. PDF physical pages retain their numbers even when textless. A failed parse rejects the entire file. The HTTP adapter limits concurrent uploads and runs synchronous processing in a worker thread. See [File ingestion](FILE_INGESTION.md).
- **Page and layout** — On the landing page App Router renders navigation, introduction and footer statically. The decorative field is generated from curves at build time. It contains no embeddings. The worked example and connection indicator have separate client state.
- **Health client** — `frontend/src/lib/config.ts` supplies the API base for both requests and docs. The client checks HTTP status, JSON and field values. The hook cancels obsolete requests, ignores stale completions and exposes manual retry. A five-second timeout or network error gives an unavailable state. Unexpected JSON gives an invalid state.
- **Service** — `backend/app/main.py` creates FastAPI, mounts the versioned router and configures CORS. Lifespan logs use Uvicorn's logging setup. Pydantic Settings validates origins and file budgets before startup. `core/config.py` holds the version and API prefix. The file route exposes the ingestion result model directly. Framework defaults handle unknown routes, unsupported methods and unexpected errors without exposing a debug trace.
- **Configuration** — The combined launcher pairs available loopback ports and passes settings through the environment. For independent processes, the backend reads `.env` and the frontend reads `.env.local`. Only public configuration enters browser bundles. See [Development](DEVELOPMENT.md).

| GET path | Contract |
| --- | --- |
| `/` | Name, service, version and paths to docs and health |
| `/api/v1/health` | HTTP 200 with `status=healthy`, `service=vectorseek-api` and a three-part version. Process liveness only. |
| `/docs` | Interactive Swagger UI |
| `/openapi.json` | Machine-readable service schema |

The POST previews accept JSON at `/api/v1/ingestion/preview` and multipart at `/api/v1/ingestion/preview-file`. Preview mode permits GET and POST from explicit origins. The opt-in API adds PUT, DELETE, If-Match and exposed ETag and Retry-After headers.

## Offline evaluation

[Evaluation](EVALUATION.md) depends on the product in one direction. No serving module or browser asset imports labels. `scripts/evaluate.sh` separates the heavy stages by process. `fixture.py` checks source bytes and coverage. `http.py` uploads only allowlisted files to a fresh single-worker API per collection and verifies versioned evidence. Those processes exit before `quality.py` loads the canonical production comparison engine. Cross-run identity uses the file hash, filename, physical page and source interval. Random database IDs remain local.

`check_record.py` independently reconstructs hits, arithmetic and pairs from the committed rankings. `report.py` renders those results separately from machine-specific timing observations. Neither needs model weights. `latency.py` times fresh processes against an isolated saved corpus. `recovery.py` patches only a test worker at the exact constructor, then exercises retry and process replacement. The same failure is observable through a real browser with a scratch API bound to its single test origin.

## Local retrieval

```mermaid
flowchart LR
    P[Phase 02 passages] --> T[Token budget and page spans]
    T --> C[Unique input text]
    C --> M[CPU MiniLM]
    C -->|Bundled notes only| V[Verified vector cache]
    M --> R[Vector per occurrence]
    V --> R
    T --> A[Ordered metadata]
    R --> F[FAISS IndexFlatIP]
    R --> G[Optional FAISS HNSWFlat]
    E --> G
    G --> O[Bounded semantic results]
    A --> O
    R --> N[NumPy cosine reference]
    Q[Query] --> E[Same CPU encoder] --> F
    E --> N
    T --> B[BM25 postings per occurrence]
    Q -->|Distinct terms| B
    F --> J[Join full scores by occurrence ID]
    B --> J
    J --> H[Three rankings with explanations]
    A --> H
```

`prepare` reconstructs each final record from the page and token budget. `Search.build` constructs FAISS once. `CompareSearch` builds BM25 on those exact records. The lexical-only CLI takes a shorter path through a verified standalone tokenizer and BM25. It never loads the encoder or accesses the vector cache. Next.js and the default preview service remain independent of the search stack.

`Channels` checks raw hits against the complete record tuple before calculating query-relative scores. Evaluation and interactive explanations use the same ordering. Each comparison performs one query embedding, one full FAISS scan and one lexical lookup. Different weights reuse those values. The independent reference scorer lives under tests. See [Retrieval](RETRIEVAL.md) for the row mapping, cache key, cutoff policy and measurements.

The graph branch builds only `IndexHNSWFlat` for an approximate semantic query. It keeps a tuple of final records and lets the graph own its vector storage. Native IDs are checked before metadata access. The bounded list has no edge to fusion because normalization requires full scores. A standalone graph CLI query needs no flat index. The workspace can hold both for the current revision. The [benchmark](ANN_BENCHMARK.md) shares a read-only input matrix by convention and verifies native scores against explicit float64 norms outside the timers.

## Browser workspace

The [launcher](../scripts/workspace_web.py) supplies the exact API origin and collection kind before building a private temporary Next.js project with webpack. The project shares installed modules and owns its build directory. An instance marker distinguishes this web server. The launcher checks its API child's successful bind, health and enabled status before any write. The demo owns a new database and seeds the original file allowlist once by multipart. The personal path skips seeding. Only the API opens SQLite.

The browser calls FastAPI directly. [Workspace](../frontend/src/components/workspace/workspace.tsx) gates operations on status, keeps drafts separate from a submitted snapshot and checks revisions on focus, visibility changes and navigation. A changed collection invalidates results. The [client](../frontend/src/lib/workspace/client.ts) serializes calls per tab, bounds outstanding work to 12 and lets an in-flight response drain before starting another. Obsolete queued reads are skipped. Each read is scoped to its path, generation and attempt. Changing selection remounts the reader by occurrence and changing searches remounts the ranking by submission. Two tabs can still compete for the server's one slot.

[Contracts](../frontend/src/lib/workspace/contracts.ts) validate JSON, result counts, units, ranks, finite scores and occurrence consistency before display. One comparison response supplies all lists. A selection follows its occurrence across them. The explanation can supply a full rank outside the returned list. A position omitted from both stays unknown. On narrow screens a native dialog handles focus and the ranked list stays mounted. The reader compares document detail to the search revision and hit, fetches one versioned page, and [checks the original slice](../frontend/src/lib/workspace/evidence.ts) before enabling copy.

The [document editor](../frontend/src/components/workspace/documents.tsx) retains the inspected strong ETag and processing settings. A conflicting write requires reviewing the replacement version. A lost reply triggers reconciliation and blocks another save from that draft. Successful mutations invalidate rankings even if detail retrieval fails. [History](../frontend/src/components/workspace/history.tsx) replays against current sources without requesting another saved row. The browser stores no documents or searches on disk through the application.

## Ranking diagnostics and projection

[Score validation](../frontend/src/lib/workspace/scores.ts) reconciles optional details with the selected hit, the collection statistics and matching occurrences across methods. The reader keeps the verified page mounted under the explanation. The previous comparison survives for a single compatible weight change. The request carries the submitted query and an explicit history choice. The slider only changes the draft.

[Projection](../backend/app/retrieval/projection.py) fits a two-axis basis from the existing read-only occurrence matrix. The [map adapter](../backend/app/workspace/map.py) runs on the same admitted worker and uses the same pinned encoder and exact FAISS index. It stores the immutable fit on one snapshot. Collection changes, incompatible encoder signatures and snapshot loss invalidate it. A new random snapshot identifier prevents reuse after a restart at the same SQLite revision. The API checks ownership before encoding and checks revision again after the work.

[Passage map](../frontend/src/components/workspace/passage-map.tsx) keeps a single pending or successful projection per mounted result, even when closed during loading. A new search unmounts the old operation. The [layout](../frontend/src/lib/workspace/geometry.ts) uses one scale, groups equal coordinates and preserves original positions. A separate selection opens only the chosen occurrence in the same versioned reader. Returning restores focus and result position. See [numerical verification](INSIGHTS.md).

## Workspace data flow

```mermaid
flowchart TD
    C[Local HTTP client] --> A[Origin, admission and validation]
    A --> W[Single workspace worker]
    W --> S[Extract pages, tokenize and count candidate]
    S --> T[Check version and totals inside BEGIN IMMEDIATE]
    T --> DB[(SQLite sources and collection revision)]
    DB -->|Commit| I[Invalidate snapshot]
    DB -->|Ordered read transaction| P[Restore exact page strings and check identities]
    P --> B[Current occurrences and BM25]
    B --> M[Lazy MiniLM and vector matrix]
    M --> E[Exact search and fusion]
    M --> G[Optional standalone HNSW]
    B --> R[Ranked citations]
    E --> R
    G --> R
    R --> V[Confirm revision again]
    V -->|Optional history transaction| DB
    V --> C
```

The [HTTP adapter](../backend/app/api/v1/workspace.py) admits one workspace request at a time, before consuming a body. A canceled request can leave a running native call. The executor tracks that call until completion and rejects overlap. File preview and save share the bounded upload semaphore. One thread handles SQLite, extraction, model initialization, inference and HNSW configuration plus search. Health bypasses admission. The [launcher](../scripts/workspace.sh) selects one OpenMP runtime before native imports. Lifespan owns shutdown.

### Durable data

[Storage](../backend/app/workspace/storage.py) opens a connection per transaction, enables foreign keys and secure deletion, waits up to 250 ms for SQLite locks, and rolls back unfinished work before closing. Schema identity uses application ID `0x56534545` and `user_version`. Startup applies ordered migrations in one transaction, checks integrity and foreign keys, and refuses foreign, unreadable and newer databases. Normal operations use read/write mode without create.

| Table | Identity and responsibility |
| --- | --- |
| collection | Singleton revision shared by all documents. Each committed create, replace or delete increments it once. |
| documents | Stable UUID, creation sequence, resource version, character and occurrence totals, validated JSON metadata. Includes raw SHA-256 revision, extraction limits, page summaries, warnings, chunk and window settings. |
| pages | Composite primary key on document ID and physical number. Verbatim extracted text. Foreign key cascades on deletion. |
| history | Independent increasing ID, UTC time, collection revision, request and returned counts. Version 2 adds this table to the version 1 source schema. |

The [source adapter](../backend/app/workspace/sources.py) assigns identity before ingestion and preserves the distinction between raw file hashes and extracted page hashes. It verifies page order, text hashes, processing policy, warnings, passage counts and final occurrence totals on reconstruction. Metadata-only replacement advances the resource version. Stable content identifiers alone cannot validate an edit or authorize an old citation.

### Search consistency and cost

The [workspace service](../backend/app/workspace/service.py) reads one committed set of sources, releases the read transaction, then builds a revision-bound snapshot. It rechecks the revision after building and before returning. Saving history checks again inside its write transaction. Errors during reconstruction or indexing fail closed. A committed delete remains effective even if the next model call fails.

The tokenizer, encoder and retrieval code stay fixed for the process lifetime. A source change drops the entire snapshot. The next search regenerates occurrences and BM25. A neural search additionally batches distinct inputs in groups of eight. Exact and graph indexes share those encodings, with separate native storage. At 8,192 rows a 384-dimensional float32 matrix is 12 MiB before FAISS copies, graph links, Python metadata, temporary arrays and model memory. The workspace persists no vector cache. This trades rebuild cost for one authoritative recovery path. See [operations](WORKSPACE.md) and [measurements](PROGRESS.md).

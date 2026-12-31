# VectorSeek architecture

## Through Phase 03 · Implemented

The monorepo contains a Next.js web app, a modular FastAPI service and independently callable Python ingestion and retrieval packages. The landing page compares hand-authored passages. Swagger and the preview CLIs exercise ingestion. An optional local process builds an exact in-memory index for real semantic ranking.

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
- **Page and layout** — App Router renders navigation, introduction and footer statically. The decorative field is generated from curves at build time. It contains no embeddings. Only the worked example and the connection indicator require client state.
- **Health client** — `frontend/src/lib/config.ts` supplies the API base for both requests and docs. The client checks HTTP status, JSON and field values. The hook cancels obsolete requests, ignores stale completions and exposes manual retry. A five-second timeout or network error gives an unavailable state. Unexpected JSON gives an invalid state.
- **Service** — `backend/app/main.py` creates FastAPI, mounts the versioned router and configures CORS. Lifespan logs use Uvicorn's logging setup. Pydantic Settings validates origins and file budgets before startup. `core/config.py` holds the version and API prefix. The file route exposes the ingestion result model directly. Framework defaults handle unknown routes, unsupported methods and unexpected errors without exposing a debug trace.
- **Configuration** — The combined launcher pairs available loopback ports and passes settings through the environment. For independent processes, the backend reads `.env` and the frontend reads `.env.local`. Only public configuration enters browser bundles. See [Development](DEVELOPMENT.md).

| GET path | Contract |
| --- | --- |
| `/` | Name, service, version and paths to docs and health |
| `/api/v1/health` | HTTP 200 with `status=healthy`, `service=vectorseek-api` and a three-part version. Process liveness only. |
| `/docs` | Interactive Swagger UI |
| `/openapi.json` | Machine-readable service schema |

The POST previews accept JSON at `/api/v1/ingestion/preview` and multipart at `/api/v1/ingestion/preview-file`. Explicit origins permit GET and POST, with preflight handled by CORS middleware.

## Local semantic retrieval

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
    R --> N[NumPy cosine reference]
    Q[Query] --> E[Same CPU encoder] --> F
    E --> N
    F --> H[Ranked excerpts]
    A --> H
```

See [Retrieval](RETRIEVAL.md) for the row mapping, cache key, cutoff policy and local measurements. Neither Next.js nor FastAPI imports the encoder. No query service or persistent search index is running.

## Planned indexing and persistence

```mermaid
flowchart LR
    C[Versioned passages] --> M[Metadata storage]
    C --> B[BM25 indexing]
    C --> G[Embedding generation] --> F[FAISS indexing]
```

Lexical indexing and embedding generation will consume the same versioned passages independently. Persistence will store identifiers, provenance, revisions and eventually search history. Indexing will publish derived artifacts against a specific collection revision. The [occurrence and embedding keys](FILE_INGESTION.md#identity-coordinates-and-reuse) let multiple source locations reuse the same text vector.

Start locally with SQLite for metadata and files for rebuildable indexes. Keep original documents private. Test deletion and replacement against every derived artifact. Consider PostgreSQL if multiple writers, transactional contention or remote deployment justify a separate service.

## Planned online retrieval

```mermaid
flowchart LR
    Q[User query] --> P[Query preprocessing]
    P --> L[Lexical retrieval]
    P --> S[Semantic retrieval]
    L --> C[Candidate combination]
    S --> C
    C --> N[Score normalization] --> R[Hybrid ranking]
    R --> A[Source attribution] --> O[API response]
```

Retrieval will expose pure Python interfaces to the HTTP layer and evaluation harness. Combine candidates by stable passage ID. Preserve raw BM25 and similarity values for explanations, define behavior for missing or tied scores and test the lexical and semantic weight extremes. Return passage text and source coordinates alongside contributions. Evaluation will compare against held-out relevance labels and an exact vector baseline.

## Resource plan

On an 8 GB machine, load a CPU model lazily, encode bounded batches and persist compact normalized float32 vectors. Key caches by content, chunking version and model revision. Reuse unchanged passages and publish compatible index revisions together. Keep model startup and indexing outside warm-query timings. Measure resident memory, recall and latency before substituting HNSW for exact search. Multiple web workers can duplicate model and index memory. Separate indexing workers or serving infrastructure only when measurements justify them.

# Engineering decisions

| Context | Choice and reason | Alternative and cost | Revisit when |
| --- | --- | --- | --- |
| One developer, local data, 8 GB RAM | Keep one modular Python service. Retrieval functions run in a test or notebook without HTTP. | Separate services add deployment and serialization work. A single process shares CPU and memory across workloads. | Measured indexing load disrupts query latency or separate scaling is needed. |
| Small, inspectable API | Use FastAPI, Pydantic and a v1 router. Response types drive OpenAPI and tests. Keep discovery at the root. | Flask would need separate validation and schema plumbing. Versioned routes add a prefix from day one. | A breaking change needs a second contract or non-HTTP clients need a library boundary. |
| Interactive comparison with a stable shell | Next.js renders static content. Two client components own the example and health state. The browser calls the service directly. | A single-page app adds client work. A proxy removes browser CORS configuration but adds a network hop. | Private server credentials or a single-origin deployment require a proxy. |
| Independent development ports | Validate explicit origins with Pydantic Settings and use one public API base for fetch and docs. The launcher supplies both. | Fixed URLs break when ports change. The public URL is baked into production builds. | One production bundle needs to run against multiple backends. |
| Repeatable installs | Commit npm's lockfile and hash-pinned Python requirements compiled with uv. Installation only needs pip and npm once runtimes exist. | Loose ranges drift. A uv-only workflow would simplify lock updates but require another tool for every contributor. Two generated lists need coordinated changes. | More platforms or dependency groups make the compiled lists hard to maintain. |
| Small surface, meaningful failures | Test FastAPI in process. Use Playwright against a production build with controlled health responses and one worker. Separately exercise real CORS and recovery. | DOM emulation is faster but misses browser layout. Browser tests require Chrome or Chromium and a build. | Ranking logic justifies many fast unit tests or additional browser engines become supported targets. |
| Explain search without manufacturing results | Keep static cricket passages in one component with explicit highlights. | A mock search form could imply operational retrieval. The example cannot measure ranking quality. | An evaluated search endpoint can return attributed results. |
| Local retrieval | Begin with CPU inference, exact normalized-vector comparisons and SQLite metadata. Keep indexes rebuildable. | GPU, approximate search and hosted storage add cost or recall trade-offs. Exact search scales linearly with the collection. | A reproducible memory, latency or write-concurrency limit is observed. |
| Repeated paragraphs and changed whitespace | Map code points during normalization. Trim passage edges and store two coordinate pairs. | Substring search can select the wrong occurrence. The temporary position array costs linear space. | Larger inputs justify compressed runs or streaming offsets. |
| Shared lexical and semantic passages | Use versioned character windows with boundary-adjusted overlap. Bound both passage count and repeated text. | Exact overlap splits words more often. Character budgets cannot predict model truncation. | A tokenizer and its special-token budget are selected. |
| Revisions and cache invalidation | Keep logical identity, raw UTF-8 revision and processing version separate. Include ordinal and offsets in each passage ID. | A normalized-content digest could reuse more work but would blur changes to original source coordinates. | A viewer needs finer attribution than page-local text offsets. |
| Preview without retaining submissions | Detect duplicates only inside a bounded Python batch. Limit streamed request bytes before parsing. | Persistence could identify repeats across requests but introduces data ownership, retention and deletion obligations. | Explicit saves use separate storage and retention policies. |

## PDF extraction

Choose **pypdf 7.4.2** for page-local, machine-readable text. The decision uses project documentation and package metadata for the alternatives. Only pypdf was installed and measured as an extractor. All three projects publish maintained Python 3.12-compatible releases. Recheck release notes and run the page fixtures on every parser update.

| Candidate | Page extraction and resource implications | Deployment and license |
| --- | --- | --- |
| [pypdf](https://pypi.org/project/pypdf/) | Plain strings per page fit the existing engine. Complex reading order is approximate. Page content streams can expand considerably during parsing. | BSD-3-Clause, pure Python, about 4 MiB installed locally for the parser package. No additional native runtime dependency for unencrypted text. Verified on Python 3.12 and Apple Silicon. |
| [PyMuPDF](https://pypi.org/project/PyMuPDF/) | MuPDF offers native page processing, words, blocks and coordinates. Worth measuring if throughput or visual source mapping becomes critical. Native allocations require process-level measurement. | Apple Silicon wheels are available. The reviewed macOS arm64 wheel was 67.2 MB. Platform binaries and AGPLv3 or commercial terms warrant deployment review. |
| [pdfplumber](https://pypi.org/project/pdfplumber/) | Useful for character geometry, tables and visual diagnostics. Cached page objects consume memory unless released. | MIT. Its pdfminer.six and imaging/rendering dependency tree needs more packages and compatible native wheels on arm64 deployment targets. |

Apply the selected parser's [resource controls](https://pypdf.readthedocs.io/en/stable/user/security.html) inside each extraction context. Even strict mode can warn and skip a broken embedded form. The adapter redacts diagnostics and rejects affected previews. The [extraction guide](https://pypdf.readthedocs.io/en/stable/user/extract-text.html) explains why no page-string or upload cap guarantees bounded decompression memory. Keep PDF processing local to trusted inputs until parsing can be isolated.

Runtime adds `python-multipart` for streaming uploads. ReportLab is a development dependency for original, deterministic PDF fixtures. Its Pillow and charset-normalizer dependencies stay out of the service lock. The [file contract](FILE_INGESTION.md) separates raw byte identity from page text revisions. This keeps unchanged page IDs useful after metadata edits and permits future reuse of embeddings across source locations.

## Exact semantic retrieval

- **Optional local model.** Follow the [Sentence Transformers installation guide](https://sbert.net/docs/installation.html), [PyTorch macOS guidance](https://pytorch.org/get-started/locally/) and [MiniLM model card](https://huggingface.co/sentence-transformers/all-MiniLM-L6-v2). Pin both packages and model artifacts. Run one CPU encoder with batches of up to eight. The preview service has no dependency on model availability. On macOS the launchers select a single OpenMP runtime for the native wheels.
- **Evidence before encoding.** Use the loaded tokenizer to count special tokens and split only overflowing passages. Recover child spans from the page position map. This adds a tokenization pass but preserves the original IDs and the suffix of a passage even when character length underestimates token length.
- **Exact ranking first.** Use [FAISS CPU](https://pypi.org/project/faiss-cpu/) with normalized vectors and [inner product](https://github.com/facebookresearch/faiss/wiki/MetricType-and-distances). Compare independently against direct NumPy cosine over all rows. Full ranking costs extra sorting work but exposes tied cutoffs and makes every score auditable on this small collection.
- **Reusable vectors and current sources.** A content digest and encoder signature identify reusable vector rows. Rebuild occurrence metadata from the current source on every run, including cache hits. This costs ingestion time while avoiding stale file revisions. The CLI caches only the public collection. Private files require fresh inference.
- **Fixed evaluation.** Freeze questions before model inference. Require complete interval coverage and keep misses in the denominator. These [measurements](RETRIEVAL.md) establish a development baseline on this corpus alone.

## Lexical and hybrid comparison

- **One unit of evidence.** Build both indexes from the same final token windows. Join by occurrence ID and validate all fields against the current record. This keeps overlapping children and identical text on separate pages searchable. A verified standalone tokenizer preserves the boundaries in lexical mode without loading neural weights.
- **Inspectable term matching.** Use a versioned Unicode analyzer, distinct query terms and a small inverted index. Keep frequent terms and document their influence. For example, *what* and *should* helped an unrelated passage on Q15. Avoid tuning the analyzer to these development answers.
- **Full collection before the cutoff.** Independent top-k lists can omit a strong compromise. Exact joining costs a linear scan and sorting per ranking, feasible for this small bounded collection. Scale BM25 by its maximum and cosine by its range. The resulting scores vary with corpus composition. Preserve raw endpoint ordering, sparse lexical misses and stable IDs for exact ties.
- **Separate coverage from quality.** Compare a prespecified 50/50 blend with each standalone mode and report sensitivity separately. The blend improved top-three retrieval but lost two first-place hits. Keep semantic search as the default. Reassess on unseen queries before drawing broader conclusions.

## Optional graph search

- **Keep exact by default.** On the synthetic smoke workload, a flat scan was quicker than the representative graph. At 8,192 synthetic rows the graph reduced native latency substantially, but encoding dominated interactive latency. A graph has construction costs and can omit close competitors. Revisit the default with a representative corpus and request volume.
- **Use HNSWFlat with inner product.** Full float32 vectors preserve the original cosine scoring contract. Graph traversal changes which neighbors are visited. Check the scores for returned IDs independently from omissions. Keep the partial list out of full-collection fusion.
- **Benchmark equivalent calls.** Time native top-ten calls on the same rows with one query per call. The application retains a full scan and global tie policy. Compare the end-to-end cost of encoding, validation, lookup and mapping separately. Report strict and tie-aware recall, worst queries and peak process memory alongside averages. See [measured results](ANN_BENCHMARK.md).

## SQLite and restart recovery

**Why can a delete succeed while search is unavailable?** I put the document, its pages and the collection revision in one SQLite transaction. FAISS cannot participate in that transaction. If the process dies just after a delete commits, the next process has exactly one place to discover what survived. It rebuilds from the remaining pages. A failed build produces a retryable error and can never justify serving yesterday’s copy of a deleted passage.

- A single worker bounds model memory, first-load contention and mutable graph settings. Competing clients can get 503, including during a long rebuild. Revisit admission if real multi-user workloads appear.
- Check versions inside the transaction. Two editors can submit the same raw content with different titles. Only the writer holding the current resource version can replace it.
- Keep exact semantic retrieval as the default and expose three full rankings in one call. This avoids comparison across edits. A partial HNSW result cannot supply exact normalization bounds.
- Keep private history off by default. Save only replay parameters and counts on request. A history item refers to the collection as it was and replays against the current revision.

## Live browser workspace

- Build each workspace in an owner-only scratch directory. The extra local build time buys isolation from Next development locks, existing previews and stale API origins. The browser uses an explicit public collection kind from that build.
- Promote the already locked Zod 4.6.7 package to a direct runtime dependency. Typed parsing at the HTTP boundary keeps browser types and runtime checks together. Additional domain checks bind results to the exact submitted options and source identity.
- Preserve a single selected occurrence across comparison lists. A small screen uses one full-height source dialog with focus restoration. The same reader verifies version, page and Unicode span on desktop and phone.
- Drain active calls and discard obsolete reads. Aborting a browser request does not necessarily release the native worker. Retry only transient workspace contention on reads and unsaved searches. Reconcile ambiguous mutations through explicit inspection.
- Use production Playwright with intercepted data for errors and timing races. Keep the separately launched real-model browser run in a different directory so the default web checks stay independent of model installation.

## Score explanations and passage geometry

- Request a single enriched result on capable servers. A bounded increase in response size buys immediate access to every returned explanation without another query, a second ranking or a second history write. Validate algebra before rounding. A broken optional field disables that explanation while the source remains independently verifiable.
- Reuse full ranks and full-collection ranges. The applied weight belongs to the completed search. Returning raw units at the endpoints preserves the lexical and semantic contracts. A normalized sum there answers a different question.
- Fit centered PCA lazily on the document snapshot. Two principal axes give deterministic coordinates with measurable information loss. A blocked scatter calculation keeps the large matrix read-only and memory bounded. A separate question transform costs one additional local encoding per opened run and avoids caching query vectors.
- Draw a small SVG with a synchronized list. Limit the display to 256 occurrences, retain every returned hit and fit all rows. Revisit the cap if interaction measurements on large collections justify another rendering approach. See [measurements and limitations](INSIGHTS.md).

## Known-span evaluation and recovery

- **Freeze before scoring.** The first clean evaluation commit fixes the bytes, model and method settings. The two [holdouts](EVALUATION.md) test different changes to the development setup. Report them separately and retain all misses. A verified score tie may change API occurrence order. The canonical order remains fixed.
- **Keep the measurement boundary explicit.** Measure startup, request through JSON parse, server stages and UI rendering separately. Preserve timings independently of reproducible rankings. Gate on correct evidence and build counts. Machine-specific millisecond limits would make shared CI sensitive to runner load.
- **Test actual publication failure.** A durable edit can precede a failed index build. Hold the constructor after vector creation, check concurrent admission and exit the failed process before a retry. This proves what survives a restart without adding an application fault endpoint.
- **Separate environments.** PRs install only the development lock and use Playwright Chromium on Ubuntu. Main also verifies the Apple silicon lock on a compatible hosted Mac. Keep all checkout permissions read-only and all workspaces disposable.

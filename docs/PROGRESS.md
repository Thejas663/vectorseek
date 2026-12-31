# Engineering progress

## Phase 05 complete · Opt-in HNSW

Started from reviewed `8674730`. The saved baseline passed 158 backend, 49 search and 8 Playwright tests. The 12 notes, label fixture, exact semantic ranks, BM25 and hybrid results remained unchanged. After implementation the entire Phase 04 evaluation object matched the original.

| Check | Evidence |
| --- | --- |
| Labeled retrieval | One shared query embedding per question. B32 reproduced all 15 exact top-three lists. Both methods had 8 first-place hits, 10 top-three hits and MRR@3 of 0.588889. |
| Synthetic scaling | Ran smoke and two full offline processes on the 8 GB M3. Both sizes reproduced vector hashes, graph hashes and recall. Eleven settings qualified at 8,192 rows. B16 had the lowest qualifying lookup p95 in both runs. [Protocol and results](ANN_BENCHMARK.md) |
| Self-review | Checked bounded calls with exact search disabled, sentinel handling, independent score mapping, tie credit, unchanged exact tie ordering and repeated graph construction. Confirmed native timing excludes exhaustive sorting and verification. |
| Files | Both tokenizers agreed on all records before ranking the generated and original three-page PDFs. The textless page produced a warning and zero rows. The repeated call retained separate page 1 and 3 identities. Reconstructed returned slices and verified the bundled cache was unchanged. |
| Regression | `./scripts/check.sh` passed dependency checks, Ruff, ESLint, strict TypeScript, production build, 161 lightweight tests and 8 Playwright tests. `./scripts/check-search.sh` passed 77 tests. Total 246 passed, zero skipped. Both ingestion demos, the local web page, discovery, API docs, schema, health and both preview endpoints passed. |

The CLI defaults to exact semantic search. No search route or persistent index was added.

## Phase 04 complete · Local ranking comparison

Started with a clean `efec595` checkout on the 8 GB Apple M3. The original 147 backend tests, 8 browser tests and 27 search tests passed before ranking changes. Phase 03 ranks, metrics and the fixture SHA-256 reproduced exactly. Dependencies, the model, the public corpus, expected evidence, passage policy and cache keys stayed fixed.

| Check | Evidence |
| --- | --- |
| Relevance | Coverage 15/15 for every mode. Semantic Hit@3 was 10/15 and the fixed blend recovered Q01 for 11/15. Hit@1 fell from 8 to 6, and MRR fell from 0.636349 to 0.561376. [Ranks, weight sweep and worked examples](RETRIEVAL.md#phase-04-measurements) |
| Arithmetic | 98 synthetic BM25 pairs, 225 frozen BM25 and cosine pairs each, 675 mixed scores, 75 full orders and 30 endpoint checks. All passed. [Errors and CPU timings](RETRIEVAL.md#numerical-verification-and-cost) |
| Repeatability | Two offline comparison processes produced identical evaluations. Each reused 15 cached rows with 15 query calls and zero document calls. The original semantic evaluation stayed identical. The original benchmark retained cold, warm, edited and batch-size invalidation behavior. |
| Attribution and privacy | Both tokenizers produced the same records on the coaching notes, oversized parent and both PDFs. The textless second page retained its warning. The CLI file runs left the public cache byte-for-byte unchanged. The lexical process loaded no encoder and opened no vector cache. |
| Regression | `./scripts/check.sh` passed dependency, Ruff, ESLint, strict TypeScript and production build checks, 158 backend tests and 8 Playwright tests. `./scripts/check-search.sh` passed 49 additional checks. Combined total 215 passed, zero skipped. All 158 backend tests also passed with only the development requirements installed. |
| Local smoke checks | Both ingestion demos, original and new search commands, frontend, discovery, health, docs, schema, JSON text and multipart PDF previews passed. The four API routes stayed unchanged. |

Review tightened endpoint verification against the independent standalone lists, verified the legacy JSON shape at alpha 1 and exercised corrupt tokenizer rejection. The fixed blend remains an experiment. Semantic ranking remains the default. The next milestone is out of scope here.

## Phase 03 complete · Local exact semantic retrieval

Verified on the 8 GB arm64 Mac with Python 3.12.16, starting at `a1ef059`. The optional Python library and CLI search public coaching notes or one trusted local file. The web example stays hand-authored. No search route or public upload service was added.

| Check | Evidence |
| --- | --- |
| Frozen data | Verified the 8,045-byte JSON appendix against its source, all 12 original file digests and 15 exact quote spans. The corpus and expected answers are unchanged. |
| Model | The pinned safetensors model loaded locally. A real forward pass contained both full token windows from a deliberately oversized passage. Query overflow failed explicitly. |
| Relevance | Coverage 15/15, Hit@1 8/15, Hit@3 10/15 and MRR 0.636349. The yorker note ranked first. See [all ranks and an inspected failure](RETRIEVAL.md#development-results). |
| Numerics | Compared 225 row scores with independent direct cosine. Maximum absolute error 1.03914 × 10⁻⁷. All 15 top-three sets agreed. |
| Real files | Verified the generated sample and the original owner PDF found alongside the Phase 03 brief. Physical pages 1 and 3 kept separate occurrences. Page 2 contributed no vector. File mode left the public cache unchanged. |
| Repeatability | Clean Git archive, separate hash-verified installs, public model setup, then identical cold and warm evaluations. The second process made no document encoder calls. All three locks recompiled identically. |
| Regression | `./scripts/check.sh` passed dependency checks, Ruff, 147 backend tests, ESLint, strict TypeScript, production build and all 8 Playwright tests. Both original demos and live health, discovery, schema, Swagger and preview endpoints passed. |
| Retrieval | `./scripts/check-search.sh` passed 27 additional tests. The real-model tests blocked Python socket connections. Combined total 182 passed, zero skipped. |

### Review findings

- **Runtime** — Exercising FAISS before the first PyTorch import exposed duplicate OpenMP initialization. The macOS launchers now resolve one shared runtime and the integration suite checks it uses one thread.
- **Attribution** — Reconstructed child source slices, checked repeated text on separate pages and verified that a quote crossing children counts as a miss. A cached text vector always receives current occurrence metadata.
- **Resources** — Bounded CPU batches, separate cold-load and warm-query measurements, and a cache restricted to public notes by the CLI. See [cost and cache behavior](RETRIEVAL.md#cost-and-cache-behavior). PDF resource isolation and multilingual retrieval quality remain limitations.

The curated questions remain development data.

## Phase 02 complete · Phase 02B file preview

**Verified locally** on the 8 GB Apple Silicon Mac with Python 3.12.16, Node 26.13.1 and npm 11.20.0. The API and CLI extract PDF, TXT and Markdown into page-local passages. The landing page keeps the worked example and updates only its development label.

| Check | Observed result |
| --- | --- |
| Baseline and dependencies | Started from `4afe227`. The original 72 tests passed before changes. The 12-note demo's JSON checksum stayed unchanged. Both generated Python locks reproduced exactly. uv and pip reported compatible installs. |
| Clean reproduction | A temporary Git archive loaded the API schema with only the hash-pinned runtime install. After installing the development lock, all 137 backend tests passed, the sample matched the live HTTP response and the documented reconstruction ran successfully. |
| Combined verification | `./scripts/check.sh` passed Ruff lint and format, 137 backend tests (72 existing and 65 new), ESLint, strict TypeScript, production build and 8 existing Playwright tests. |
| Real uploads | The owner PDF was unavailable. The [generated equivalent](FILE_INGESTION.md#generated-acceptance-document) matched across CLI, curl and Swagger. Physical page 2 retained its warning. Pages 1 and 3 kept distinct IDs and exact sentence spans. Browser multipart from the frontend origin succeeded. An unapproved origin failed preflight. |
| Failure handling | Live requests rejected invalid UTF-8, damaged embedded content, encryption, a textless PDF, 31 pages, oversized files and bodies, and unsupported types. Discovery, health, docs, schema and JSON preview still responded. Tests also exercised actual streamed lengths, spool closure and a blocked extraction with responsive health and busy rejection. |
| Measurements | Seven timed warm runs for each of five generated inputs, with separate allocation measurements. See [local results](FILE_INGESTION.md#local-measurements). |

### Review findings

- **Correctness** — A damaged embedded form produced a partial page with only a parser warning. Strict preview now rejects that case. Page counts are cross-checked and every text span can be reconstructed.
- **Resource management** — File, request, text, passage, JSON and admission limits serve separate purposes. Worker threads lack hard memory and time isolation. Use trusted local inputs.
- **Architecture** — Each text-bearing page reuses the Phase 02A engine. A future index can retain source occurrences independently of reusable vectors.
- **API and privacy** — Swagger initially filled optional text fields with `string`. Explicit empty examples and omitted-value handling now preserve the same identity as curl. Parser diagnostics and validation failures omit submitted data.
- **Maintenance** — The sample generator avoids tracked PDFs. The adapter uses Starlette multipart callbacks. Exercise spooling, truncated uploads and the complete Swagger workflow after framework upgrades.

Phase 02 established the passage and page contracts used by Phase 03.

## Phase 02A · Plain-text ingestion

**Verified locally** on Apple Silicon with Python 3.12.16, Node 26.13.1 and npm 11.20.0.

The independent Python pipeline validates plain text, fingerprints revisions, maps conservative normalization back to original code points and generates bounded, ordered passages. The API exposes a stateless preview. Only the phase label and status copy changed on the landing page.

### Evidence

| Check | Observed result |
| --- | --- |
| Combined verification | Ruff lint and format, ESLint, strict TypeScript and production build passed. 72 backend tests passed, including all 12 existing tests and 60 new cases. All 8 Playwright tests passed. |
| Provenance | Seeded Unicode and whitespace invariants, repeated phrases, separate Python processes and original-slice reconstruction passed. Two CLI runs produced identical JSON. |
| Coaching examples | 12 documents, 5,828 original characters, 5,815 normalized characters and 15 passages. A thirteenth repeat mapped to the first submission. |
| Live preview | Swagger execution and a browser POST from the local frontend origin returned 200. Valid JSON preflight succeeded. Tests covered unapproved origins and oversized streams with absent or understated lengths. |
| Measurements | Three input sizes, three warmups and 11 timed runs each. See [Ingestion](INGESTION.md) for medians, peak Python allocations and limits. |
| Tracking | Git permits Python modules under app data, embeddings, indexes and models. Scoped private and generated files remain ignored. |

### Review and next step

- **Correctness** — A short paragraph followed by a long word exposed an awkward cut. The splitter now considers earlier whole-word boundaries and tests the maximum even when inspecting a separator just beyond it.
- **Resources** — Text, overlap, output, collection and streamed body limits bound each call. No submitted source is saved by the service.
- **Retrieval integration** — Both future retrieval modes can consume identical passage IDs. Changes to source revision or window policy invalidate derived IDs. Character windows still need token checks before embedding.
- **Repository** — The locked environment supports route-level byte limits. No new dependencies were installed. The approved worked example remains independent of ingestion.

Phase 02A established the plain-text contract for the subsequent file-to-page adapter.

## Phase 01 · Engineering foundation and product identity

**Implemented and verified locally** on Apple Silicon with Python 3.12.16, Node 26.13.1 and npm 11.20.0.

The project has a typed FastAPI service, a static Next.js shell, two interactive client components, project-local dependencies, a combined launcher and a sequential verification script. The [decision record](DECISIONS.md) explains the modular backend, direct browser requests, explicit CORS and the choice to start with CPU-based retrieval in later phases.

### Evidence

| Check | Observed result |
| --- | --- |
| Installation | Hash-pinned Python requirements and clean npm install succeeded. pip check found no broken requirements. npm audit and pip-audit reported no known vulnerabilities at verification time. |
| `./scripts/check.sh` | Ruff lint and format, ESLint, strict TypeScript and Next.js production build passed. pytest passed 12 tests and Playwright passed 8. Zero failures. |
| Live service | Metadata, health, Swagger UI and OpenAPI loaded. The browser showed service version 0.1.0. One initial health request and one manual recheck were observed. |
| Recovery | Stopped the API with the production page open, checked the unavailable state, selected Meaning, restarted the API and retried successfully. The selection persisted. |
| Layout | Inspected both perspectives in Chrome at 1440×900, 1280×800, 768×1024, 390×844 and 320×568. No horizontal overflow, clipped text, broken images or hydration errors observed after fixes. |
| Startup | Invoked scripts from a path containing spaces and from a different working directory. Temporary listeners forced fallback to 3001 and 8001. Verified the docs link, CORS and shutdown without disturbing either listener. |

### Review findings

- **Engineering** — Marked all health fields as required in the serialized OpenAPI schema. Ensured an abandoned development mount cannot produce a duplicate request. Aligned the Node minimum with the dependency tree.
- **Design** — Moved the artwork clear of phone copy, fixed a one-pixel overflow and added a layout regression test. Verified keyboard switching and visible feedback.
- **Interview readiness** — Kept the example separate from the live service. The API demonstrates liveness and contract validation. The planned retrieval diagrams describe future work.

# Engineering progress

## Phase 09 · Measure retrieval and prove recovery

Starting point `5648e4d` on main. [Protocol](../backend/evaluation/PROTOCOL.md) and exact appendix frozen at `8f35131` before inference. The first valid [rankings](../backend/evaluation/quality-v1.json) were committed at `d5d40df`. A separate run reproduced all bytes. No questions, expected spans, served code, model, ranking settings or acknowledgments changed. See the [engineering report and walkthrough](EVALUATION.md).

| Local verification | Observed outcome |
| --- | --- |
| Development | Original CLI matched the earlier saved evaluation. At three, Keyword found 6/15, Meaning 10/15 and Hybrid 11/15. |
| Cricket holdout | 17/24, 16/24 and 16/24 at three in the same order. Hybrid gained C01 and lost C05 against Meaning. |
| Engineering holdout | 11/12, 12/12 and 11/12. E09 fell from second by Meaning to fifth by Hybrid. |
| Independent checks | All 51 full orders and prefixes matched the real HTTP contract under the declared tie policy. No cutoff changes. Maximum cosine error below 1.20 × 10⁻⁷. Independent source, hit, MRR, fusion and pair recount passed. |
| Regression | 223 lightweight, 93 native and 33 browser tests passed, 349 total. Dependency checks, Ruff, formatting, ESLint, TypeScript and production build passed. Both ingestion demos, HNSW with notes and PDF, 256-row synthetic graph smoke, 671 explanation checks and 12 restart hits with zero score delta passed. |
| Recovery | Both fault paths and five live production browser scenarios passed. A test socket initially could not rebind after a restart. Explicit address reuse on the owned fixture socket fixed that. A separate cold browser attempt timed out. The full rerun passed at the original timeout. |
| Timing | First warm HTTP medians of 0.661, 3.636 and 3.729 ms on 15 occurrences. Repeated timings were slower. See the report for the boundaries and all three cold observations. |
| Automation | [Verify](../.github/workflows/verify.yml) separates model-free Chromium checks and main-only native inference. [Hosted job results](https://github.com/Thejas663/vectorseek/actions/workflows/verify.yml) are specific to each commit. |

No release or deployment was attempted. The two AI-authored holdouts have now been used and cannot support a new blind comparison after tuning.

## Phase 08 complete · Explain a ranking and explore the passages

Starting point `8926301` on main. Baseline reproduced with 206 lightweight backend, 81 optional search and 24 browser tests plus four live scenarios. The 12 original coaching files, acknowledgment, model, ranking implementations and 15 evaluation questions are unchanged. Fixture SHA-256 remains `69169ca8f375ae362738c357e507c68a53dff5946d81e2707f7c3d34636727e4`. See the [one-minute demo, math and measurements](INSIGHTS.md), [website review](WEBSITE.md#phase-08-visual-review) and [API contract](WORKSPACE.md#read-the-map-without-saving-a-query).

| Verification | Observed outcome |
| --- | --- |
| Lightweight and build | 208 backend and 33 Playwright tests passed. Dependency check, Ruff, formatting, ESLint, strict TypeScript and production build passed. |
| Optional model suite | 93 passed. Covers empty, single, rank-one, no variance and repeated roots, identical notes, 280 indexed occurrences, bounded displays, fit failure, busy admission, recovery, pre-commit limits and invalidation across changes and restarts. |
| Totals | 334 automated tests passed, 0 failed, 0 skipped, 0 blocked. Four additional live production browser scenarios passed. |
| Independent math | Real MiniLM and exact FAISS over the frozen development questions. Full orders independently reconstructed at seven weights. All 671 equal-weight hits verified. Maximum cosine error 1.04e−7. The two map axes retain 30.64% centered variance. Only 1 of 15 closest neighbours survived, with 25 shared top-three positions out of 45. |
| Evaluation parity | The complete CLI evaluation matched the earlier saved baseline. Keyword, Meaning and Hybrid top-one counts were 4, 8 and 6. Top-three counts were 6, 10 and 11. MRR was 0.422487, 0.636349 and 0.561376 respectively. |
| Ingestion and preview | 12 notes and 15 passages reconstructed. The three-page PDF kept text on pages 1 and 3 and reported blank page 2. The original preview, API health, schema, docs and both stateless previews responded successfully. |
| Workspace and graph | Real restarts preserved 12 checked hits with zero maximum score change. Rollback, locks, deletion, recovery and HTTP parity passed. Corpus and local PDF HNSW returned the expected evidence. The 256-row ANN smoke profile passed. |
| Production browser | Demo and disposable persistent rehearsals with actual server restarts. The dedicated score and map journey issued 11 searches, 3 explicit projections and 2 off-list lookups with one fit, zero history changes and no off-origin traffic. Five viewport sizes had zero measured horizontal overflow. |
| Self-review | Corrected inherited SVG dimensions, dense labels, narrow query wrapping, rank-change visibility, delayed projection reuse and keyboard navigation for identical coordinates. Rechecked the fixture, private path ignores and acknowledgment. Performed all changes in the project checkout. |

The map is exact-search only and capped at 256 displayed points. Browser checks used Chrome emulation. The 8,192-row stress case measured synthetic numerical work. No unseen evaluation or deployment was performed.

## Phase 07 complete · From question to source

Starting point `ef2a506` on main. The [website guide](WEBSITE.md) contains the launcher commands, a one-minute demonstration, the citation rationale, the viewport review and measurement boundaries. The 12 original files, 15 queries and acknowledgment are unchanged. The fixture SHA-256 remains `69169ca8f375ae362738c357e507c68a53dff5946d81e2707f7c3d34636727e4`. No backend ranker, schema or model changes.

| Verification | Observations |
| --- | --- |
| Baseline and final tests | The original 206 lightweight backend, 81 search and 8 Playwright tests passed before and after. Sixteen new controlled tests brought the total to 311 passed, 0 failed, 0 skipped and 0 blocked. Dependency check, Ruff, ESLint, strict TypeScript and Next.js production builds passed. |
| Ingestion, search and preview | Both ingestion demonstrations reconstructed original slices. Bundled and local PDF HNSW queries and the 256-row smoke benchmark ran. The frozen CLI evaluation matched the complete prior evaluation. The existing preview served its homepage, metadata, health, Swagger, OpenAPI and both preview endpoints with workspace disabled. |
| Numerical regression | Independent checks covered 225 pairs, 675 mixed scores and 75 orders. Maximum absolute cosine error was 1.0392 × 10⁻⁷ rounded up. All 15 top-three semantic sets agreed. HTTP parity covered 671 returned spans with zero score or order differences. HNSW recovered 45/45 exact top-three neighbors on this fixture. |
| Real service | `./scripts/check-workspace.sh` recovered 12 hits across restart with maximum score change 0. The lock test waited 323.76 ms and recovery reached revision 5. API RSS was 80.17 MiB before the model, 552.88 MiB with warm exact search and 553.30 MiB with both indexes. These figures exclude the browser and Next.js. |
| Real browser | `./scripts/check-workspace-web.sh` passed all four scenarios with real MiniLM, FAISS and isolated SQLite. The demo began with 12 documents, 15 occurrences, zero history and a cold encoder. Its additional note survived reload and a second tab. The separate personal rehearsal started empty. Two actual API restarts recovered the note and citation, then verified PDF absence. |
| Interaction and privacy | Preview and cancellation left document counts unchanged. The same phrase occurred on PDF pages 1 and 3 with no mark on blank page 2. A rejected stale edit retained its draft. The old token disappeared after edit. Replacing one of two files with identical names kept the other searchable. Opt-in history replay used the current revision without duplication. Browser traffic stayed on the local origins. The test query sentinel stayed out of URLs and console, and local and session storage stayed empty. |
| Launcher | A busy pinned port failed safely. A forced 413 while seeding removed the scratch directory and preserved an inherited database sentinel. Terminating the disposable personal API stopped its paired web child and preserved the rehearsal database. Ctrl-C stopped both owned services. The pre-existing preview continued running. |

**Live ranking checks** used Compare, 15 results per method and weight 0.50 before any additional import. All methods referred to the same occurrence within each row. These are development checks with no generalization claim.

| Target | Keyword rank and BM25 | Meaning rank and cosine | Hybrid rank and score |
| --- | ---: | ---: | ---: |
| Q04 · 03-facing-yorkers.txt | 7 · 1.743195 | 1 · 0.652583 | 1 · 0.598331 |
| Q11 · 09-wicketkeeping.txt | 5 · 2.217832 | 12 · 0.364723 | 9 · 0.270021 |

The complete page-1 match [0, 423) was verified and copied with title, version and span. On this 8 GB M3 the first submit reached a laid-out result in 4,223.80 ms and the verified mark in 4,255.20 ms. The median of 12 warm repeats was 30.35 ms for both measurements at animation-frame resolution. The unchanged snapshot and exact index built once. The separate API-only 75-sample warm HTTP median was 3.61 ms.

**Corrections during review** included an initial standalone ranking render failure, excessively heavy full-page shading, crowded compact controls, unbounded title height, missing browser globals in the live test lint configuration and five initial assertions that also matched the framework's route announcer. Tests now target the workspace alert. An ambiguous first write keeps its draft when reconciliation changes the collection from empty to populated. Separate controlled tests check that a confirmed save followed by detail or indexing failure can recover without a second write. Final reruns passed.

The website remains local, single-user and plaintext. The launchers require installed dependencies and the model setup for live inference. Chromium touch and zoom checks are emulated. Phase 08 retains detailed score contributions and an embedding projection. Unseen evaluation and public hosting remain pending.

## Phase 06 complete · Local search API and SQLite

Verified on an 8 GB Apple M3, macOS 27.2.1 arm64, Python 3.12.16 and FAISS CPU 1.16.1. The [workspace guide](WORKSPACE.md) covers setup and recovery. The starting commit was `ca4d329`. The baseline was 161 lightweight, 77 optional search and 8 browser tests. The 12 files and question fixture stayed unchanged. Fixture SHA-256 is `69169ca8f375ae362738c357e507c68a53dff5946d81e2707f7c3d34636727e4`.

### Verification

| Check | Result |
| --- | --- |
| `./scripts/check.sh` | Dependencies, Ruff, ESLint, strict types, Next.js production build, 206 lightweight and 8 Playwright tests passed. The same 206 passed in a separate development-only install without ML packages. |
| `./scripts/check-search.sh` | 81 passed. The real aggregate quota accepted 8,192 occurrences and rejected the next one. All suites combined gave 295 passed, 0 failed, 0 skipped, 0 blocked. |
| Regression commands | Both ingestion demos reconstructed evidence. The CLI comparison matched the full baseline evaluation. Independent float64 cosine error was at most 1.04 × 10⁻⁷ over 225 pairs. Phase 05 smoke completed on 256 synthetic rows. Local file and bundled HNSW queries passed. |
| Real services | Discovery, health, Swagger HTML, OpenAPI, text and PDF previews and the landing page passed. Headless Chrome 159 received three allowed preflights (200) and a rejected one (400). It read both version ETags. Denied JSON and simple multipart writes left state unchanged. |
| `./scripts/check-workspace.sh` | Passed with isolated data, OS-assigned ports, real inference and three process restarts. A test-only missing-model path initially leaked into the isolated encoder import. Restoring both module bindings fixed the test. The complete rerun passed. |

The demo verified 12 ranked hits before and after the first restart, with identical IDs, source slices, revisions and scores (maximum absolute change 0). Physical pages 1 and 3 kept distinct citations. The textless page 2 had no hit. Replacing velvetcrease with ambercrease retained the ID, advanced the version and removed the old lexical match. A stale edit returned 412 and a stale page returned 409. The PDF disappeared from every mode before and after restart. Repeated deletion returned 404. Deleting an identical copy preserved the original’s citation. History stayed empty by default, capped at 50 on opt-in, supported pagination and individual removal, and stayed empty after clear and restart.

SQLite tests covered creation, repeated startup, migration with existing data, refusal of newer or damaged databases, rollback and page cascades. A real held writer returned 503 in 323.15 ms over HTTP with SQLite timeout set to 250 ms. Injected page insertion failure preserved the prior revision. A missing model returned 503 while lexical still worked. During the first successful neural build, competing search and edit requests returned 503 and health completed in 0.365 ms. A different connection committed during a delayed build. The obsolete build returned `REVISION_CHANGED`. An injected build error after another committed deletion left revision 5 readable and unindexed. Retrying reconstructed only the survivor.

### HTTP parity

A separate temporary database received exactly the 12 original files by multipart with their original names and bytes. The labels were evaluated outside the service. All 671 returned hits matched the CLI engine by filename, raw revision, physical page, full evidence interval and excerpt, with maximum absolute score difference 0. Each target rank matched the CLI evaluation. No ordering differences occurred on Q01–Q15. HNSW at breadth 32 recovered all three exact neighbors on each question (45/45). The [larger synthetic results](ANN_BENCHMARK.md) still favor an exact default.

| Ranking | Hit@1 | Hit@3 | Full MRR | Target ranks for Q01 through Q15 in order |
| --- | ---: | ---: | ---: | --- |
| BM25 | 4/15 | 6/15 | 0.422487 | 3, 5, 4, 7, 1, 6, 1, 5, 1, 1, 5, 9, 5, 5, 3 |
| Exact semantic | 8/15 | 10/15 | 0.636349 | 5, 7, 1, 1, 1, 7, 1, 3, 1, 1, 12, 7, 2, 1, 1 |
| Hybrid α = 0.50 | 6/15 | 11/15 | 0.561376 | 3, 6, 1, 1, 1, 7, 1, 3, 1, 1, 9, 6, 3, 3, 2 |

### Worked Q04 citation

The [example search](WORKSPACE.md#search) gave the following first entry of `rankings.semantic` at collection revision 12, with the optional explanation omitted here. IDs belong to that disposable run. The annotated sentence at [44, 116) lies wholly within [0, 423). Fetch page 1 with `?version=1` and use the returned page text to verify the entire excerpt. The same passage ranked seventh by BM25 and first in the blend.

```json
{
  "rank": 1,
  "score": 0.6525832414627075,
  "score_type": "cosine",
  "evidence": {
    "document_id": "5532d99c3cc54013a4fbf955bab14046",
    "version": 1,
    "title": "03-facing-yorkers.txt",
    "filename": "03-facing-yorkers.txt",
    "file_id": "file_fc1194523eeee9ccb2d52f5f86a75545e3f1e9cfce7656a9158b02c2cd0097a0",
    "file_revision": "6520ea0c3093da42e18ce23e87f067e49ff301e5aab5c05462d2527cfcc2859f",
    "page_id": "doc_060793e90c9de3ee6c00f2c47bf34dae1a1637e69ab2d9b6901d3d1f8f0198e5",
    "page_number": 1,
    "page_text_revision": "6520ea0c3093da42e18ce23e87f067e49ff301e5aab5c05462d2527cfcc2859f",
    "extractor_version": "utf8-verbatim-v1",
    "processing_version": "char-v1:600:100",
    "passage_id": "psg_5ae6aebfc18f85db10b5d720d6f6f599030e9f7117af2a718c7c5773a2b67af6",
    "child_id": null,
    "occurrence_id": "occ_66aa81d0a627133f069c15e38adc158c15119234b4b704ec9ffceba2915b62ca",
    "source_start": 0,
    "source_end": 423,
    "normalized_start": 0,
    "normalized_end": 423,
    "excerpt": "A yorker reaches the ground near your feet. Keep the bat lift compact and bring the blade down beside the front pad. First protect the base of the stumps. If the ball squeezes into a gap, call early and run.\n\nMark a small landing area with chalk for a throwdown drill. Mix full tosses with balls that dip into the marked area. A low full toss gives you room to drive, while a true yorker calls for a quick, short downswing."
  }
}
```

### Timing and memory

One local run of the live check. The 15-passage server reached HTTP health in 237.33 ms from process launch. After the uploads, the first exact semantic request took 2,537.43 ms including snapshot preparation (4.52 ms), native imports, model verification and initialization (2,433.08 ms) and index construction (93.92 ms including 91.67 ms for document encoding). This was a cold process with local files. OS caches were uncontrolled.

One warmup pass then five measured passes over the 15 questions used a single keep-alive HTTPX2 client, exact semantic k = 3, no history or explanations. Times use a monotonic clock and inclusive interpolated percentiles. The query count rose from 1 to 91 including warmup. One encoder, one snapshot, two document batches, one vector build and one exact build throughout. Later graph requests added one graph and reused the same encodings. Serving and restarted processes reported one OpenMP runtime and one thread each.

| Stage | Samples | Median ms | p95 ms |
| --- | ---: | ---: | ---: |
| Search HTTP including request and response JSON | 75 | 3.908 | 4.218 |
| Query embedding | 75 | 2.893 | 3.067 |
| Exact lookup with validation and mapping | 75 | 0.061 | 0.076 |
| Server ranking including embedding and hit construction | 75 | 2.997 | 3.186 |
| Index rebuild work | 75 | 0.000 | 0.000 |
| Separate health HTTP control | 75 | 0.273 | 0.327 |

Stages overlap. The health control includes loopback transport, client and framework overhead. Pure network time was not isolated. Serving PID RSS samples from `ps` were 80.20 MiB before encoder load, 550.50 MiB after warm exact queries and 538.77 MiB after comparison and graph checks. These snapshots fluctuate and cannot establish peak memory or incremental graph cost.

In the separate note and PDF demo, single HTTP requests took 1.67 ms to save the note, 3.05 ms to save the PDF, 1.70 ms to replace the note and 0.86 ms to delete the PDF. These include validation, extraction as applicable and commit. Index reconstruction is deferred. The three subsequent launches reached health in 231.75, 235.59 and 225.61 ms. The first semantic request after restart took 2,436.53 ms including lazy reconstruction.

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

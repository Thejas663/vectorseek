# Roadmap

Phase 01 and Phase 02A are implemented. Phase 02 remains open until file extraction is verified. Each later milestone needs evidence from this repository before it can be marked complete.

| Phase | Scope | Completion criteria |
| --- | --- | --- |
| 01 | Engineering foundation and identity | Reproduce both installs, pass lint, type checks, build and tests, inspect five viewport sizes and demonstrate live recovery. |
| 02A | Plain-text ingestion | Validate, normalize and chunk text with deterministic IDs and reconstructable spans. Verify duplicate handling, bounded preview requests and the local demonstration. |
| 02B | File and PDF extraction | Extract bounded file and page fixtures. Verify file revisions, page references and source spans through the existing text pipeline. Reject malformed, unsupported and empty files predictably. |
| 03 | Exact semantic retrieval | Batch all-MiniLM-L6-v2 on CPU, normalize vectors, cache by revision and compare FAISS exact top-k against direct cosine calculations on a fixture. |
| 04 | Lexical and hybrid ranking | Test BM25 term matching, candidate deduplication, missing scores, normalization, ties and hybrid weight endpoints. Compare all three modes on the same coaching notes. |
| 05 | Approximate retrieval | Measure HNSW recall against the exact baseline over named parameter settings. Record build time, memory and warm-query latency separately. |
| 06 | Search API and persistence | Publish typed search and document contracts. Verify SQLite restart recovery, search history, deletion and index consistency. |
| 07 | Search workspace | Exercise document management, search controls and passage inspection with keyboard and phone layouts, including empty and failed states. |
| 08 | Explainability and exploration | Reconcile displayed rank contributions with computed values. Compare modes and connect a labeled embedding projection back to source passages. |
| 09 | Evaluation and reliability | Version a labeled evaluation set, reproduce quality and latency reports, add CI checks and test recovery after indexing failures. |
| 10 | Release and portfolio | Verify a clean deployment within stated resource limits, document rollback and reproduce the demonstration from a release tag. |

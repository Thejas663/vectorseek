# Roadmap

Phases 01 through 09 cover the original text pipeline, [file preview](FILE_INGESTION.md), [three local rankings](RETRIEVAL.md), the [HNSW comparison](ANN_BENCHMARK.md), the [local API](WORKSPACE.md), the [search website](WEBSITE.md), [score explanations and projection](INSIGHTS.md) and [evaluation and recovery](EVALUATION.md). See [verification evidence](PROGRESS.md). Both v1 holdouts have been scored. Use a fresh evaluation set for future tuning.

| Phase | Scope | Completion criteria |
| --- | --- | --- |
| 01 | Engineering foundation and identity | Reproduce both installs, pass lint, type checks, build and tests, inspect five viewport sizes and demonstrate live recovery. |
| 02A | Plain-text ingestion | Validate, normalize and chunk text with deterministic IDs and reconstructable spans. Verify duplicate handling, bounded preview requests and the local demonstration. |
| 02B | File and PDF extraction | Extract bounded file and page fixtures. Verify file revisions, page references and source spans through the existing text pipeline. Reject malformed, unsupported and empty files predictably. |
| 03 | Exact semantic retrieval | Check token budgets, batch all-MiniLM-L6-v2 on CPU, normalize vectors, cache by text and model settings, and compare FAISS exact top-k against direct cosine calculations on a fixture. Preserve page attribution. |
| 04 | Lexical and hybrid ranking | Independently check BM25 and full-collection fusion by occurrence ID, including missing scores, normalization, ties and raw endpoints. Measure all three modes on the same coaching notes. |
| 05 | Approximate retrieval | Measure HNSW recall against the exact baseline over named parameter settings. Record build time, memory and warm-query latency separately. |
| 06 | Search API and persistence | Publish typed search and document contracts. Verify SQLite restart recovery, search history, deletion and index consistency. |
| 07 | Search workspace | Exercise document management, search controls and passage inspection with keyboard and phone layouts, including empty and failed states. |
| 08 | Explainability and exploration | Reconcile displayed term and score contributions with computed values. Connect a labeled embedding projection back to source passages. |
| 09 | Evaluation and reliability | Version a labeled evaluation set, reproduce quality and latency reports, add CI checks and test recovery after indexing failures. |
| 10 | Release and portfolio | Verify a clean deployment within stated resource limits, document rollback and reproduce the demonstration from a release tag. |

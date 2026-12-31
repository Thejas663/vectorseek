# Local exact semantic retrieval · Phase 03

Search the 12 original cricket notes or one trusted local file. Results are ranked source excerpts. The CLI and Python library run independently of the preview API. There is no search route, hosted inference, public document service or generated answer.

## Reproduce the demo

Use the [project Python 3.12 environment](DEVELOPMENT.md) from the checkout root. The optional lock was compiled and verified on macOS arm64. It includes the development requirements. Only installation and explicit model setup need public downloads.

```sh
backend/.venv/bin/python -m pip install --require-hashes -r backend/requirements-search.txt
./scripts/demo-search.sh --setup
./scripts/check-search.sh
./scripts/demo-search.sh --query "What should I do with my bat when a delivery lands right by my toes?" --top-k 3
./scripts/demo-search.sh --evaluate --json
./scripts/demo-search.sh --benchmark --json
```

Setup uses curl to fetch ten pinned files from Hugging Face. It verifies every SHA-256 digest before replacing a file in `backend/models/minilm/`. Repeating setup verifies existing files. When offline, omit setup and run search directly. Missing or changed weights cause an actionable failure. There is no fallback encoder.

To try the generated three-page PDF, first run the [sample generation command](FILE_INGESTION.md#run-it-locally). For any PDF, TXT or Markdown file, supply a quoted path and an explicit query.

```sh
./scripts/demo-search.sh --file "tmp/pdfs/Running drill.pdf" --query "When should we attempt a second run?" --top-k 3
```

Use `--json` for full metadata on matching excerpts. File mode disables the vector cache. Query text, personal documents and their vectors stay in process memory. Terminal history, redirected output and commands visible to the OS can still disclose private information. Use trusted local PDFs only. The [parser limitations](FILE_INGESTION.md#local-trust-boundary) still apply.

### Python

Start Python with the same single-thread CPU environment as the CLI. The shell settings apply only in this Bash subprocess. On macOS the wheels bundle separate OpenMP runtimes. The launcher directs them to the PyTorch copy before Python starts and disallows duplicate initialization.

```sh
bash -c 'source scripts/search-env.sh && exec "$python" -P -' <<'PY'
from app.ingestion import SourceDocument
from app.retrieval.encoder import MiniLM
from app.retrieval.evidence import document_page
from app.retrieval.index import Search

page = document_page(SourceDocument(title="Drill", text="Call early.  Run hard."))
engine = Search.build((page,), MiniLM())
hit = engine.search("When should I call?", k=1)[0]
print(hit.score, hit.record.source_start, hit.record.source_end, hit.record.excerpt)
PY
```

For files pass `file_pages(ingest_file(source_file))` to `Search.build`. Keep one encoder alive for multiple searches. The library defaults to no disk cache. Only opt in for public material. Page metadata and warning codes remain available in `engine.pages`.

## What the model receives

[MiniLM](https://huggingface.co/sentence-transformers/all-MiniLM-L6-v2/tree/1110a243fdf4706b3f48f1d95db1a4f5529b4d41) uses revision `1110a243fdf4706b3f48f1d95db1a4f5529b4d41`. The [manifest](../backend/app/retrieval/minilm.json) pins safetensors, tokenizer and module definitions. Remote custom code is disabled. Tested versions were Sentence Transformers 6.3.0, PyTorch 2.16.0, Transformers 5.27.1, tokenizers 0.23.3, NumPy 2.6.0 and faiss-cpu 1.16.1.

1. The Phase 02 engine yields normalized text, original spans, stable parent passage IDs and page revisions. The allowlist contains only coaching notes. Filenames, labels and metadata never prefix the model input.
2. Count uncased WordPiece tokens with truncation off, including the two special tokens. The loaded sentence encoder limits sequences to 256. Keep fitting passages intact. Split longer ones at tokenizer offsets with up to 16 content tokens of overlap, retokenize in context and require forward progress. Recheck every input before encoding. Reject blank queries, queries over 4,096 code points or over 256 tokens, and collections above 8,192 occurrences.
3. Map each normalized child span through the original page position map. Re-normalize its source slice and verify equality. Offsets are page-local, zero-based, half-open Python code-point spans. A child keeps its parent ID and gains an ID derived from the parent and bounds. Each occurrence also includes file ID, raw revision and extraction profile. Use different source IDs for independent copies of identical bytes.
4. Encode in CPU batches of up to eight. Use the same attention-mask mean pooling, L2 normalization and contiguous 384-dimensional float32 layout for documents and queries. A real 280-token input yielded windows of 256 and 42 tokens. The integration test observed the actual BERT inputs, including the final phrase `scarlet telescope`.
5. Index every occurrence in `IndexFlatIP`. A row number only addresses the current metadata tuple. Search all rows, reject invalid positions and sort by descending score then occurrence ID for exact ties across the cutoff. Return at most the requested positive k. Empty indexes return no hits. Scores are cosine similarities and can be negative.

Source preservation does not guarantee semantic understanding. Unfamiliar scripts, emoji and long words can map to `[UNK]`. The multilingual overflow case contained two unknown tokens. The English development set does not establish multilingual quality.

## Independent checks

The [frozen fixture](../backend/examples/cricket-dev.json) matches the 8,045-byte JSON appendix exactly, SHA-256 `69169ca8f375ae362738c357e507c68a53dff5946d81e2707f7c3d34636727e4`. Evaluation first checks filenames, original byte revisions, pages, exact quote slices, parent policy and baseline ordinals. A stale label stops the evaluation. Rank uses only the first result matching filename, byte revision, page and **complete quote span**. A quote crossing child boundaries without a containing result is a miss worth zero reciprocal rank.

### Development results

All 15 parent passages fit unchanged. The 15 questions covered 12 notes. All 15 target intervals were covered.

| Metric | Observed |
| --- | ---: |
| Hit@1 | 8/15 (53.33%) |
| Hit@3 | 10/15 (66.67%) |
| Mean reciprocal rank | 9.545238 / 15 = 0.636349 |
| FAISS and NumPy top-three sets equal | 15/15 |
| Maximum absolute difference over 225 scores | 1.03914 × 10⁻⁷ |

| ID | Q01 | Q02 | Q03 | Q04 | Q05 | Q06 | Q07 | Q08 | Q09 | Q10 | Q11 | Q12 | Q13 | Q14 | Q15 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Rank | 5 | 7 | 1 | 1 | 1 | 7 | 1 | 3 | 1 | 1 | 12 | 7 | 2 | 1 | 1 |

Q01, Q02, Q06, Q11 and Q12 missed the first three. **Q11** asks which body part a wicketkeeper moves first. The top passage discusses moving a fielder (0.562905). The supporting line about moving the feet before reaching with the gloves is at `[74, 137)` in the wicketkeeping note, ranked 12th (0.364723). Inspection confirms a ranking miss despite full source coverage. These are small, curated development checks. Reserve separate unseen questions for Phase 09.

The numerical check computes direct float64 cosine from every vector and its norm independently of FAISS. Require absolute error at most `1e-5`. Report any top-k membership difference, allowing only rows within twice that tolerance of the reference cutoff. Tests exercise exact duplicates, near-ties, reordered input, corrupt rows and invalid sentinels.

### Q04 and PDF evidence

| Rank | Page 1 source | Source span | Cosine |
| ---: | --- | --- | ---: |
| 1 | `03-facing-yorkers.txt` | `[0, 423)` | 0.652583 |
| 2 | `09-wicketkeeping.txt` | `[0, 415)` | 0.544935 |
| 3 | `08-swing-bowling.txt` | `[0, 452)` | 0.484279 |

The first result contains `[44, 116)`, “Keep the bat lift compact and bring the blade down beside the front pad.”

Both the generated sample and the original owner PDF were checked locally. Page 2 kept `NO_EXTRACTABLE_TEXT_ON_PAGE` and contributed zero vectors in each. The repeated call has independent occurrences on pages 1 and 3. The original had four rows and the repeated sentence at `[718, 756)` and `[735, 773)` respectively. For the second-run query its top three were page 3 `[0, 515)` at 0.424354, page 1 `[0, 585)` at 0.398903 and page 3 `[415, 820)` at 0.372046. Only one repeated-line occurrence made that top three. No hits were injected. The generated sample returned both of its two rows. Neither PDF is tracked.

## Cost and cache behavior

A fresh process on the 8 GB Apple Silicon Mac used Python 3.12.16, one worker, one OpenMP thread and one encoder. Runtime initialization took 4,473.789 ms including imports, weight verification and 173.767 ms constructing the model from local files. The OS file cache was left intact. `/usr/bin/time -l ./scripts/demo-search.sh --benchmark --json` reported 521,814,016 bytes maximum resident size for the whole process, including native libraries.

| Corpus experiment | Reused rows | Recomputed vectors | Encoder calls | Encode ms |
| --- | ---: | ---: | ---: | ---: |
| Empty cache | 0 | 15 | 2 | 226.016 |
| Warm reload | 15 | 0 | 0 | 0 |
| One public note edited in memory | 14 | 1 | 1 | 6.433 |
| Batch size changed to four | 0 | 15 | 4 | 74.013 |

The warm cache read and validation took 0.196 ms. These are individual runs with different warmup conditions. After one query warmup, five passes through the 15 questions yielded 75 timings and 76 query calls in total. Query encoding took 2.689 ms median and 3.179 ms p95. Index search including validation, ranking and mapping took 0.038 ms median and 0.050 ms p95. These timings describe 15 rows only.

The ignored `backend/embeddings/cricket.vectors` file holds up to 256 unique vectors within 512 KiB. SHA-256 of exact text selects a row under an encoder signature covering model files, versions and processing settings. A checked JSON header maps sorted unique digests to little-endian float32 rows. Read a bounded byte count, verify the checksum, shape, dtype and finite unit norms, and rebuild invalid entries. Publish a complete replacement atomically. Never deserialize executable objects. Rebuild all occurrence metadata from current sources on every run. A warm run still loads the encoder for the query.

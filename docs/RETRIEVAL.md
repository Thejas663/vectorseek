# Local retrieval · Phase 05

Search the 12 original cricket notes or one trusted local file. Results are ranked source excerpts. The CLI and Python library run independently of the preview API. The [local workspace](WORKSPACE.md) reuses these rankers over explicitly saved SQLite sources. Inference is local. Results contain original evidence.

The [interactive score and map guide](INSIGHTS.md) follows these same rankings through normalization, raw endpoints, per-term calculations and a deliberately lossy projection.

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

## Optional HNSW semantic search

The original commands retain exact semantics and the original JSON fields. Select `--index hnsw` for an approximate semantic query. Use `--index exact` for an explicit flat query. The CLI can summarize a local file after [creating the sample](FILE_INGESTION.md#run-it-locally).

```sh
./scripts/demo-search.sh --query "What should I do with my bat when a delivery lands right by my toes?" --index hnsw --top-k 3 --ef-search 32 --json
./scripts/demo-search.sh --file "tmp/pdfs/Running drill.pdf" --query "When should we attempt a second run?" --index hnsw --top-k 3
./scripts/benchmark-ann.sh --profile smoke --json
./scripts/benchmark-ann.sh --profile full --json
```

To build just the graph in Python, use the same launcher and `page` from the example above. Create the encoder once in that process and omit `Search.build`.

```python
from app.retrieval.evidence import prepare
from app.retrieval.hnsw import GraphConfig, HNSWIndex
from app.retrieval.vectors import document_vectors

encoder = MiniLM()
records = prepare((page,), encoder.budget)
vectors, stats = document_vectors(records, encoder)
graph = HNSWIndex(records, vectors, GraphConfig(m=16, ef_construction=128, ef_search=32))
result = graph.search(encoder.query("When should I call?"), k=3)
print(result.effective_k, result.ef_search, result.warning)
for hit in result.hits:
    print(hit.record.occurrence_id, hit.record.source_start, hit.score, hit.record.excerpt)
```

`--m` controls graph connectivity (2–64, default 16). `--ef-construction` controls construction breadth (M–512, default 128). `--ef-search` controls query breadth (1–8,192, default 32). Validate positive integer k. The native call requests min(k, N) and raises breadth to at least that number before the call. An empty collection returns no hits. JSON reports requested and effective counts, effective breadth, metric, dimension, threads, seed, build time, warnings and every returned record.

The graph searches once. Ignore native sentinel −1 and warn about shortages. Reject other invalid IDs, repeated rows and nonfinite valid scores before indexing metadata. Sort returned scores descending with occurrence ID as the tie-breaker. An unvisited tied row can remain outside the list. No exhaustive scan, retry or exact fill occurs. Use a single thread per instance because breadth is configured on the graph. Only the public coaching vectors use the existing disk cache.

The graph cannot supply the complete collection required for hybrid normalization. Index selection therefore applies to standalone semantic queries only. Use the [benchmark report](ANN_BENCHMARK.md) for the labeled comparison, synthetic sweep, memory measurements and limitations. The 15 coaching questions remain development data.

## Comparing three rankings

Run from the repository root after setup. Omit all new flags for the original semantic output. `--mode semantic` selects the same scores in the new format. Choose `--mode` or `--compare`. A query may set a finite semantic weight from 0 to 1 for hybrid or comparison. Evaluation and benchmark use fixed settings.

```sh
./scripts/demo-search.sh --query "What should a wicketkeeper move first when collecting a delivery?" --compare --top-k 3 --explain
./scripts/demo-search.sh --query "gloves before reaching" --mode lexical --top-k 3
./scripts/demo-search.sh --query "What should I do with my bat when a delivery lands right by my toes?" --mode hybrid --alpha 0.5 --explain --json
./scripts/demo-search.sh --file "tmp/pdfs/Running drill.pdf" --query "When should we attempt a second run?" --compare --top-k 3
./scripts/demo-search.sh --evaluate --compare --json
./scripts/demo-search.sh --benchmark --compare --json
```

The terminal shows L, S and H ranks across all occurrences even for a small displayed top-k. A dash means unranked. Use `--top-k 15` to inspect Q11's target. `--json` includes full precision, `null` for absent ranks, original excerpts, normalized text, both span pairs, page identity, file revision, parent and child IDs. An endpoint's `score` is raw. The `sum` field always reports the weighted normalized calculation. These relative scores depend on the query and collection and have no probability interpretation.

In the Python example above, reuse the built engine for a weight sweep.

```python
from app.retrieval.comparison import CompareSearch

both = CompareSearch(engine)
answer = both.score("When should I call?", verify=True)
for alpha in (0, 0.25, 0.5, 0.75, 1):
    print(alpha, [(h.record.occurrence_id, h.score) for h in answer.channels.rank(alpha)])
```

### What matches

`BM25(records)` uses the standard library on prepared records. The lexical CLI also uses the pinned `tokenizers` package and checksums `tokenizer.json` and `sentence_bert_config.json` for identical windows and query limits. It performs zero neural forward passes and never opens the embedding cache. Tests check the standalone tokenizer against the loaded model on the corpus and a multilingual overflow case. Comparison and hybrid modes load both channels, including at the endpoints, to explain the scores.

- Index only `Record.text`. Analyzer `nfc-casefold-alnum-v1` applies NFC, then case folding, then extracts contiguous Unicode letters and numbers. `36_24` yields `36` and `24`. Hyphens, apostrophes and marks that remain separate after composition and folding break runs. Contiguous letters in scripts without spaces can form one long term. This limits linguistic coverage. Never use transformed positions for citations.
- Keep all terms. Sort distinct query terms once. No stemming, synonym expansion or cricket rules. Each posting maps an occurrence ID to its term frequency. Posting size gives document frequency. Count every occurrence in N, even those with zero terms. Without a posting the contribution is zero. An empty vocabulary cannot divide by zero. No analyzed terms and no matching postings have distinct messages.
- For each matching term use natural logs, `k1 = 1.2` and `b = 0.75`. Compute `idf = log(1 + (N − df + 0.5)/(df + 0.5))` and `f = 1 − b + b × length / average_length`. Add `idf × tf × (k1 + 1) / (tf + k1 × f)` once. Only positive totals enter the lexical ranking.
- Join complete results by occurrence ID. Reject duplicates, unknown rows, mismatched evidence, nonfinite scores and incomplete semantic coverage. Repeated text and overlapping children remain separate. Compute `L = BM25 / max(BM25)` and `S = (cosine − min(cosine)) / (max(cosine) − min(cosine))` across all rows. A zero denominator contributes zero. Equal positive lexical values all normalize to one. Preserve negative raw cosines.
- For a mixed weight, sort all rows by `(1 − alpha) × L + alpha × S` descending, breaking exact ties by ascending occurrence ID. An absent lexical posting contributes zero. With no matches keep the semantic order. At 0 and 1 return the original lexical and semantic lists with their raw scores. Only then apply k. A test case places a passage fourth in both channels and first in the blend.

### Phase 04 measurements

Each question used one real query embedding, one FAISS scan and one lexical lookup for the entire sweep. All 15 original passages fit the model budget. The [frozen evidence rules](#independent-checks) and all labels are unchanged. Coverage tests the indexed spans before retrieval. Rank is the first full match. Missing evidence or an unranked target contributes zero to MRR and remains in the denominator.

| Mode | Coverage | Hit@1 | Hit@3 | Full MRR |
| --- | ---: | ---: | ---: | ---: |
| Lexical | 15/15 | 4/15 | 6/15 | 0.422487 |
| Semantic | 15/15 | 8/15 | 10/15 | 0.636349 |
| Hybrid, fixed 0.50 | 15/15 | 6/15 | 11/15 | 0.561376 |

| Question | Lexical | Semantic | Hybrid |
| --- | ---: | ---: | ---: |
| Q01 | 3 | 5 | 3 |
| Q02 | 5 | 7 | 6 |
| Q03 | 4 | 1 | 1 |
| Q04 | 7 | 1 | 1 |
| Q05 | 1 | 1 | 1 |
| Q06 | 6 | 7 | 7 |
| Q07 | 1 | 1 | 1 |
| Q08 | 5 | 3 | 3 |
| Q09 | 1 | 1 | 1 |
| Q10 | 1 | 1 | 1 |
| Q11 | 5 | 12 | 9 |
| Q12 | 9 | 7 | 6 |
| Q13 | 5 | 2 | 3 |
| Q14 | 5 | 1 | 3 |
| Q15 | 3 | 1 | 2 |

The blend recovered **Q01** at the top-three cutoff and lost none. Its target matched seven words including *field*, *before* and *partner*, giving L = 0.737192 and S = 0.504462. **Q11** improved most by rank. **Q14** regressed most, from first to third. Its second-run drill matched *a*, *drill* and *for* for L = 0.389943 and S = 1. The chasing note matched *drill*, *runs*, *two* and *a*, scoring 0.820179 against the target's 0.694972. Q15 also lost first place, and Q13 fell one position. These movements explain why top-three success improved while reciprocal rank fell.

| Semantic weight | Hit@1 | Hit@3 | Full MRR |
| ---: | ---: | ---: | ---: |
| 0 | 4/15 | 6/15 | 0.422487 |
| 0.25 | 4/15 | 7/15 | 0.449683 |
| **0.50** | **6/15** | **11/15** | **0.561376** |
| 0.75 | 7/15 | 10/15 | 0.623362 |
| 1 | 8/15 | 10/15 | 0.636349 |

The primary weight was fixed before inference. The sensitivity table describes these 15 development questions only. Preserve unseen questions for Phase 09.

### Two worked results

**Q04, the yorker.** Page 1 of `03-facing-yorkers.txt` contains “Keep the bat lift compact and bring the blade down beside the front pad.” The whole record `[0, 423)` matched *a* (0.059228), *bat* (1.237560) and *with* (0.446407). BM25 was 1.743195, seventh. Dividing by 8.863896 gives L = 0.196662. The cosine 0.652583 was the maximum over [0.316165, 0.652583], giving S = 1. The blend is 0.098331 + 0.500000 = **0.598331**. The lexical winner scored the minimum cosine and finished second at 0.500000. The yorker stayed first.

**Q11, the wicketkeeper.** Page 1 of `09-wicketkeeping.txt` contains “Move the feet towards the line before reaching with the gloves.” The whole record `[0, 415)` matched *a* (0.056257), *first* (0.897580) and *move* (1.263995). *First* occurs later in the drill. The body lacks *wicketkeeper*, *collecting* and *delivery*. The filename hints at the role but contributes nothing. BM25 was 2.217832, fifth, so L = 2.217832 / 5.942088 = 0.373241. Cosine was 0.364723, twelfth, so S = (0.364723 − 0.325048) / (0.562905 − 0.325048) ≈ 0.166801. Using full precision, 0.186620585 + 0.083400679 ≈ **0.270021**, ninth. The field-placement passage matched *delivery* and *move* and had the highest cosine. Its 0.804734 won. We can quantify the contribution without inferring why the network produced that cosine.

The separate **gloves before reaching** query ranked the wicketkeeping record first in all modes. BM25 was 6.503096 from *gloves* 3.246820, *before* 0.897580 and *reaching* 2.358696. Cosine was 0.538270. This unscored example illustrates direct overlap. A query with no overlap produces an empty lexical list and leaves semantic order intact in a mixed ranking.

### Numerical verification and cost

`./scripts/check.sh` checks the hand examples and 98 tiny BM25 pairs, including zero rows. The exhaustive scorer scans words by Unicode category, recomputes frequencies and uses the algebraically equivalent `log((N + 1)/(df + 0.5))`. Maximum difference was 2.22 × 10⁻¹⁶. `./scripts/check-search.sh` verifies every frozen row with real embeddings and independently ranks arrays with NumPy.

| Check | Count | Maximum absolute error | Tolerance |
| --- | ---: | ---: | ---: |
| BM25 against exhaustive scan | 225 | 3.55 × 10⁻¹⁵ | 1e-12 |
| FAISS against direct float64 cosine | 225 | 1.04 × 10⁻⁷ | 1e-5 |
| Mixed scores using exhaustive BM25 and raw FAISS | 675 | 2.22 × 10⁻¹⁶ | 1e-12 |
| Weighted contributions and sums | 675 | 2.22 × 10⁻¹⁶ | 1e-12 |
| Mixed scores using exhaustive BM25 and direct cosine | 675 | 3.58 × 10⁻⁷ | 1e-5 |

All 75 full orders, 30 raw endpoint checks and 15 semantic top-three sets agreed. The CLI subprocess tests reconstruct scores from JSON and check private file searches leave the public cache untouched.

Both PDF examples were prepared with the standalone and model tokenizers before inspecting ranks. Both retained page 2's warning and zero rows there. The repeated call kept independent identities on pages 1 and 3. The generated file has two records and hybrid returned pages 3 then 1. The original has four records. For the second-run query hybrid returned page 1 `[0, 585)` at 0.934230, page 3 `[0, 515)` at 0.570990 and page 3 `[415, 820)` at 0.436922. Only the third contains the repeated call. No results were inserted.

The comparison benchmark ran on an Apple M3 with 8 GB RAM, Python 3.12.16, one CPU thread and 15 records. `/usr/bin/time -l ./scripts/demo-search.sh --benchmark --compare --json` reported 530,481,152 bytes maximum resident size. Runtime initialization was 3,938.463 ms including 167.483 ms model construction. In this warm-cache process preparation took 3.677 ms, validated document vectors 0.818 ms, FAISS construction 0.365 ms and BM25 construction 0.355 ms. All 15 vectors were reused with zero document calls. A separate temporary empty cache required two calls and 219.825 ms encoding. Its warm reload was byte-identical.

| Warm path at k = 3 | Samples | Median ms | p95 ms | Query encoder calls including warmup |
| --- | ---: | ---: | ---: | ---: |
| Lexical alone, including budget check | 75 | 0.0522 | 0.0692 | 0 |
| Semantic alone | 75 | 2.8829 | 3.0720 | 90 |
| Hybrid alone | 75 | 2.9369 | 3.1873 | 90 |
| Three rankings together | 75 | 3.1181 | 3.7626 | 90 |
| ↳ Lexical lookup | 75 | 0.0470 | 0.0686 | — |
| ↳ Query embedding | 75 | 2.9679 | 3.5333 | — |
| ↳ FAISS, validation and mapping | 75 | 0.0593 | 0.0958 | — |
| ↳ Join, normalization and fusion | 75 | 0.0347 | 0.0433 | — |

Each path had its own full warmup pass and five measured passes through all 15 questions. Query processing is included. Indexing, formatting, disk output and reference calculations are excluded. The last four rows break down the shared run. Percentiles are independent. Model startup dominates short-lived commands, and full ranking requires work proportional to the collection plus sorting. These timings describe this small local workload only.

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

The following Phase 03 semantic baseline used the original `--benchmark` command. For timings across modes, see [Phase 04 numerical verification and cost](#numerical-verification-and-cost).

A fresh process on the 8 GB Apple Silicon Mac used Python 3.12.16, one worker, one OpenMP thread and one encoder. Runtime initialization took 4,473.789 ms including imports, weight verification and 173.767 ms constructing the model from local files. The OS file cache was left intact. `/usr/bin/time -l ./scripts/demo-search.sh --benchmark --json` reported 521,814,016 bytes maximum resident size for the whole process, including native libraries.

| Corpus experiment | Reused rows | Recomputed vectors | Encoder calls | Encode ms |
| --- | ---: | ---: | ---: | ---: |
| Empty cache | 0 | 15 | 2 | 226.016 |
| Warm reload | 15 | 0 | 0 | 0 |
| One public note edited in memory | 14 | 1 | 1 | 6.433 |
| Batch size changed to four | 0 | 15 | 4 | 74.013 |

The warm cache read and validation took 0.196 ms. These are individual runs with different warmup conditions. After one query warmup, five passes through the 15 questions yielded 75 timings and 76 query calls in total. Query encoding took 2.689 ms median and 3.179 ms p95. Index search including validation, ranking and mapping took 0.038 ms median and 0.050 ms p95. These timings describe 15 rows only.

The ignored `backend/embeddings/cricket.vectors` file holds up to 256 unique vectors within 512 KiB. SHA-256 of exact text selects a row under an encoder signature covering model files, versions and processing settings. A checked JSON header maps sorted unique digests to little-endian float32 rows. Read a bounded byte count, verify the checksum, shape, dtype and finite unit norms, and rebuild invalid entries. Publish a complete replacement atomically. Never deserialize executable objects. Rebuild all occurrence metadata from current sources on every run. A warm run still loads the encoder for the query.

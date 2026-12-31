# When does HNSW help? · Phase 05

**Keep exact search as the default.** On 256 synthetic passages exact lookup beat the smoke graph. At 8,192, B16 won the prespecified lookup criterion but missed all ten neighbors on at least one query. In a separate text-to-results comparison, the higher-recall B64 graph saved only 0.045 ms at the median in the first run. A graph also needs time to build on every fresh CLI invocation.

## Reproduce

Use the [offline search setup](RETRIEVAL.md#reproduce-the-demo) and run from the checkout root. Both profiles include the original labeled evaluation. Only the full profile makes the scaling decision.

```sh
./scripts/benchmark-ann.sh --profile smoke --json
/usr/bin/time -l ./scripts/benchmark-ann.sh --profile full --json
./scripts/check.sh
./scripts/check-search.sh
```

Measured on an 8 GB Apple M3 running macOS 27.2.1 arm64, Python 3.12.16, FAISS CPU 1.16.1 and the [pinned MiniLM stack](RETRIEVAL.md#what-the-model-receives). Each process used one local CPU encoder, batches of at most eight and one OpenMP thread. Both runs used offline model files, no disk vector cache and the ordinary OS file cache. No graph or query was persisted by the benchmark.

## Labeled coaching notes

All 15 original quote intervals were covered by the 15 indexed occurrences. Check the frozen labels and byte revisions before scoring. Each question used one shared embedding. The graph used M 16, efConstruction 128 and efSearch 32, fixed in advance.

| Method | Hit@1 | Hit@3 | MRR@3 | Strict neighbor R@1 | Strict neighbor R@3 |
| --- | ---: | ---: | ---: | ---: | ---: |
| Exact | 8/15 | 10/15 | 0.588889 | 1.000 | 1.000 |
| HNSW B32 | 8/15 | 10/15 | 0.588889 | 1.000 | 1.000 |

No ordered top three changed. Q04 retained the yorker passage at 0.652583, followed by wicketkeeping and swing bowling. Q11 returned field placement, building an innings and playing spin. Its supporting wicketkeeping passage ranked 12th in the complete exact order. HNSW requested only three. Recall measures agreement with exact neighbors. Evidence scoring separately checks the right file, byte revision, physical page and complete quotation span. The [full semantic MRR](RETRIEVAL.md#phase-04-measurements) includes ranks below three.

## Synthetic workload and protocol

The [generator](../backend/examples/ann_workload.py) uses `club-practice-v1` and seed 1729. It shuffles 32 coaching cues × 8 groups × 8 settings × 4 practice methods. A separate set of 32 related prompts × 4 phrasings supplies 128 fixed queries. Templated passages form dense groups of competitors. There are no relevance labels or numeric identifiers in the synthetic texts. These results measure approximation on this distribution only.

Each source passed through ingestion and token-aware preparation, yielding one occurrence. The first 1,024 of 8,192 shuffled rows form the smaller full-profile input. The same float32 unit vectors and row order feed every index. The full run had 8,192 unique IDs, no duplicate texts or byte-identical vectors, 21–32 document tokens and 12–21 query tokens. All 128 queries were distinct with zero normalized document overlap.

| Synthetic input | SHA-256 of ordered UTF-8 texts joined by LF, no trailing LF |
| --- | --- |
| 1,024 documents | `857c9bced2e7c8d84c32a29089704c8ef63c75cc051dd929329be924afae4838` |
| 8,192 documents | `ec4a3d304f425cf7c7f820b04124eb5ec3f4cc1c731e38331ea88eb99b961cca` |
| 128 queries | `085581e0f0943b58345a3ee72b49e17464cbb9f1bbed355ebd12433a906de9f6` |

- A uses M 8 and construction breadth 64. B uses 16 and 128. C uses 32 and 128. The suffix specifies efSearch. Insert the shuffled matrix with one `add` per index, seed the FAISS graph level generator with 1729, verify runtime settings and reuse each graph across all four breadths. FAISS versions, CPU arithmetic, thread count and insertion order can affect reproducibility.
- The [timing harness](../backend/examples/ann_experiment.py) uses `perf_counter_ns` and one contiguous 1 × 384 query per native call. Both `IndexFlatIP` and `IndexHNSWFlat` request ten inner products. The application's global exact tie sort stays outside the timing comparison. One warmup and five measured passes give 640 samples per configuration. Each pass shuffles the configuration order and uses a common predetermined query order. Setup, serialization, reference checks and formatting are excluded.
- The [oracle](../backend/examples/ann_reference.py) computes float64 dot products and explicit norms one query at a time. Canonical order is descending cosine then ascending occurrence ID. Strict recall counts distinct matching IDs divided by min(k, N), retaining the denominator for shortages. Empty collections are excluded and counted. For tie credit, scores above the cutoff plus 1e-5 are required. Scores within 1e-5 can fill only the remaining slots. This protects a missed required neighbor.
- The first full run is reported below. R1 and R3 are **prefixes of the k = 10 request**. R10 is mean strict recall. Tie10 uses the boundary rule. Imperfect and worst refer to strict R10 across 128 queries. All settings had zero shortages and zero exclusions. Tie-aware and strict results agreed except for A16 at 8,192, where 42 queries were tie-aware imperfect and the worst remained zero. JSON includes all prefix statistics.
- Timing cells give **median / p95 in microseconds**. Map includes native ID validation, evidence mapping and ordering returned ties. Combined covers lookup through mapped results with precomputed vectors. Speedup divides the flat lookup median by the graph lookup median. Percentiles are calculated independently.

### Synthetic · 1,024 passages

| Index | R1 | R3 | R10 | Tie10 | Imperfect | Worst | Lookup µs | Map µs | Combined µs | Speedup |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| flat | 1.00000 | 1.00000 | 1.00000 | 1.00000 | 0 | 1.0 | 23.92 / 25.75 | 4.17 / 4.42 | 28.04 / 30.25 | 1.00× |
| A16 | 0.96094 | 0.95052 | 0.93672 | 0.93672 | 47 | 0.1 | 8.50 / 10.79 | 4.12 / 5.17 | 12.67 / 15.89 | 2.81× |
| A32 | 0.99219 | 0.98958 | 0.99375 | 0.99375 | 6 | 0.7 | 13.19 / 15.42 | 4.08 / 4.50 | 17.29 / 20.59 | 1.81× |
| A64 | 1.00000 | 1.00000 | 0.99922 | 0.99922 | 1 | 0.9 | 23.29 / 25.46 | 4.12 / 4.42 | 27.46 / 30.01 | 1.03× |
| A128 | 1.00000 | 1.00000 | 1.00000 | 1.00000 | 0 | 1.0 | 44.62 / 48.00 | 4.12 / 4.50 | 48.77 / 53.09 | 0.54× |
| B16 | 0.99219 | 0.97917 | 0.96484 | 0.96484 | 27 | 0.4 | 10.21 / 12.63 | 4.25 / 5.33 | 14.46 / 18.05 | 2.34× |
| B32 | 1.00000 | 1.00000 | 0.99766 | 0.99766 | 3 | 0.9 | 15.77 / 18.63 | 4.25 / 4.83 | 20.00 / 24.09 | 1.52× |
| B64 | 1.00000 | 1.00000 | 1.00000 | 1.00000 | 0 | 1.0 | 26.88 / 29.75 | 4.25 / 4.79 | 31.12 / 34.92 | 0.89× |
| B128 | 1.00000 | 1.00000 | 1.00000 | 1.00000 | 0 | 1.0 | 49.38 / 54.02 | 4.25 / 4.71 | 53.58 / 60.46 | 0.48× |
| C16 | 0.98438 | 0.98177 | 0.96797 | 0.96797 | 29 | 0.6 | 10.29 / 12.46 | 4.12 / 4.88 | 14.50 / 17.39 | 2.32× |
| C32 | 1.00000 | 0.99740 | 0.99453 | 0.99453 | 6 | 0.8 | 16.08 / 19.09 | 4.17 / 4.83 | 20.25 / 24.79 | 1.49× |
| C64 | 1.00000 | 1.00000 | 1.00000 | 1.00000 | 0 | 1.0 | 27.21 / 30.55 | 4.21 / 4.75 | 31.33 / 36.13 | 0.88× |
| C128 | 1.00000 | 1.00000 | 1.00000 | 1.00000 | 0 | 1.0 | 49.25 / 53.67 | 4.12 / 4.54 | 53.42 / 58.23 | 0.49× |

### Synthetic · 8,192 passages

| Index | R1 | R3 | R10 | Tie10 | Imperfect | Worst | Lookup µs | Map µs | Combined µs | Speedup |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| flat | 1.00000 | 1.00000 | 1.00000 | 1.00000 | 0 | 1.0 | 181.04 / 212.93 | 5.04 / 8.04 | 185.92 / 219.18 | 1.00× |
| A16 | 0.91406 | 0.91146 | 0.89609 | 0.89687 | 43 | 0.0 | 12.23 / 21.89 | 4.17 / 5.46 | 16.50 / 27.68 | 14.80× |
| A32 | 0.97656 | 0.97396 | 0.97187 | 0.97187 | 13 | 0.0 | 19.50 / 35.61 | 4.17 / 5.67 | 23.94 / 41.35 | 9.28× |
| A64 | 1.00000 | 0.99740 | 0.99375 | 0.99375 | 4 | 0.5 | 30.50 / 51.88 | 4.38 / 4.84 | 34.92 / 57.35 | 5.94× |
| A128 | 1.00000 | 1.00000 | 1.00000 | 1.00000 | 0 | 1.0 | 57.29 / 97.34 | 4.62 / 5.83 | 62.29 / 102.61 | 3.16× |
| B16 | 0.94531 | 0.96615 | 0.95078 | 0.95078 | 24 | 0.0 | 14.42 / 26.72 | 4.17 / 5.25 | 18.71 / 32.54 | 12.56× |
| B32 | 0.99219 | 0.99219 | 0.98672 | 0.98672 | 6 | 0.0 | 23.35 / 41.88 | 4.33 / 4.88 | 27.69 / 47.75 | 7.75× |
| B64 | 1.00000 | 1.00000 | 1.00000 | 1.00000 | 0 | 1.0 | 35.92 / 60.96 | 4.46 / 5.17 | 40.42 / 66.09 | 5.04× |
| B128 | 1.00000 | 1.00000 | 1.00000 | 1.00000 | 0 | 1.0 | 68.00 / 111.46 | 4.79 / 6.30 | 72.85 / 116.83 | 2.66× |
| C16 | 0.96094 | 0.97135 | 0.96094 | 0.96094 | 18 | 0.0 | 17.58 / 28.75 | 4.21 / 5.71 | 22.15 / 34.67 | 10.30× |
| C32 | 1.00000 | 1.00000 | 0.99844 | 0.99844 | 1 | 0.8 | 25.21 / 42.85 | 4.33 / 6.08 | 29.69 / 50.92 | 7.18× |
| C64 | 1.00000 | 1.00000 | 1.00000 | 1.00000 | 0 | 1.0 | 41.17 / 68.75 | 4.54 / 5.75 | 45.90 / 74.72 | 4.40× |
| C128 | 1.00000 | 1.00000 | 1.00000 | 1.00000 | 0 | 1.0 | 71.56 / 111.43 | 4.62 / 5.58 | 76.25 / 118.76 | 2.53× |

### Decision and a genuine miss

At 8,192 rows, all graphs except A16 reached mean strict R10 ≥ 0.95. B16 had the lowest qualifying lookup p95, **26.72 µs** against flat **212.93 µs**. In a second offline full run the same rule selected B16 at 26.01 µs against 208.21 µs. Its average conceals 24 imperfect queries and a worst recall of zero.

For synthetic query index 3, “What would a coach suggest for rotating the strike?”, B16 found six of the ten canonical neighbors. It omitted the first exact neighbor, a passage about turning towards the fielder after grounding the bat. A slower-ball exercise entered the returned set at rank seven.

| Synthetic result | Occurrence ID | Direct cosine |
| --- | --- | ---: |
| Missing exact #1 | `occ_5594f82a04bd444bd7d8ff3d09082288f1ac511d63cbbe4393211aa1ea204cd8` | 0.492620012 |
| Returned graph #7 | `occ_29c40eb117ac7d8f34c308e3782e8f9e39562e9592208d30571d93bbed4ff785` | 0.476170860 |

The exact tenth score was 0.47765293. The difference exceeds the tie tolerance. Both scores agree with the underlying vectors. This is a graph omission. The experiment makes no claim about which passage a coach would prefer.

## Synthetic construction, memory and user latency

| Synthetic rows | Raw vectors, bytes | Index | Build ms | Serialized bytes |
| ---: | ---: | --- | ---: | ---: |
| 1,024 | 1,572,864 | Flat | 0.101 | 1,572,909 |
| 1,024 | same | A | 24.355 | 1,655,922 |
| 1,024 | same | B | 40.229 | 1,721,530 |
| 1,024 | same | C | 39.936 | 1,853,282 |
| 8,192 | 12,582,912 | Flat | 0.413 | 12,582,957 |
| 8,192 | same | A | 238.660 | 13,243,282 |
| 8,192 | same | B | 468.270 | 13,765,690 |
| 8,192 | same | C | 481.077 | 14,812,898 |

In the first full process initialization took 2,674.83 ms, synthetic generation 2.20 ms, preparation 825.30 ms, document encoding 9,972.10 ms over 1,024 calls and query precomputation 365.88 ms over 128 calls. A separate B rebuild took 472.127 ms, reproduced the serialized hash and matched all 128 B64 result lists with scores. The second process reproduced all graph and vector hashes and quality measurements.

Whole-process peak RSS was **601.34 MiB** and **639.98 MiB** on repeat. This includes the model, runtime, reference arrays, transient serialization buffers and the sweep indexes resident together for interleaved timing. Serialized sizes describe index storage only. RSS was measured for the entire process, with no attempt to infer incremental resident memory from high-water marks.

| Synthetic 8,192 · uncached text to mapped top ten | Median ms | p95 ms |
| --- | ---: | ---: |
| Flat, first run | 3.1164 | 3.4134 |
| B64, first run | 3.0718 | 3.5591 |
| Flat, repeat | 3.0989 | 3.2936 |
| B64, repeat | 3.0149 | 3.2786 |

The preselected B64 pair used native flat top ten and the same bounded mapping for both paths. Each path re-encoded and validated every query, including warmup, for 1,536 additional forward calls per process. Median savings were 1.43% and 2.71%. The direction of the p95 change varied. The smoke profile on 256 synthetic rows and 16 queries gave 80 timed lookups per path. Flat took 7.96 / 10.25 µs against B64 at 15.33 / 20.13 µs.

**Numerical audit.** Across both sizes each full process checked 33,280 scores in the quality sweep, 199,680 during native timing including warmups, 15,360 during text timing and 1,280 on reconstruction. Maximum absolute error was 1.71 × 10⁻⁷ against a 1e-5 tolerance. The labeled comparison separately checked 225 exact scores and 45 graph scores, with maximum error 1.04 × 10⁻⁷. The reference never builds an all-pairs document matrix.

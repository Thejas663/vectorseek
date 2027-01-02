# Can a reader find the supporting passage in three results?

On **24 new cricket questions**, Keyword found the labeled span 17 times. Meaning and Hybrid each found it 16 times, on slightly different questions. On **12 fictional engineering questions**, Meaning found all 12. These small tests give different reasons to prefer different methods. Exact Meaning remains the default.

[Protocol](../backend/evaluation/PROTOCOL.md) · [Questions and sources](../backend/evaluation/holdout-v1.json) · [First rankings](../backend/evaluation/quality-v1.json) · [Measurements](../backend/evaluation/measurements-v1.json) · [Reproduce](#reproduce) · [One-minute demo](#one-minute-demo)

## Read the tables

**Hit@3** is the primary measure on each holdout. Find the first occurrence at rank *r* containing the entire known interval on the right file hash, filename and physical page. Count the question once if *r* ≤ 3. Hit@1 requires *r* = 1. Full MRR averages 1/*r* across all questions. An absent occurrence contributes zero. Coverage checks the index before retrieval. Found checks the full returned list. Empty counts queries with no results. API or inference errors fail the run.

Each second table compares **Hybrid at 0.50** with one other method at three. A gain means only Hybrid hit, a loss means only its competitor hit. Each row partitions the same questions into four disjoint counts. Expand any ranking table to check individual cases.

## Cricket holdout

Twelve familiar coaching notes, 15 occurrences and 24 new questions. Hybrid put the most targets first. Keyword had one more hit at three.

<!-- cricket:start -->

| Method | Hit@1 | Hit@3 | Full MRR | Miss@3 | Covered | Found | Empty |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Keyword | 11/24 | **17/24** | 0.606796 | 7 | 24/24 | 24/24 | 0 |
| Meaning | 12/24 | **16/24** | 0.632204 | 8 | 24/24 | 24/24 | 0 |
| Hybrid | 14/24 | **16/24** | 0.677362 | 8 | 24/24 | 24/24 | 0 |

| Against | Both | Hybrid only | Other only | Neither | Gained | Lost |
| --- | --- | --- | --- | --- | --- | --- |
| Meaning | 15 | 1 | 1 | 7 | C01 | C05 |
| Keyword | 14 | 2 | 3 | 5 | C03, C21 | C10, C16, C20 |

<details>
<summary>First qualifying ranks</summary>

| ID | Keyword | Meaning | Hybrid |
| --- | --- | --- | --- |
| C01 | 1 | 5 | 1 |
| C02 | 5 | 5 | 5 |
| C03 | 4 | 1 | 2 |
| C04 | 1 | 2 | 1 |
| C05 | 15 | 1 | 8 |
| C06 | 8 | 13 | 13 |
| C07 | 1 | 1 | 1 |
| C08 | 3 | 1 | 1 |
| C09 | 14 | 7 | 12 |
| C10 | 3 | 6 | 4 |
| C11 | 1 | 1 | 1 |
| C12 | 2 | 1 | 2 |
| C13 | 1 | 1 | 1 |
| C14 | 1 | 1 | 1 |
| C15 | 1 | 1 | 1 |
| C16 | 3 | 6 | 5 |
| C17 | 2 | 1 | 1 |
| C18 | 1 | 2 | 1 |
| C19 | 10 | 13 | 14 |
| C20 | 2 | 7 | 4 |
| C21 | 4 | 2 | 1 |
| C22 | 1 | 2 | 1 |
| C23 | 1 | 1 | 1 |
| C24 | 1 | 1 | 1 |

</details>

<!-- cricket:end -->

**C05** asks “What can I put on the practice surface so my partner knows where to aim the yorkers?” Meaning retrieved [Facing yorkers, page 1](../backend/examples/cricket/03-facing-yorkers.txt) first. The passage `[0, 423)` contains `[209, 268)`, “Mark a small landing area with chalk for a throwdown drill.” Offsets count Unicode code points from zero, excluding the end. Keyword placed that passage last. Its BM25 score was just 0.09135 against a maximum of 4.44314. Even the top cosine therefore yielded only 0.51028 after equal weighting. Hybrid ranked it eighth, behind a running drill at 0.66605.

**C01** went the other way. The [slower-ball advice](../backend/examples/cricket/01-death-over-batting.txt) at `[427, 533)` was fifth by Meaning. Its leading BM25 score helped Hybrid put it first. The two changes cancel in aggregate. **C22** is covered twice in the running note, by `[0, 480)` and `[383, 700)`. Both occurrences stay in the list. The first qualifying ranks are 1, 2 and 1.

## Engineering holdout

Twelve different fictional operations notes, 12 occurrences and 12 questions. Meaning had no misses at three. Its lowest-ranked case was E09.

<!-- engineering:start -->

| Method | Hit@1 | Hit@3 | Full MRR | Miss@3 | Covered | Found | Empty |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Keyword | 7/12 | **11/12** | 0.743687 | 1 | 12/12 | 12/12 | 0 |
| Meaning | 11/12 | **12/12** | 0.958333 | 0 | 12/12 | 12/12 | 0 |
| Hybrid | 11/12 | **11/12** | 0.933333 | 1 | 12/12 | 12/12 | 0 |

| Against | Both | Hybrid only | Other only | Neither | Gained | Lost |
| --- | --- | --- | --- | --- | --- | --- |
| Meaning | 11 | 0 | 1 | 0 | — | E09 |
| Keyword | 11 | 0 | 0 | 1 | — | — |

<details>
<summary>First qualifying ranks</summary>

| ID | Keyword | Meaning | Hybrid |
| --- | --- | --- | --- |
| E01 | 1 | 1 | 1 |
| E02 | 1 | 1 | 1 |
| E03 | 1 | 1 | 1 |
| E04 | 3 | 1 | 1 |
| E05 | 2 | 1 | 1 |
| E06 | 1 | 1 | 1 |
| E07 | 2 | 1 | 1 |
| E08 | 2 | 1 | 1 |
| E09 | 11 | 2 | 5 |
| E10 | 1 | 1 | 1 |
| E11 | 1 | 1 | 1 |
| E12 | 1 | 1 | 1 |

</details>

<!-- engineering:end -->

**E09** asks when errors trigger automatic rollback. Meaning put the jobs note first and the supporting traffic note second. Page 1 of `09-release-traffic.txt`, `[165, 272)`, specifies two consecutive five-minute windows above the failure limit. Keyword ranked that passage eleventh and Hybrid fifth. The latter still placed the jobs note first. Shared release vocabulary can point to the wrong operation.

## Original development set

The unchanged CLI reproduced these results before holdout scoring. The same 12 coaching notes and 15 occurrences cover 15 earlier questions. Hybrid led at three, while Meaning led at one and on MRR.

<!-- development:start -->

| Method | Hit@1 | Hit@3 | Full MRR | Miss@3 | Covered | Found | Empty |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Keyword | 4/15 | **6/15** | 0.422487 | 9 | 15/15 | 15/15 | 0 |
| Meaning | 8/15 | **10/15** | 0.636349 | 5 | 15/15 | 15/15 | 0 |
| Hybrid | 6/15 | **11/15** | 0.561376 | 4 | 15/15 | 15/15 | 0 |

| Against | Both | Hybrid only | Other only | Neither | Gained | Lost |
| --- | --- | --- | --- | --- | --- | --- |
| Meaning | 10 | 1 | 0 | 4 | Q01 | — |
| Keyword | 6 | 5 | 0 | 4 | Q03, Q04, Q08, Q13, Q14 | — |

<details>
<summary>First qualifying ranks</summary>

| ID | Keyword | Meaning | Hybrid |
| --- | --- | --- | --- |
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

</details>

<!-- development:end -->

Q01 moved from fifth by Meaning to third by Hybrid. All three missed Q11 at three. For that wicketkeeping question, Keyword placed the evidence fifth, Meaning twelfth and Hybrid ninth. Compare with [Q04 and its calculation](RETRIEVAL.md#two-worked-results).

## Evidence and limits

The [reviewed code](https://github.com/Thejas663/vectorseek/commit/5648e4ddd29e413155aa655ffabd2b324104cc3c) and [clean freeze](https://github.com/Thejas663/vectorseek/commit/8f35131e00c87ed153409908222e0dad030cb513) preceded the [first accepted evidence](https://github.com/Thejas663/vectorseek/commit/d5d40dfe7890d6eb92270e372e34f100786f71c3). The appendix hash is `f84dde57b7c1a56bf5320b2cbafd7127a4a36df3d188e01c0f9ddb5db24881e0`. The original development hash is `69169ca8f375ae362738c357e507c68a53dff5946d81e2707f7c3d34636727e4`. The record includes ordered manifest hashes, model revision and runtime versions. Its [checksum](../backend/evaluation/quality-v1.sha256) pins the first run. A repeat tests reproducibility and adds no independent evidence.

- Preflight verified each original slice, 600/100 splitting and all final occurrences. Longest tokenized questions used 23, 27 and 24 tokens for development, cricket and engineering respectively, within 256 including special tokens.
- Each split used its own new database. Only the 12 source files entered the index. Exact Compare at weight 0.50 returned explanations without history. All 51 top-three responses matched their full prefixes at one snapshot per split. Every excerpt matched a versioned page. The canonical run used deterministic file identities with the same production rankers. No graph entered fusion.
- Maximum absolute API versus canonical score difference was 0. Float64 cosine checks differed from FAISS by at most 1.20 × 10⁻⁷. Score checks allow 10⁻⁹ for BM25 and 10⁻⁵ for float32-derived scores. Rank changes require exact ties in both orders. Fresh API document IDs can reorder these ties. Q11 swapped Keyword positions 8 and 9. E07 and E12 also had lexical ties. No tie changed the first or third cutoff in the first run.
- The AI author inspected documents and development questions. The implementer could read the labels. Each question specifies one known span. Other passages may help. There are no independent human judgments, traffic samples or assurances about model pretraining. Questions on shared notes are correlated. A one-question change matters here. Avoid significance claims, pooling and extrapolation. Future tuning requires a fresh evaluation set.

### Diagnostics outside the scores

After collecting all primary rankings, we asked two questions whose answers are absent. Each cell shows the first result and its native score.

| Question | Keyword | Meaning | Hybrid |
| --- | --- | --- | --- |
| Who won the 2011 World Cup final? | Chasing a target, 2.524222 | Chasing a target, 0.100091 | Chasing a target, 1.000000 |
| How much does an Atlas subscription cost per month? | Activity events, 0.757586 | Release traffic, 0.432589 | Page cache, 0.906684 |

All three cricket results start at offset 393. The same passage led both normalized components, so the blend reached 1 even with weak cosine similarity. A relative maximum cannot establish that the answer exists. No relevance threshold was fitted.

## HTTP latency

Apple M3, 8 GiB, macOS 27.2.1 arm64, Python 3.12.16, PyTorch 2.16.0, NumPy 2.6.0, FAISS CPU 1.16.1, Sentence Transformers 6.3.0. One Uvicorn worker, one CPU math thread and one active request. Existing preview and two demo pairs remained running. Each standalone method got a fresh process against the same saved 12-file, 15-occurrence corpus. RSS is a server-only observation after the sequence, sensitive to shared pages and paging. It excludes client, browser and other processes and does not measure peak allocation.

All times below are milliseconds. A monotonic timer starts immediately before the pooled loopback request and ends after body receipt and JSON parsing. Validation, status probes, startup and waits are outside. Warm runs used k = 3 with no explanations or history. Discard Q01–Q15 once, then rotate the start to Q02 through Q06 over five measured passes, wrapping in order. Inclusive p95 interpolates at zero-based position 0.95 × (n − 1). Each cold trial started after readiness on a new process with Q01. OS caches were left intact.

<!-- latency:start -->

| Method | n | Median | p95 | Max | Failed | Retries | RSS MiB |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Keyword | 75 | 0.661 | 0.731 | 1.433 | 0 | 0 | 81.0 |
| Meaning | 75 | 3.636 | 3.864 | 4.049 | 0 | 0 | 552.4 |
| Hybrid | 75 | 3.729 | 3.916 | 4.248 | 0 | 0 | 554.9 |

| Q01 trial | Startup | First Meaning | Encoder init | Index | Ranking | RSS MiB |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | 229.29 | 3796.22 | 3537.88 | 221.66 | 7.43 | 518.9 |
| 2 | 288.92 | 2816.75 | 2678.24 | 103.39 | 4.79 | 476.7 |
| 3 | 322.21 | 2929.23 | 2803.50 | 91.46 | 3.73 | 538.4 |

Process-cold median **2929.23 ms**.

<!-- latency:end -->

Warm median backend ranking times were 0.075, 2.835 and 2.932 ms in table order. Meaning embedded in 2.756 ms and looked up in 0.046 ms. Hybrid used 2.745 ms for embedding, 0.048 for FAISS, 0.042 for BM25 and 0.025 for joining and normalization. These stages overlap the ranking and HTTP totals. Keyword built one lexical snapshot with zero encoder, document or query forwards. Each neural process built vectors and the exact index once, with two document batches and 90 query calls. Zero rebuilds during measurement.

### Additional operations

Separate single observations after cold trial three, starting with enriched Q04 Compare at k = 10. Counts are cumulative deltas from before Compare. The final counter read follows both source requests. The returned page, version, identities and exact slice were checked. First fit took 16.304 ms. Reuse still encoded the query. Source reads added no forwards.

<!-- extras:start -->

| Operation | ms | Body bytes | Queries since start | Fits since start |
| --- | --- | --- | --- | --- |
| Compare | 5.661 | 58373 | 1 | 0 |
| First map | 21.649 | 5147 | 2 | 1 |
| Reused map | 3.854 | 5132 | 3 | 1 |
| Document | 1.010 | 811 | — | — |
| Source page | 1.148 | 808 | 3 | 1 |

<!-- extras:end -->

[Phase 08 browser measurements](WEBSITE.md#phase-08-visual-review) timed submission through rendering, including source verification. The same question repeated 12 times yielded warm list and source medians of 28.65 ms. That UI path differs from varied-query HTTP through JSON parse. These laptop observations cannot establish large-corpus throughput, service objectives or a hardware-independent CI threshold.

**Reproduction check.** A second local run reproduced the entire quality record byte for byte and both recovery traces after excluding random IDs. Timing was slower. Warm HTTP medians rose to 0.688, 3.964 and 4.024 ms. The corresponding p95s were 0.834, 4.623 and 4.187 ms. The three new cold measurements were 3,917.73, 3,094.47 and 2,814.61 ms. The original observations above remain the reference. Repeated timing on one laptop cannot identify a cause for this variation.

## Failure and recovery

Each path starts with two distinct notes, Compare, a map and no history. Replace the first note with strong `If-Match: "1"` and delete the second. The old ETag fails with 412, stale citation and map requests with 409, and the deleted ID with 404. The test holds the exact constructor after validating the new vector. A competing search gets 503 `WORKSPACE_BUSY` with a one-second retry hint. Health still returns 200. Releasing the barrier triggers a constructor exception on a history-enabled search.

**DB** and **Index** are collection and published revisions. **Exact** means Keyword, Meaning, Hybrid and Compare are ready. **All** adds HNSW. A dash means absent. The final column counts successful vector, exact, graph and projection builds in that process. The first four rows were identical in two independent runs.

<!-- recovery:start -->

| Path | Step | HTTP | DB | Index | History | Ready | V / E / G / P |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Both | two notes, Compare and map | 200 | 2 | 2 | 0 | Exact | 1 / 1 / 0 / 1 |
| Both | replace | 200 | 3 | — | 0 | — | 1 / 1 / 0 / 1 |
| Both | delete | 200 | 4 | — | 0 | — | 1 / 1 / 0 / 1 |
| Both | after vectors, before publication | 503 INDEX_UNAVAILABLE | 4 | — | 0 | — | 2 / 1 / 0 / 1 |
| Retry | retry Compare | 200 | 4 | 4 | 0 | Exact | 3 / 2 / 0 / 1 |
| Retry | projection fault | 503 MAP_UNAVAILABLE | 4 | 4 | 0 | Exact | 3 / 2 / 0 / 1 |
| Retry | current graph, map and citation | 200 | 4 | 4 | 0 | All | 3 / 2 / 1 / 2 |
| Restart | new process | 200 | 4 | — | 0 | — | 0 / 0 / 0 / 0 |
| Restart | retry Compare | 200 | 4 | 4 | 0 | Exact | 1 / 1 / 0 / 0 |
| Restart | current graph, map and citation | 200 | 4 | 4 | 0 | All | 1 / 1 / 1 / 1 |

<!-- recovery:end -->

SQLite still serves the saved version and original page after failure. No stale ranking or history entry escapes. Retry rebuilds from committed revision 4. In the second run the failed process exits before any retry. A fresh process reads version 2, rebuilds and returns only its current occurrence across Compare, HNSW and the map. The obsolete terms give zero lexical hits. Semantic neighbours may still exist. A projection-only failure leaves the same ordinary rankings usable.

The live browser also saved one note, hit a real constructor failure, kept the question and retried without resaving or adding history. The recovered citation was usable at revision 1. Existing browser checks exercise unsaved drafts. Injection is local to the disposable test process. This exercises process replacement and a controlled build exception. Power loss, filesystem corruption, multiple workers and hostile inputs are outside the experiment.

## Reproduce

Start at the repository root with [Python 3.12 and the development lock](DEVELOPMENT.md#install-once). The first three checks need no weights. The remaining commands use the macOS arm64 search lock. Only dependency installation and explicit model setup need downloads.

```sh
./scripts/evaluate.sh --integrity
./scripts/evaluate.sh --check-record
./scripts/evaluate.sh --check-report
backend/.venv/bin/python -m pip install --only-binary=:all: --require-hashes -r backend/requirements-search.txt
./scripts/demo-search.sh --setup
./scripts/evaluate.sh --all
```

`--all` runs `--preflight`, `--quality`, `--latency`, `--recovery` and `--check-report` sequentially. Each works independently. Quality also runs `./scripts/demo-search.sh --evaluate --compare --json`. [The checker](../backend/evaluation/check_record.py) reconstructs source membership, ranks, blend arithmetic, reciprocal ranks and pairs without the scorer. `--report` regenerates only marked tables from the original records. `--check-report` fails on drift. New measurements never replace the published ones. Raw warm-ups, samples, exact deleted IDs and local traces remain under ignored `tmp/phase09/` in per-run directories.

[Verify](../.github/workflows/verify.yml) runs dependency, backend, lint, type, build, Chromium and offline evidence checks on Ubuntu for PRs and main. Pushes and manual dispatch on main also run the Apple silicon CPU lock, verified model setup, native, workspace, numerical and complete evaluation checks. See [actual runs](https://github.com/Thejas663/vectorseek/actions/workflows/verify.yml) for conclusions. Run [the live browser checks](DEVELOPMENT.md#verify) separately on a Mac. CI has no secrets for PRs, persisted checkout credentials, artifact uploads or laptop timing thresholds.

## One-minute demo

1. **0–15 s** · Start `./scripts/workspace-web.sh --demo` beforehand. Choose the toes question, Compare, 10 results and 0.50. The yorker note goes from Keyword seventh to Meaning first. Verify the front-pad advice on the original page.
2. **15–30 s** · Open **Why this result?** and **Passage map**. The list uses 384 dimensions. The two plotted directions retain about 31% of centered variance. Select a dot to check its source.
3. **30–45 s** · Show the cricket table. Keyword found 17/24 at three. Hybrid put 14/24 first but lost C05 to Meaning. A perfect relative score on the World Cup probe still gives no winner.
4. **45–60 s** · Show the recovery trace. The failed build left revision 4 readable and the index absent. A fresh process rebuilt revision 4 without returning deleted evidence. No second save was needed.

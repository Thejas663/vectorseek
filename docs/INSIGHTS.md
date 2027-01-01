# Why a result wins and what a map loses

Use the [local website](WEBSITE.md) with `./scripts/workspace-web.sh --demo`. The demo imports the 12 original cricket files. The two views use exactly the same reader and versioned sources as ordinary search. Inference runs locally. Nothing in the serving path consults evaluation targets or saved coordinates.

## A minute with the demo

> What should I do with my bat when a delivery lands right by my toes?

1. Choose **Compare**, 10 results and Meaning weight 0.50. Submit. The selected passage is **Facing yorkers** on physical page 1, `[0, 423)`.
2. Open **Why this result?**. Read the finding, the unfilled portion of the bar and the two contributions. Expand **Show calculation**, then **bat**. **Source** returns to the page.
3. In the returned rankings switch to **Hybrid**. Submit at 0.40, then 0.45. Watch **Running between wickets** trade places with the selection. A draft weight changes no scores. A retained comparison requires the same question, cutoff, snapshot, revision and evidence identity.
4. Open **Passage map**. Follow a point to the page, inspect the actual cosine, then return to the comparison. On a phone tap a row to open the full reader, then use its back button to reach the controls again.

## Reconstruct the score

MiniLM encodes the question and the passage separately. Cosine is their dot product after L2 normalization in 384 dimensions. Values can be negative. The number measures similarity and provides no probability of correctness or explanation of which tokens influenced the model. HNSW ranks describe approximate results. Only exact neural results offer a map.

BM25 uses the server's NFC and case-folded terms, with one contribution for each distinct matching query term. N counts final indexed occurrences, including duplicates and different passages in one file. tf is frequency within this passage. df counts occurrences containing the term. The numbers here come from the submitted comparison.

```text
idf = ln(1 + (N - df + 0.5) / (df + 0.5))
f = 1 - b + b * length / average_length
term = idf * tf * (k1 + 1) / (tf + k1 * f)
BM25 = sum(term)
```

For the selected passage N = 15, length = 81, average length ≈ 76.333333, k1 = 1.2 and b = 0.75.

| Term | tf | df | Contribution |
| --- | ---: | ---: | ---: |
| bat | 1 | 4 | 1.2375600422 |
| with | 2 | 11 | 0.4464066591 |
| a | 7 | 15 | 0.0592281842 |

With no matches BM25 is zero. A zero average length permits no term calculation. Case folding can change the length of a string. The citation always uses the evidence span in Unicode code points, never token positions.

For an interior Meaning weight α, compute both ranges over every occurrence before applying the cutoff.

```text
B = BM25 / peak_BM25                          if peak_BM25 > 0, else 0
S = (cosine - min_cosine) / (max_cosine - min_cosine)
                                               if max_cosine > min_cosine, else 0
Hybrid = (1 - α) × B + α × S
```

A positive BM25 floor stays in the numerator. Equal positive BM25 scores give B = 1. A constant cosine gives S = 0. Missing lexical scores contribute zero. Ties use ascending occurrence ID after descending score. With no lexical hits an interior blend preserves raw semantic order. At α = 0 the lexical list contains positive matches only. At α = 1 the original cosine list returns. Both endpoints keep raw units even if the normalized diagnostic sum is 1. Compare always labels the Keyword and Meaning headlines in their native units.

**Facing yorkers** has BM25 1.7431948855 against a peak of 8.8638955295, giving B ≈ 0.1966623907. Its cosine 0.6525832415 is the maximum, so S = 1. Equal weights give 0.0983311953 + 0.5000000000 ≈ 0.5983311953. Its Keyword, Meaning and Hybrid ranks are 7, 1 and 1. The **Running between wickets** occurrence at offset 383 matches six terms and has the maximum lexical and minimum cosine score. Its interior score is therefore 1 − α.

| Meaning weight | Running | Facing | Unit | First overall |
| ---: | ---: | ---: | --- | --- |
| 0 | 8.863896 | 1.743195 | BM25 | Running |
| 0.25 | 0.750000 | 0.397497 | Hybrid | Running |
| 0.40 | 0.600000 | 0.517997 | Hybrid | Running |
| 0.45 | 0.550000 | 0.558164 | Hybrid | Facing |
| 0.50 | 0.500000 | 0.598331 | Hybrid | Facing |
| 0.75 | 0.250000 | 0.799166 | Hybrid | Facing |
| 1 | 0.316165 | 0.652583 | cosine | Facing |

Ask “What should a wicketkeeper move first when collecting a delivery?” at 15 results and 0.50. The wicketkeeping note ranks 5th, 12th and 9th respectively. These two examples show why a single method can be a poor choice for a particular question. They do not establish general relevance.

The [browser checks](../frontend/src/lib/workspace/scores.ts) compare unrounded values with tolerance `1e-9 × (1 + max(|a|, |b|))`. This allows floating-point summation noise without concealing errors visible at the main display precision. Optional diagnostics with missing fields, wrong ranks or inconsistent arithmetic show **Score details unavailable**. The reader can still verify the source. A full method rank can exceed the cutoff. An explicit null lexical rank means no match. Lean results can leave a position unknown. Unknown core units or conflicting evidence invalidate the response. [API recovery](WORKSPACE.md#read-the-map-without-saving-a-query) covers oversize, stale and busy responses.

## Fit once per compatible snapshot

[Centered PCA](../backend/app/retrieval/projection.py) uses the read-only float32 document matrix X in occurrence order. Compute its float64 mean μ. Subtract μ in blocks of at most 512 rows, accumulating the 384 × 384 scatter matrix `C = Σ (x − μ)ᵀ(x − μ)`. Solve the symmetric eigenproblem. Keep two unit directions V. Document coordinates are `(X − μ)V` and the query is `(q − μ)V`. Duplicate rows retain their full multiplicity. Only documents participate in fitting. No n × n matrix is needed in production.

For each direction v report `vᵀCv / trace(C)`, so all components count in the denominator. Orient the first largest absolute loading positive, allowing roundoff ties within 1e-12. Treat roots within 1e-12 of total scatter as a tied subspace. Project coordinate axes into that space, deflate earlier choices and normalize the largest residual with the first index winning ties. Suppress roots at or below the same threshold. For negligible total scatter (≤ 1e-20) both directions and shares are zero. A line has only one active direction. Empty searches offer no selection. Equal positions share a marker with a choice of occurrences.

A single scale fits the displayed points and question inside padded bounds on both axes. A question beyond their extent expands the bounds, so screen positions can change even when the underlying document coordinates remain fixed. For more than 256 occurrences the fit still uses every row. Always keep the selection, returned hits and exact Meaning leader, then fill remaining slots by sorted occurrence ID. Dense labels yield to the text legend and linked list. The server ranks with full-dimensional FAISS scores. The map never sorts on screen distance.

**Interview explanation.** “PCA keeps directions that explain the most variation across documents. A question may differ from a passage mostly along one of the omitted directions. Two dots can look close because those differences disappeared. I use all 384 coordinates for retrieval and the two-dimensional projection to explore the evidence.”

## Independent verification

Run `./scripts/check-insights.sh` after [model setup](RETRIEVAL.md#reproduce-the-demo). The [check](../backend/examples/check_insights.py) starts a separate synthetic process and then a real temporary FastAPI workspace. It reconstructs term counts independently, computes explicit float64 cosine norms from production MiniLM vectors, checks ranks, contributions, units and cutoff parity across the seven weights, and compares enriched and lean delivery. It checks that opening the map leaves the ranking intact. Run `./scripts/check-workspace-web.sh` separately for real production Chrome journeys.

All 15 development questions at full depth and equal weight produced 221 Keyword, 225 Meaning and 225 Hybrid hits, **671 total**. Top three matched the respective full prefixes. Maximum absolute errors were 8.88e−16 for BM25, 1.04e−7 for cosine, 4.77e−7 for independently normalized cosine and 2.22e−16 for fusion arithmetic using the returned cosine values. The independent embedding tolerance is 1e−5 for float32 accumulation and normalization. The stricter double arithmetic checks use 1e−9 absolute error.

A separate thin SVD on the **15 × 384** matrix aligns reference signs with the production axes. Maximum absolute errors were 2.22e−16 for orthonormality, 8.33e−17 for variance shares, 5.92e−17 for centering, 4.18e−14 for coordinates, 6.80e−14 for pairwise distances and 1.55e−14 for the transformed question. The test threshold is 1e−10 for these double-precision operations.

PC1 retained 17.0393% and PC2 retained 13.5962%, together **30.6355%** of centered variance. For this fixture only, exclude the same occurrence, sort by full cosine or projected Euclidean distance and break exact ties by occurrence ID. Just **1 of 15** retained its nearest neighbour. The top-three sets shared **25 of 45** entries summed across rows. These diagnostics measure neighbourhood preservation on the tiny development collection. Neither the percentages nor the neighbour counts measure search accuracy.

## Measured costs and limits

One run on an Apple M3 Mac with 8 GB RAM, macOS 27.2.1 arm64, Python 3.12.16 and FAISS CPU 1.16.1. Native thread counts were limited to one. The scripts ran sequentially. Times use a monotonic clock. Payload sizes are uncompressed JSON bytes and vary slightly with timings.

| Measurement | 15 real occurrences | 8,192 synthetic rows |
| --- | ---: | ---: |
| Float32 input bytes, 384 columns | 23,040 | 12,582,912 |
| One fit, ms | 7.6895 | 28.2857 |
| Subsequent question transform, ms | 0.0868, one | 0.00921, median of 100 |
| Points in response | 15 | 256 |
| Response bytes | 5,143 | 78,268, example serialization |
| Process RSS before → after, MiB | 548.64 → 548.58 | 96.09 → 104.58 |

The real process ran the actual FastAPI app and in-process test client, loaded model and exact index. The first map request took 13.73 ms end to end in this process, including 3.83 ms for one question encoding and 0.0417 ms for transformation. A different question required 4.02 ms to encode and zero new fitting. Two maps and a subsequent ranking moved query calls from 2 to 5 with one encoder, two document batches, one vector build, one flat index and one fit. The primary ten-result comparison grew from 40,888 to 58,377 bytes with explanations, a 17,489-byte increase. Each selection in that response requires zero new encodings.

RSS comes from `ps` on the measuring process, immediately before and after the whole first map request or the synthetic fit, respectively. A small decrease is possible due to unrelated allocation and paging activity. These snapshots do not isolate the memory cost of PCA. The synthetic process peaked at 105.95 MiB according to `getrusage`. It generated unit rows with NumPy seed 809 and used the first vector as its numerical query. The payload estimate uses short synthetic titles and actual vector scores. It measures serialization and the cap, without MiniLM inference or a relevance claim. A separate API test indexes 280 repeated occurrences and keeps the selected item at full rank 280 inside the 256-point display.

The [production browser checks](../frontend/live/insights.mjs) visit five viewport sizes, submit weights on desktop and phone, and read rank 13 outside a three-result list. The instrumented segment issued 11 searches, three map requests and two occurrence lookups. Runtime counters increased by 14 query encodings and one fit. Revisiting a map, changing focus, switching lists and resizing caused no additional inference. History stayed empty. The two other server configurations used in verification were the original preview and a disposable personal-mode database. No personal collection was used.

The measured times are local observations with warm model files. They are unsuitable as service-level guarantees. The sample cap limits rendering, while corpus size still affects PCA and full semantic scoring. A map failure leaves ordinary search available. Reloading a server, changing the collection or losing the compatible snapshot requires new search evidence. Geometry and query vectors are never written to the public cache.

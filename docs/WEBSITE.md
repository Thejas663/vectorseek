# From a question to the original passage

## Open the website

Install the [development environment](DEVELOPMENT.md#install-once). For live search, install the [search lock and pinned model](RETRIEVAL.md#reproduce-the-demo) once. The website, fonts and inference then work locally. Run one command from the project root.

| Command | Starting address if free | What survives Ctrl-C |
| --- | --- | --- |
| `./scripts/workspace-web.sh --demo` | [Temporary demo](http://127.0.0.1:3010/workspace) | Each run starts with a new private scratch database containing the 12 coaching files. Normal shutdown removes it. |
| `./scripts/workspace-web.sh` | [Personal collection](http://127.0.0.1:3010/workspace) | Your plaintext SQLite database, initially empty. No automatic imports. |
| `./scripts/dev.sh` | [Illustrative example](http://127.0.0.1:3000/) | The preview checks health and retries. It needs no model and writes no workspace. |

Use the full URL printed when the launcher is ready. It may choose another port. Navigate to `/` for the illustrative example and the link back into a live workspace. Restart with the same command after editing frontend code. The public API address is embedded during the build. Starting a separate API leaves existing browser bundles pointing to their original address. Close old tabs when switching collections.

The live defaults are web 3010 and API 8010. To pin another pair, use `VECTORSEEK_WEB_PORT=3027 VECTORSEEK_WORKSPACE_PORT=8027 ./scripts/workspace-web.sh --demo`. An occupied explicit port fails early. Unset the override to restore automatic selection. Each launcher owns its own production build. One preview and one live pair can coexist. Use one API per database. On an 8 GB machine run model checks and builds sequentially.

## A one-minute walkthrough

> What should I do with my bat when a delivery lands right by my toes?

1. Open the temporary demo. Pick the suggestion or type the question. **Meaning** starts with exact search and three results. Press Enter. The first query loads MiniLM and builds the index. Typing and changing settings do no inference.
2. **Facing yorkers** appears first. Rank 1 in the margin identifies the same passage on page 1. Use **Copy citation**. On a narrow screen select the row to open the page and **Back to results** to restore the focused row and scroll position.
3. Choose **Compare**, leave the weight at 0.50, request 10 results and submit. Switch the returned lists. That occurrence is 7th by Keyword and 1st by Meaning and Hybrid. Open **Why this result?** to see the two contributions and expand **Show calculation** for term frequencies. Full ranks can appear beyond the cutoff. A missing keyword match is unranked. The lean response only establishes positions in the returned lists.
4. Ask “What should a wicketkeeper move first when collecting a delivery?” with 15 results. Select the wicketkeeping passage. Keyword places it 5th, ahead of Hybrid at 9th and Meaning at 12th. When a specific action such as “move” matters, lexical retrieval can bring the useful passage closer to the top. This is one development example. No method wins universally.
5. Add your own note in **Documents**, then find a distinctive term via Keyword. Opt in to **Save this search** for one submission. Edit the note and rerun from **History**. The original revision stays visible and the search uses current sources.

Scores are method-specific. Keyword returns BM25 or no matches. Meaning returns cosine, which can be negative. The blend uses query-relative scores between its endpoints. At weights 0 and 1 the server returns raw BM25 and cosine respectively. Scores carry no confidence interpretation. Standalone Meaning also offers approximate HNSW with optional integer search breadth 1–8,192. **Reset to defaults** keeps the question. Compare always uses exact rankings.

## Show the reversal and inspect the map

In step 3 choose **Hybrid** in the returned lists. Move the slider two steps left and submit. The passage starting at offset 383 in Running between wickets wins at 0.40. Move one step right and submit again. Facing yorkers takes first place at 0.45. The comparison shows both the new and previous ranks. Switch back to **Source** to read the highlighted span.

Open **Passage map** from an exact result. The diamond marks the question. A ring marks the selection and a dashed outline identifies the top Meaning result. Select a dot or use the list with ↑, ↓, Home, End and Enter. A number on a dot opens a choice of occurrences. Try Meaning with three results, then choose rank 13 in the map and inspect the original page. Use Escape or **Back to results** to return. On a phone, **Back to map** closes the source first. See the [projection checks and interpretation](INSIGHTS.md).

## Why a citation needs a version and a span

A document ID survives edits. The same position can point to different words after someone inserts a paragraph. A repeated phrase can occur on two physical pages or twice on one page. A JavaScript string index counts UTF-16 code units, so an emoji before a passage can move an apparent boundary by one. Combining marks and Windows line endings also make normalization hazardous.

The reader checks collection, document, resource version, file revision and page identities. It requests only the selected physical page with its version. It slices `Array.from(page.text)` from the inclusive start to the exclusive end, then requires exact equality with the returned excerpt. A mismatch suppresses marking and copying. This preserves context even if a smaller sentence sounds like the answer. In the first example the cited span is `03-facing-yorkers.txt · Page 1 · Version 1 · [0, 423)`. The bat-lift sentence at [44, 116) is only part of that passage.

## Documents and privacy

- Use trusted local PDF, Markdown or UTF-8 text files up to 5 MiB, with at most 30 physical PDF pages. A pasted note accepts 100,000 characters. The collection allows 32 documents, 500,000 extracted characters and 8,192 passage windows. Preview never saves. Choosing a file never submits it.
- PDF pages show extracted text. Blank pages keep their numbers. Scans may require external OCR. Layout, tables and reading order are subject to [parser limitations](FILE_INGESTION.md#local-trust-boundary).
- **Personal collection** uses `backend/data/workspace.sqlite3` by default. Set `VECTORSEEK_WORKSPACE_DB` to a private absolute path for another collection. Demo mode overrides that setting. A hard crash can leave temporary files. Avoid private input in the demo.
- Extracted pages, metadata and the latest 50 explicitly saved queries are plaintext. Original file bytes and embeddings are not persisted. Remove saved searches separately when deleting documents. Clearing history leaves documents intact.
- The app keeps drafts in memory, uses no-store requests and sends the query in the POST body. It uses no analytics or remote inference. Copied citations leave the app through the clipboard. Keep logs, screenshots, clipboard history and shell history private. Loopback and origin checks supply no user authentication. Keep public hosting disabled.

## Recovery

| Symptom | Action |
| --- | --- |
| Healthy preview with workspace disabled | Use the full launcher and its printed URL. The preview commonly uses port 8000. |
| API unavailable or unexpected JSON | Check the paired server and address. Retry the connection. Invalid responses cannot produce rankings or highlights. |
| First search is slow | Allow local model loading. If the model is missing, check the search lock, run `./scripts/demo-search.sh --setup` and restart. Keyword can work with the tokenizer alone. |
| Busy API | Finish the other tab's operation. For safe calls the client retries contention at most twice, honoring short Retry-After delays of up to five seconds. Longer delays or exhausted retries require a manual attempt. |
| Question rejected | Stay within 4,096 Unicode code points and the server's 256 model tokens. Shorten the draft. Reduce the result limit for oversized responses. |
| Stale page or conflicting edit | Refresh and search again. For a changed note or file, review the latest version alongside the draft before explicitly adopting its version. A deleted item needs a new decision. |
| Save reply lost | Check Documents or History before trying again. Automatic retries exclude writes and opted-in searches. If the save succeeded but indexing failed, retry search alone. |
| Score details unavailable | Keep using the verified source. Rerun without saving to request fresh details. For an oversized search reply, choose the explicit lean retry. |
| Map unavailable | Retry a failed fit or return to the list. After an edit or a server restart run a fresh search. Keyword and HNSW users can switch to Compare. |
| SQLite unavailable | Check the path and permissions, stop other writers and follow the [workspace guide](WORKSPACE.md). Preserve existing data. |

## Browser measurements and inspection

The [production browser suite](../scripts/check_workspace_web.py) uses two isolated builds and fresh data. Run `./scripts/check-workspace-web.sh` after setup. The [driver](../frontend/live/workspace.mjs) launches Chrome, submits real requests and checks returned evidence. No answer key, model substitution or network interception participates in the live site. The controlled [Playwright suite](../frontend/tests/workspace.spec.ts) runs separately under `./scripts/check.sh`.

The following Phase 07 measurements provide the baseline. See [Phase 08 measurements](INSIGHTS.md) for the enriched search and map.

The measured machine was an Apple M3 with 8 GB RAM, macOS 27.2.1 arm64, Node 26.13.1, headless Chrome 159, Python 3.12.16 and CPU FAISS 1.16.1. The collection held 12 documents and 15 occurrences. The first Meaning search followed a reload and a second tab, with no initialized encoder. The same browser then submitted the same query 12 more times. Each timer starts in the form's capture-phase submit handler and ends at the first animation frame observing a new laid-out result row or verified mark. Both checks can land in the same frame. These observations exclude building, seeding and navigation. They do not measure physical display latency.

| Measurement in milliseconds | Cold, one submission | Warm, median of 12 |
| --- | ---: | ---: |
| Submit to result row | 4,223.80 | 30.35 |
| Submit to verified source | 4,255.20 | 30.35 |
| API query embedding | 4.98 | 3.58 |
| API lookup | 1.15 | 0.11 |

Cold API encoder initialization took 3,903.12 ms. Indexing took 231.05 ms, including 227.65 ms for document encoding. Stages overlap. The 12 repeats took query calls from 1 to 13 with the same single encoder, snapshot, vector build and exact index, and two document batches. Three comparisons added three queries. Page navigation and switching lists added none. This small repeated development workload cannot predict general search latency.

**Visual review** covered 1440 × 900, 1280 × 800, 768 × 1024, 390 × 844 and 320 × 568. The capture set includes initial search, results, comparison, documents, import, empty collection, empty and populated history, token failure, long titles and a 200-character unbroken word. Narrow screens have separate reader captures. The maximum measured horizontal overflow was 0 CSS px across the page, open dialogs and reading area. Reduced motion, keyboard-only flows, phone touch, 200% Chrome visual viewport scale and 640 × 400 reflow were exercised. This was browser emulation on the Mac.

- Full-page marking originally looked striped. A faint continuous tint, slim edge and numbered gutter made both paragraphs easier to read. Partial matches keep a bounded inline mark. The selected row's secondary text has about 6.87:1 contrast against its background and the full-page mark about 14.19:1.
- At 1280 × 800 the first two titles and source text fit above the fold. The compact phone submit button moved beside the question. The passage comparison wraps separately and keeps a single list visible.
- The smallest import dialog originally hid its actions. Shorter spacing and a sticky action row keep them reachable. Capacity units stay together. Very long result titles now occupy at most two lines and the reader offers **Show full title**.
- The Phase 07 captures live in ignored `tmp/phase07/verified/`. The local handoff set is in `tmp/phase07/showcase/`. Public demonstration data and generated test inputs were used throughout. See [verification](PROGRESS.md) for outcomes and limits.

## Phase 08 visual review

The [live insights run](../frontend/live/insights.mjs) exercises the production build at 1440 × 900, 1280 × 800, 768 × 1024, 390 × 844 and 320 × 568. It checks the actual SVG viewport against the coordinate system and measures overflow inside the plot, score reader, source, dialog and document. All five widths measured zero horizontal overflow. Emulation includes a separate 200% visual scale check. These tests use Chrome on the Mac, without a physical phone or a full screen-reader audit.

- A shared icon rule initially shrank the plot. Explicit sizing now gives both axes one common scale after resizing. Labels try several collision-free positions. On a dense map the text key and list remain available.
- The first version placed the rank change too low. After a weight submission the two passages and their previous scores now appear immediately below the finding. The sample question wraps on narrow screens. Phones use a full-width reader with a reachable back action and citation footer.
- Contrast ratios computed from the CSS colors were 7.47 to 1 for secondary text on the reader panel, 13.41 to 1 for map labels on their backing, 6.80 to 1 for axis text on the plot and 8.71 to 1 for lavender on the selected list background. The bar has numeric text, and marker shapes carry meaning without color.
- The map and coincident-point chooser use one tab stop per list with arrow navigation. Keyboard checks cover accessible control names, focus return and selection. The real personal-mode rehearsal used two identical fruit-tree notes, distinct IDs and long titles.
- Captures are local and ignored under `tmp/phase08/verified/` for insights and `tmp/phase08/regression/` for the other journeys. A short set of demo captures is in `tmp/phase08/showcase/`. See [costs and numerical limits](INSIGHTS.md#measured-costs-and-limits).

The Phase 08 production run on the same Mac reached the first row in 4,708.2 ms and the verified source in 4,775.1 ms cold. The warm medians over 12 submissions were 28.65 ms for each. These timings include real MiniLM inference. This cold observation was slower than the Phase 07 run above. A separate successful Phase 08 run reached the row in 3,306.8 ms. Single cold observations vary too much to attribute that difference to the added diagnostics.

During a rerun a browser-test status probe raced the source read after resizing and received 503. The driver now checks for `WORKSPACE_BUSY` and honors `Retry-After` up to twice for that read-only probe. The rerun encountered this condition, waited one second and completed the check. Unexpected errors still fail the run. The driver never repeats a write to recover a missing reply.

## Phase 09 recovery rehearsal

The fifth [live browser scenario](../frontend/live/workspace.mjs) submits a note once to a disposable database and then asks for Compare with history enabled. The test worker fails its first exact constructor after validating the vectors. The page keeps the question, offers **Retry search** and shows no stale excerpt. Retry disables history, shows the current source and enables the citation control. The API confirms one revision, two vector builds, one exact build and zero history entries.

The complete rehearsal on the M3 measured 4,663.2 ms to first row and 4,699.8 ms to verified source cold. Both warm medians were 30.2 ms across 12 repeated submissions. One earlier run exceeded the 18-second response wait. Its incomplete measurement was excluded. The successful rerun used the same timeout. See the [separate HTTP study](EVALUATION.md#http-latency) for varied questions and method costs.

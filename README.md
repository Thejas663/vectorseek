# VectorSeek

**Search beyond keywords.**

VectorSeek is an explainable hybrid search project. Its goal is to show how exact terms and shared meaning affect the rank of each passage and let readers trace results back to their sources.

## Open VectorSeek

After [installing the project](#quick-start) and the [local search model](#try-a-real-search), run this command from the checkout root.

```sh
./scripts/workspace-web.sh --demo
```

Open the printed **/workspace** address, usually [127.0.0.1:3010/workspace](http://127.0.0.1:3010/workspace). Try this question in the temporary cricket collection.

> What should I do with my bat when a delivery lands right by my toes?

**A 60-second tour**

1. Pick the toes question, choose **Compare**, set **Results** to 10 and search at **Meaning weight 0.50**. The first query loads MiniLM locally.
2. Select **Facing yorkers** and open **Why this result?**. It ranks seventh by Keyword and first by Meaning. Expand **Show calculation** and **bat** to follow one term into the score.
3. Choose **Hybrid** in the returned rankings. Set weight to **0.40** and press **Search**. Repeat at **0.45**. Watch the selected passage overtake **Running between wickets**. On a phone, return to the list to adjust the weight and reopen the selected row.
4. Open **Passage map**. Pick another point or use the ranked list to read and cite its original page. **Back to results** returns to your comparison. The [math and measurements](docs/INSIGHTS.md) explain why a closer dot can have a lower score.

Ctrl-C stops the pair. Restart with the same command for a fresh demo. **Temporary demo** discards edits at shutdown. Use `./scripts/workspace-web.sh` without the flag for your own persistent plaintext SQLite collection, empty on first use. `./scripts/dev.sh` runs the stateless preview and illustrative example. [Website guide](docs/WEBSITE.md) covers ports, privacy, troubleshooting and measured browser behavior.

## Try a real search

After creating the Python 3.12 environment below, install the optional search lock and download the pinned MiniLM model once. The verified target is macOS on Apple Silicon.

```sh
backend/.venv/bin/python -m pip install --require-hashes -r backend/requirements-search.txt
./scripts/demo-search.sh --setup
./scripts/demo-search.sh --query "What should I do with my bat when a delivery lands right by my toes?" --compare --top-k 3 --explain
./scripts/demo-search.sh --query "gloves before reaching" --mode lexical
./scripts/demo-search.sh --evaluate --compare --json
```

The yorker passage ranked first by cosine and in the 50/50 blend. Across 15 frozen development questions, blending increased top-three hits from 10 to 11 but reduced first-place hits from 8 to 6. Semantic search remains the default. See [Retrieval](docs/RETRIEVAL.md) for all ranks, calculations, file mode, Python usage and timings. The default preview workflow works without search dependencies.

## How often does the evidence appear?

On 24 new questions about the coaching notes, Keyword retrieved the labeled passage in the top three 17 times. Meaning and Hybrid each did so 16 times. On 12 questions about a different set of fictional engineering notes, Meaning found 12, Keyword and Hybrid 11 each. These small, AI-authored sets measure one known span per question.

Read the [evaluation, timings and restart trace](docs/EVALUATION.md) or follow the [one-minute walkthrough](docs/EVALUATION.md#one-minute-demo). After the development install, `./scripts/evaluate.sh --check-report` verifies the evidence and tables offline. With the model installed, `./scripts/evaluate.sh --all` repeats the experiment on disposable databases.

## Run the workspace API

After the search setup above, run `./scripts/check-workspace.sh` for a disposable demonstration. It saves a note and a three-page PDF, verifies real server restarts, exercises rollback and deletion, then compares HTTP retrieval with the frozen CLI baseline in a separate database.

Use `./scripts/workspace.sh` to start your own single-user collection. Open [workspace Swagger](http://127.0.0.1:8010/docs) and follow the [API walkthrough](docs/WORKSPACE.md). The default database is `backend/data/workspace.sqlite3`. It starts empty. History is opt-in. Local plaintext storage and PDF parsing require trusted inputs. Keep this server on loopback.

### When does the graph help?

```sh
./scripts/demo-search.sh --query "What should I do with my bat when a delivery lands right by my toes?" --index hnsw --top-k 3 --ef-search 32 --json
./scripts/benchmark-ann.sh --profile smoke
./scripts/benchmark-ann.sh --profile full --json
```

On 8,192 **synthetic** passages, graph B at search breadth 64 reduced native lookup time by a factor of 5.04. Once query encoding was included, median latency fell from 3.116 to 3.072 ms. Exact search was faster on the 256-passage smoke workload. Exact remains the default. See the [benchmark report](docs/ANN_BENCHMARK.md) for recall, a missed neighbor, build cost and memory.

## Preview a document

After setup, run `./scripts/demo-file-ingestion.sh --sample`. It creates a three-page cricket drill in memory, reports a diagram on page 2 and reconstructs passages on pages 1 and 3. Use `./scripts/demo-file-ingestion.sh --file "backend/private/Practice notes.pdf"` for a local document. Add `--json` only to print the complete extracted text.

In [Swagger UI](http://127.0.0.1:8000/docs), open **POST /api/v1/ingestion/preview-file** and choose **Try it out** to select a file. Use trusted local documents up to 5 MiB and 30 pages. Preview never saves documents. OCR is unavailable. See [File ingestion](docs/FILE_INGESTION.md) for curl examples, provenance, limits and timings.

## Process original coaching notes

After setup, run `./scripts/demo-ingestion.sh` without a server. It processes 12 notes into 15 passages using the default 600-character window. Try `--repeat-first --json` to see duplicate handling and source reconstruction.

For your own text, open [Swagger UI](http://127.0.0.1:8000/docs) and execute `POST /api/v1/ingestion/preview`. The API processes one document in memory and returns its revision, passages and original source spans. See [Ingestion](docs/INGESTION.md) for the contract, limits and local experiment.

## Try the worked example

*How can I score faster in the last two overs?*

Switch between **Keyword** and **Meaning**. A scoreboard description repeats the words in the question. A coaching note uses the cricket term *death overs* and gives batting advice. The highlights and explanations are hand-authored. The connection indicator and API version come from the running service.

## Quick start

Use Python 3.12, Node.js 26 and npm. Browser tests use installed Chrome on macOS. See [Development](docs/DEVELOPMENT.md) for local Python provisioning, other supported Node versions and Playwright setup.

From the repository root, install once and run the checks.

```sh
python3.12 -m venv backend/.venv
backend/.venv/bin/python -m pip install --require-hashes -r backend/requirements-dev.txt
npm ci --prefix frontend
./scripts/check.sh
```

Start the preview pair. Press Ctrl-C to stop both.

```sh
./scripts/dev.sh
```

Open the [frontend](http://127.0.0.1:3000), [API metadata](http://127.0.0.1:8000/), [health check](http://127.0.0.1:8000/api/v1/health) or [Swagger UI](http://127.0.0.1:8000/docs). If a port is busy, follow the printed URLs. The launcher supplies matching loopback settings. No environment files are required.

For separate servers, set `NEXT_PUBLIC_API_URL` in `frontend/.env.local` and `VECTORSEEK_CORS_ORIGINS` in `backend/.env` if you change the defaults. The two `.env.example` files show the format. Browser settings are public.

## What runs today

| Area | Responsibility | Tools |
| --- | --- | --- |
| `frontend/src/app`, `components` | Illustrative landing page and live search, reader, documents and history at `/workspace` | Next.js App Router, React, strict TypeScript, Tailwind CSS, Lucide |
| `frontend/src/lib`, `types` | API configuration, response checks, citation verification and serialized requests | Zod, Fetch and AbortSignal |
| `backend/app/ingestion`, `backend/examples` | File extraction, page attribution, normalization, position mapping, passage generation and cricket demos | Python, Pydantic, pypdf, ReportLab for fixtures |
| `backend/app/retrieval`, `backend/search_tests` | BM25, CPU embeddings, flat and HNSW search, hybrid explanations, cache and numerical checks | Python, Sentence Transformers, PyTorch, FAISS CPU, NumPy |
| `backend/app/api`, `backend/app/schemas` | Metadata, versioned liveness, ingestion preview, workspace routes and OpenAPI | FastAPI, Pydantic, Uvicorn |
| `backend/app/workspace` | Document versions, migrations, page reconstruction, in-memory indexes and opt-in history | Python sqlite3, Pydantic |
| `backend/tests`, `frontend/tests` | API contracts and browser behavior | pytest, HTTPX2, Playwright |
| `backend/evaluation` | Frozen questions, occurrence-level rankings, latency and failure recovery | Python, SQLite, local HTTP |
| `scripts`, `docs` | Local startup, verification and design notes | Bash, Python, Markdown |

The browser calls FastAPI directly. Health checks run on load and on request. The example stays interactive when the API is offline. [Architecture](docs/ARCHITECTURE.md) describes the separate preview and local retrieval paths.

## Where the project is headed

Phase 09 measures search quality and recovery on the existing local product. Run `./scripts/check-insights.sh` after model setup for independent numerical checks. [GitHub Actions](https://github.com/Thejas663/vectorseek/actions/workflows/verify.yml) separates the lightweight and native CPU checks. Release work remains ahead.

- [Roadmap](docs/ROADMAP.md) lists the ten phases and their completion criteria.
- [Progress](docs/PROGRESS.md) records verification and limitations.
- [Decisions](docs/DECISIONS.md) explains the trade-offs and when to revisit them.
- [Development](docs/DEVELOPMENT.md) covers setup, tests, configuration and troubleshooting.

## Acknowledgments

Inspired by [Yash Goyal’s Semantic Search Engine](https://github.com/YashG1836/Semantic_Search_Engine-). VectorSeek is an independent implementation.

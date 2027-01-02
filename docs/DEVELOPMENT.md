# Local development

Run commands from the checkout root unless a different directory is shown. Use a POSIX system with Bash, Python 3.12 and npm. Node 26 is the tested runtime. The package also accepts Node 22.18+, 24 and newer releases starting at 26. Keep the working directory quoted if its path contains spaces.

## Install once

With Python 3.12 already available, create the environment.

```sh
python3.12 -m venv backend/.venv
```

If only the system Python is available on macOS, use this alternative with Python 3 and pip. It keeps the interpreter, tool and cache under the checkout. Keep `.tools/python` in place while this environment exists.

```sh
python3 -m pip install --target .tools --no-cache-dir uv==0.14.0
export UV_PYTHON_INSTALL_DIR="$PWD/.tools/python" UV_CACHE_DIR="$PWD/.tools/uv-cache"
.tools/bin/uv python install 3.12 --no-bin
.tools/bin/uv venv --python 3.12 --seed backend/.venv
```

Install both sets of dependencies. The development file includes the runtime pins.

```sh
backend/.venv/bin/python -m pip install --require-hashes -r backend/requirements-dev.txt
npm ci --prefix frontend
```

Playwright runs one headless browser at a time. On macOS it uses an existing Google Chrome. Elsewhere it defaults to Playwright Chromium. To use bundled Chromium instead, run the following once and set the channel in any new shell used for checks.

```sh
(cd frontend && npx playwright install chromium)
export PLAYWRIGHT_CHANNEL=chromium
```

## Optional local search

The default development lock and `./scripts/check.sh` have no ML requirement. The optional `backend/requirements-search.txt` includes that same lock plus the CPU stack for macOS arm64 and Python 3.12. See [Retrieval](RETRIEVAL.md) for setup, local documents and first-run downloads. Use `./scripts/check-search.sh` for the additional offline numerical and real-model tests. Missing model files fail that command.

For the [opt-in SQLite API](WORKSPACE.md), run `./scripts/workspace.sh` after the same search setup. The workspace uses port 8010 by default. Use `./scripts/check-workspace.sh` for the offline HTTP demonstration with isolated data and real restarts. The combined development launcher explicitly disables workspace mode so reload cannot initialize a second model or create a database.

For ad hoc Python sessions on macOS, use `bash -c 'source scripts/search-env.sh && exec "$python" -P'`. The launcher selects one OpenMP library before Python imports PyTorch, FAISS or scikit-learn. If a native initialization fails, verify the pinned environment and the launcher settings. Keep duplicate runtime initialization disabled.

## Run and stop

For live search, follow [model setup](RETRIEVAL.md#reproduce-the-demo), then run `./scripts/workspace-web.sh --demo` for the temporary collection or `./scripts/workspace-web.sh` for persistent documents. Follow the printed `/workspace` link after the production build. Ctrl-C stops both children. Rerun after frontend edits. The [website guide](WEBSITE.md) explains port overrides, storage and recovery.

`./scripts/dev.sh` starts Uvicorn with reload and Next.js in development mode. It picks the first free IPv4 loopback ports in 3000–3099 and 8000–8099. It sets the frontend API URL and backend allowlist for that pair, overriding those two settings for its children. Open the printed frontend address. Ctrl-C stops both process groups. A server exit stops its sibling. No packages are installed on startup.

For custom origins or to stop just the API, use two terminals instead. Stop each with Ctrl-C.

```sh
(cd backend && .venv/bin/python -m uvicorn app.main:app --reload --reload-dir app --host 127.0.0.1 --port 8000)
```

```sh
(cd frontend && npm run dev -- --hostname 127.0.0.1 --port 3000)
```

### Configuration for separate servers

| File | Variable | Default |
| --- | --- | --- |
| `frontend/.env.local` | `NEXT_PUBLIC_API_URL` | `http://127.0.0.1:8000` |
| `backend/.env` | `VECTORSEEK_CORS_ORIGINS` | `["http://127.0.0.1:3000","http://localhost:3000"]` |
| `backend/.env` | `VECTORSEEK_FILE_LIMITS` | `{}` uses all [file ceilings](FILE_INGESTION.md#limits-and-failures). For example, `{"max_pages":10,"max_file_bytes":1048576}` lowers two limits. |
| `backend/.env` | `VECTORSEEK_MAX_CONCURRENT_FILES` | `1` per process. Accepts 1 or 2. |

Start from the adjacent `.env.example` files. Process variables take precedence. Use the public API base without credentials, a query string or fragment. Next.js embeds it in client code at build time. Restart development servers or rebuild production after changes. Use exact lower-case HTTP(S) origins with no path, wildcard, trailing slash or default port. Remember that localhost and 127.0.0.1 are distinct origins.

## Preview text

Run `./scripts/demo-ingestion.sh` from the root with just the backend environment installed. Append `--repeat-first --json` for a structured duplicate example or `--benchmark` for generated-input timings. Neither mode requires running servers.

With the API running, open [Swagger UI](http://127.0.0.1:8000/docs), expand **POST /api/v1/ingestion/preview**, choose **Try it out**, edit the JSON and execute. Use [Ingestion](INGESTION.md) to interpret original and normalized offsets or reproduce the request with curl.

Keep private inputs in `backend/private/`, `backend/uploads/` or `backend/data/`. Generated models, indexes and embeddings belong in the respective artifact directories under the repository or package root. Python modules with those names inside `backend/app/` remain trackable. The tracked cricket examples are original public fixtures with LF line endings.

## Preview files

Install the updated development lock before restarting the API. Run `./scripts/demo-file-ingestion.sh --sample` or `./scripts/demo-file-ingestion.sh --file "backend/private/Practice notes.pdf"`. The script resolves relative paths from your working directory. Use `--json` only when it is safe to print all text. The CLI uses the Python defaults independently of server environment settings.

Open **POST /api/v1/ingestion/preview-file** in Swagger to select a PDF, TXT or Markdown file. See [File ingestion](FILE_INGESTION.md) for reproducible curl examples and the benchmark. ReportLab creates the sample in memory. The service needs only the runtime lock. Keep logging at the normal warning level or more verbose for pypdf so the adapter can detect parser warnings.

## Verify

Run `./scripts/check.sh` after installation. It checks installed Python dependencies, Ruff lint and formatting, pytest, ESLint, strict TypeScript, the production build and Playwright in sequence. Playwright starts a separate production web server on loopback port 3100 and intercepts health and workspace calls for deterministic responses. To choose another test port, run `TEST_PORT=3200 ./scripts/check.sh`.

With the search lock and pinned model installed, run `./scripts/check-search.sh`, `./scripts/check-workspace.sh`, `./scripts/check-insights.sh` and `./scripts/check-workspace-web.sh` sequentially. The last command runs production Chrome scenarios with a real API and scratch databases, including two API restarts. It writes demo and generated test captures under ignored `tmp/phase08/verified/` and `tmp/phase08/regression/`. The [numerical check](INSIGHTS.md) prints two JSON lines. A synthetic memory trial runs in its own process first, then a real API checks every development question. It exercises the system clipboard with a demo citation. Save previous clipboard contents first if needed.

Run `./scripts/evaluate.sh --check-report` to verify the saved rankings and generated tables with development dependencies alone. With native dependencies, `./scripts/evaluate.sh --all` verifies tokenizer coverage, repeats all rankings, benchmarks loopback HTTP and injects a failed exact build in a temporary process. See [the protocol and CI paths](EVALUATION.md#reproduce). Run one heavy command at a time. The live suite now adds a fifth scenario with a saved note, a failing search and a successful retry.

Individual checks can be run as follows. Build before running the browser tests.

```sh
(cd backend && .venv/bin/ruff check . ../scripts && .venv/bin/ruff format --check . ../scripts)
(cd backend && .venv/bin/python -m pytest -q)
(cd backend && .venv/bin/python -m pytest -q tests/ingestion tests/test_ingestion_api.py)
(cd backend && .venv/bin/python -m pytest -q tests/test_file_ingestion.py tests/test_file_api.py)
(cd frontend && npm run lint && npm run typecheck)
(cd frontend && npm run build && npm test)
```

For a live smoke test with separate servers, open the page and [Swagger UI](http://127.0.0.1:8000/docs). Confirm the version agrees with the health response. Stop the API, choose **Check API connection**, switch perspectives, restart the API and choose **Retry**. The page should reconnect and keep the selection. No background polling occurs.

```sh
curl -i -H 'Origin: http://127.0.0.1:3000' http://127.0.0.1:8000/api/v1/health
```

### Update a dependency deliberately

Edit the relevant `.in` file and compile the runtime list first with uv 0.14.0 on Python 3.12. For an intentional upgrade within an existing range, add `--upgrade-package NAME` to the appropriate compile command. Review both generated diffs, reinstall and run all checks.

```sh
cd backend
../.tools/bin/uv pip compile --generate-hashes requirements.in -o requirements.txt
../.tools/bin/uv pip compile --generate-hashes requirements-dev.in -o requirements-dev.txt
../.tools/bin/uv pip compile --generate-hashes requirements-search.in -o requirements-search.txt
```

Use `uv` directly if already installed. In `frontend`, use npm with exact versions and commit the matching lockfile. Review `npm audit` before deciding on remediation.

## Troubleshooting

- **Unavailable** — Use the printed ports, verify the API directly and check the browser origin against CORS. The health client waits five seconds. The workspace client allows 90 seconds per network attempt for cold inference.
- **Invalid response** — Check the target server and the JSON contract. The client expects a healthy VectorSeek API and a numeric three-part version.
- **Startup validation error** — Check that the allowlist is a nonempty JSON array of complete origins. Remove unknown keys from the backend environment file.
- **Browser executable missing** — Install Chromium and set the channel as shown above, or select an installed Chrome with `PLAYWRIGHT_CHANNEL=chrome`.
- **Blocked local sockets** — Uvicorn, Next.js, Turbopack workers and the browser tests require loopback access. A restricted shell can prevent even the production build. Retry in a shell that permits local ports with a fresh Next.js build cache.
- **Swagger shell without controls** — FastAPI serves the schema locally. Its default Swagger UI loads assets from a CDN. The raw [OpenAPI document](http://127.0.0.1:8000/openapi.json) remains available offline.

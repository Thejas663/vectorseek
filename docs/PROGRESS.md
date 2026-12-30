# Engineering progress

## Phase 02A · Plain-text ingestion

**Verified locally** on Apple Silicon with Python 3.12.16, Node 26.13.1 and npm 11.20.0. Phase 02B remains pending.

The independent Python pipeline validates plain text, fingerprints revisions, maps conservative normalization back to original code points and generates bounded, ordered passages. The API exposes a stateless preview. Only the phase label and status copy changed on the landing page.

### Evidence

| Check | Observed result |
| --- | --- |
| Combined verification | Ruff lint and format, ESLint, strict TypeScript and production build passed. 72 backend tests passed, including all 12 existing tests and 60 new cases. All 8 Playwright tests passed. |
| Provenance | Seeded Unicode and whitespace invariants, repeated phrases, separate Python processes and original-slice reconstruction passed. Two CLI runs produced identical JSON. |
| Coaching examples | 12 documents, 5,828 original characters, 5,815 normalized characters and 15 passages. A thirteenth repeat mapped to the first submission. |
| Live preview | Swagger execution and a browser POST from the local frontend origin returned 200. Valid JSON preflight succeeded. Tests covered unapproved origins and oversized streams with absent or understated lengths. |
| Measurements | Three input sizes, three warmups and 11 timed runs each. See [Ingestion](INGESTION.md) for medians, peak Python allocations and limits. |
| Tracking | Git permits Python modules under app data, embeddings, indexes and models. Scoped private and generated files remain ignored. |

### Review and next step

- **Correctness** — A short paragraph followed by a long word exposed an awkward cut. The splitter now considers earlier whole-word boundaries and tests the maximum even when inspecting a separator just beyond it.
- **Resources** — Text, overlap, output, collection and streamed body limits bound each call. No submitted source is saved by the service.
- **Retrieval integration** — Both future retrieval modes can consume identical passage IDs. Changes to source revision or window policy invalidate derived IDs. Character windows still need token checks before embedding.
- **Repository** — The locked environment supports route-level byte limits. No new dependencies were installed. The approved worked example remains independent of ingestion.

Start Phase 02B with a small file-to-page contract and an original multipage fixture. Decide how a file revision relates to page-local text offsets and how empty or unsupported pages are reported. No file parsing, persistence, ranking or model inference has been added.

## Phase 01 · Engineering foundation and product identity

**Implemented and verified locally** on Apple Silicon with Python 3.12.16, Node 26.13.1 and npm 11.20.0.

The project has a typed FastAPI service, a static Next.js shell, two interactive client components, project-local dependencies, a combined launcher and a sequential verification script. The [decision record](DECISIONS.md) explains the modular backend, direct browser requests, explicit CORS and the choice to start with CPU-based retrieval in later phases.

### Evidence

| Check | Observed result |
| --- | --- |
| Installation | Hash-pinned Python requirements and clean npm install succeeded. pip check found no broken requirements. npm audit and pip-audit reported no known vulnerabilities at verification time. |
| `./scripts/check.sh` | Ruff lint and format, ESLint, strict TypeScript and Next.js production build passed. pytest passed 12 tests and Playwright passed 8. Zero failures. |
| Live service | Metadata, health, Swagger UI and OpenAPI loaded. The browser showed service version 0.1.0. One initial health request and one manual recheck were observed. |
| Recovery | Stopped the API with the production page open, checked the unavailable state, selected Meaning, restarted the API and retried successfully. The selection persisted. |
| Layout | Inspected both perspectives in Chrome at 1440×900, 1280×800, 768×1024, 390×844 and 320×568. No horizontal overflow, clipped text, broken images or hydration errors observed after fixes. |
| Startup | Invoked scripts from a path containing spaces and from a different working directory. Temporary listeners forced fallback to 3001 and 8001. Verified the docs link, CORS and shutdown without disturbing either listener. |

### Review findings

- **Engineering** — Marked all health fields as required in the serialized OpenAPI schema. Ensured an abandoned development mount cannot produce a duplicate request. Aligned the Node minimum with the dependency tree.
- **Design** — Moved the artwork clear of phone copy, fixed a one-pixel overflow and added a layout regression test. Verified keyboard switching and visible feedback.
- **Interview readiness** — Kept the example separate from the live service. The API demonstrates liveness and contract validation. The planned retrieval diagrams describe future work.

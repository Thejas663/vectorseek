# Phase 01 · Engineering foundation and product identity

**Implemented and verified locally** on Apple Silicon with Python 3.12.16, Node 26.13.1 and npm 11.20.0.

The project has a typed FastAPI service, a static Next.js shell, two interactive client components, project-local dependencies, a combined launcher and a sequential verification script. The [decision record](DECISIONS.md) explains the modular backend, direct browser requests, explicit CORS and the choice to start with CPU-based retrieval in later phases.

## Evidence

| Check | Observed result |
| --- | --- |
| Installation | Hash-pinned Python requirements and clean npm install succeeded. pip check found no broken requirements. npm audit and pip-audit reported no known vulnerabilities at verification time. |
| `./scripts/check.sh` | Ruff lint and format, ESLint, strict TypeScript and Next.js production build passed. pytest passed 12 tests and Playwright passed 8. Zero failures. |
| Live service | Metadata, health, Swagger UI and OpenAPI loaded. The browser showed service version 0.1.0. One initial health request and one manual recheck were observed. |
| Recovery | Stopped the API with the production page open, checked the unavailable state, selected Meaning, restarted the API and retried successfully. The selection persisted. |
| Layout | Inspected both perspectives in Chrome at 1440×900, 1280×800, 768×1024, 390×844 and 320×568. No horizontal overflow, clipped text, broken images or hydration errors observed after fixes. |
| Startup | Invoked scripts from a path containing spaces and from a different working directory. Temporary listeners forced fallback to 3001 and 8001. Verified the docs link, CORS and shutdown without disturbing either listener. |

## Review findings

- **Engineering** — Marked all health fields as required in the serialized OpenAPI schema. Ensured an abandoned development mount cannot produce a duplicate request. Aligned the Node minimum with the dependency tree.
- **Design** — Moved the artwork clear of phone copy, fixed a one-pixel overflow and added a layout regression test. Verified keyboard switching and visible feedback.
- **Interview readiness** — Kept the example separate from the live service. The API demonstrates liveness and contract validation. The planned retrieval diagrams describe future work.

## Limits and next step

The worked example is fixed. There is no search endpoint, document store, trained model, index or benchmark. The indicator reflects the last check. Browser coverage is Chromium-based, and interactive Swagger assets require network access. The [development guide](DEVELOPMENT.md) includes a live recovery procedure to complement intercepted browser tests.

Start Phase 02 by defining a document and passage contract using a small, original text fixture. Specify stable IDs, source spans, normalization, empty input handling and repeatable chunk boundaries before adding format-specific extraction. See the [roadmap](ROADMAP.md).

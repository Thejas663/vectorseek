#!/usr/bin/env bash
set -euo pipefail
source "$(dirname "$0")/common.sh"

cd "$root/backend"
"$python" -c 'import pytest, httpx2, ruff' ||
  fail "Install requirements-dev.txt into backend/.venv."
"$python" -m pip --disable-pip-version-check --no-cache-dir check
.venv/bin/ruff check . ../scripts
.venv/bin/ruff format --check . ../scripts
"$python" -m pytest -q

cd "$root/frontend"
for tool in eslint tsc playwright; do
  [[ -x "node_modules/.bin/$tool" ]] || fail "Missing $tool. Run npm ci in frontend/."
done
npm run lint
npm run typecheck
npm run build
npm test

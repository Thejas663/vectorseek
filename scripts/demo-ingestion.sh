#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../backend"
if [[ ! -x .venv/bin/python ]] || ! .venv/bin/python -c 'import pydantic'; then
  echo "Set up backend/.venv first. See docs/DEVELOPMENT.md." >&2
  exit 1
fi
exec .venv/bin/python -m examples.demo_ingestion "$@"

#!/usr/bin/env bash
set -euo pipefail
backend="$(cd "$(dirname "$0")/../backend" && pwd -P)"
python="$backend/.venv/bin/python"
if [[ ! -x "$python" ]] || ! "$python" -I -c 'import pypdf, reportlab, pydantic'; then
  echo "Install backend/requirements-dev.txt into backend/.venv. See docs/DEVELOPMENT.md." >&2
  exit 1
fi
# Preserve the caller's working directory for relative document paths.
export PYTHONPATH="$backend"
exec "$python" -P -m examples.demo_file_ingestion "$@"

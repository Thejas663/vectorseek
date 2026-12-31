#!/usr/bin/env bash
set -euo pipefail
source "$(dirname "$0")/search-env.sh"
cd "$backend"
exec "$python" -P -m pytest -q -s search_tests

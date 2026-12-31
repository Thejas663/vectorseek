#!/usr/bin/env bash
set -euo pipefail
source "$(dirname "$0")/search-env.sh"
exec "$python" -P -m examples.benchmark_ann "$@"

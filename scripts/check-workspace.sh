#!/usr/bin/env bash
set -euo pipefail
source "$(dirname "$0")/search-env.sh"
unset PYTHONOPTIMIZE
exec "$python" -P -m examples.check_workspace

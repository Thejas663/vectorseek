#!/usr/bin/env bash
set -euo pipefail
source "$(dirname "$0")/common.sh"
export PYTHONPATH="$root/backend"
exec "$python" "$root/scripts/workspace_web.py" "$@"

#!/usr/bin/env bash
set -euo pipefail
source "$(dirname "$0")/common.sh"
source "$(dirname "$0")/search-env.sh"
unset PYTHONOPTIMIZE
exec "$python" "$root/scripts/check_workspace_web.py"

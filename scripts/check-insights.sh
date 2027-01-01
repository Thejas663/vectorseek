#!/usr/bin/env bash
set -euo pipefail
source "$(dirname "$0")/search-env.sh"
unset PYTHONOPTIMIZE
"$python" -P -m examples.check_insights --stress
exec "$python" -P -m examples.check_insights

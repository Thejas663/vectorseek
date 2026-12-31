#!/usr/bin/env bash
set -euo pipefail
source "$(dirname "$0")/search-env.sh"
umask 077
export VECTORSEEK_WORKSPACE_ENABLED=true
exec "$python" -P -m uvicorn app.main:app --host 127.0.0.1 --port "${VECTORSEEK_WORKSPACE_PORT:-8010}" \
  --workers 1 --no-access-log --no-proxy-headers

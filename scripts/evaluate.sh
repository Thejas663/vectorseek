#!/usr/bin/env bash
set -euo pipefail
source "$(dirname "$0")/search-env.sh"
unset PYTHONOPTIMIZE
cd "$backend/.."
[[ $# == 1 ]] || { echo 'Choose one evaluation stage. See backend/evaluation/PROTOCOL.md.' >&2; exit 2; }
case "$1" in
  --integrity) exec "$python" -P -c 'from evaluation.fixture import inputs; print([(s.name,s.fingerprint) for s in inputs()])' ;;
  --check-record) exec "$python" -P -m evaluation.check_record ;;
  --check-report|--report) exec "$python" -P -m evaluation.report "$1" ;;
  --all)
    for stage in --preflight --quality --latency --recovery --check-report; do
      ./scripts/evaluate.sh "$stage"
    done
    exit ;;
  --preflight|--quality|--latency|--recovery) ;;
  *) echo "Unknown stage. See backend/evaluation/PROTOCOL.md." >&2; exit 2 ;;
esac
"$python" -P -c 'from importlib.util import find_spec;import sys;sys.exit(not all(find_spec(name) for name in ("tokenizers","sentence_transformers","numpy","torch","faiss")))' || {
  echo 'Install the CPU lock in docs/RETRIEVAL.md, then run ./scripts/demo-search.sh --setup' >&2
  exit 1
}
if [[ "$1" == --preflight ]]; then
  exec "$python" -P -m evaluation.fixture
fi
exec "$python" -P -m evaluation "${1#--}"

# Source in a Bash subprocess before starting Python. Keep this local to retrieval.
backend="$(cd "$(dirname "${BASH_SOURCE[0]}")/../backend" && pwd -P)"
python="$backend/.venv/bin/python"
if [[ ! -x "$python" ]]; then
  echo "Create backend/.venv with Python 3.12. See docs/RETRIEVAL.md." >&2
  exit 1
fi
export PYTHONPATH="$backend"
export HF_HOME="$backend/models/hf" HF_HUB_OFFLINE=1 HF_HUB_DISABLE_TELEMETRY=1
export HF_HUB_DISABLE_PROGRESS_BARS=1 TOKENIZERS_PARALLELISM=false
export OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 VECLIB_MAXIMUM_THREADS=1
if [[ "$OSTYPE" == darwin* ]]; then
  # The arm64 wheels each bundle libomp. Resolve all three to the same library.
  export DYLD_LIBRARY_PATH="$backend/.venv/lib/python3.12/site-packages/torch/lib"
  export KMP_DUPLICATE_LIB_OK=FALSE
fi

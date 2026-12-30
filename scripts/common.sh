# Shared preflight. Sourced by dev.sh and check.sh with strict mode enabled.
root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd -P)"
python="$root/backend/.venv/bin/python"

fail() {
  printf 'VectorSeek: %s\n' "$1" >&2
  exit 1
}

for tool in node npm; do
  command -v "$tool" >/dev/null || fail "Install $tool first. See docs/DEVELOPMENT.md."
done
node -e 'const [major, minor] = process.versions.node.split(".").map(Number);
  process.exit((major === 22 && minor >= 18) || major === 24 || major >= 26 ? 0 : 1)' ||
  fail "Use Node 22.18+, 24 or 26. See frontend/package.json."
[[ -x "$root/frontend/node_modules/.bin/next" ]] ||
  fail "Run npm ci in frontend/ first."
[[ -x "$python" ]] ||
  fail "Create backend/.venv with Python 3.12. See docs/DEVELOPMENT.md."
"$python" -c 'import fastapi, pydantic_settings, uvicorn' ||
  fail "Install backend/requirements-dev.txt into backend/.venv."
export NEXT_TELEMETRY_DISABLED=1

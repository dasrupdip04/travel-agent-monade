#!/usr/bin/env bash
# Usage: GEMINI_API_KEY=... ./run_agent.sh --version final|baseline [--port 8765]
set -euo pipefail
cd "$(dirname "$0")"
VERSION=final
while [[ $# -gt 0 ]]; do
  case "$1" in
    --version) VERSION="${2:?--version needs a value}"; shift 2 ;;
    --version=*) VERSION="${1#*=}"; shift ;;
    --port) export AGENT_PORT="${2:?}"; shift 2 ;;
    *) echo "unknown argument: $1" >&2; exit 2 ;;
  esac
done
[[ -f "versions/$VERSION/config.json" ]] || { echo "no such version: $VERSION (see versions/)" >&2; exit 2; }
command -v python3 >/dev/null || { echo "python3 (>=3.10) is required" >&2; exit 1; }
python3 -c 'import sys; sys.exit(0 if sys.version_info >= (3,10) else 1)' || { echo "python3 >= 3.10 is required" >&2; exit 1; }
[[ -d .venv ]] || python3 -m venv .venv
stamp=.venv/.requirements.sha; want="$(shasum requirements.txt | cut -d' ' -f1)"
if [[ "$(cat "$stamp" 2>/dev/null || true)" != "$want" ]]; then
  echo "Installing dependencies (first run only)..." >&2
  .venv/bin/python -m pip install -q --upgrade pip >/dev/null
  .venv/bin/python -m pip install -q -r requirements.txt && echo "$want" > "$stamp"
fi
exec .venv/bin/python -m agent.server --version "$VERSION"

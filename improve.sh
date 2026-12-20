#!/usr/bin/env bash
# Usage: GEMINI_API_KEY=... ./improve.sh [--rounds 2] [--max-calls N] [--quick] [--from v0]
# Needs only GEMINI_API_KEY. Prints its estimated free-tier use first and stops at --max-calls or at a daily-quota error.
set -euo pipefail
cd "$(dirname "$0")"
command -v python3 >/dev/null || { echo "python3 (>=3.10) is required" >&2; exit 1; }
[[ -d .venv ]] || python3 -m venv .venv
stamp=.venv/.requirements.sha; want="$(shasum requirements.txt | cut -d' ' -f1)"
if [[ "$(cat "$stamp" 2>/dev/null || true)" != "$want" ]]; then
  .venv/bin/python -m pip install -q --upgrade pip >/dev/null; .venv/bin/python -m pip install -q -r requirements.txt && echo "$want" > "$stamp"
fi
export LIVE_MODEL_CHAIN="${LIVE_MODEL_CHAIN:-gemini-4-live,gemini-3.8-live}"
exec .venv/bin/python -m evals.improve "$@"

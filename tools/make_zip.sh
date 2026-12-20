#!/usr/bin/env bash
# Builds ../ria-submission.zip from this folder WITHOUT secrets or bulk: no .env, .venv, caches, scratch runs/ and calls/.  Includes .git (full version history) and chat_exports/.
set -euo pipefail
cd "$(dirname "$0")/.."
out="../ria-submission.zip"; rm -f "$out"
zip -qr "$out" . -x ".env" ".venv/*" "*/__pycache__/*" "*.pyc" "runs/*" "calls/*" ".pytest_cache/*" ".DS_Store" "*/.DS_Store"
unzip -l "$out" | grep -E "\.env$" && { echo "ERROR: .env in zip"; rm -f "$out"; exit 1; } || true
ls -lh "$out"

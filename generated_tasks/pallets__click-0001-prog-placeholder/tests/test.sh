#!/usr/bin/env bash
set -uo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
mkdir -p /logs/verifier
export PYTHONPATH="/app/src${PYTHONPATH:+:$PYTHONPATH}"
python3 "$HERE/grade.py" "$HERE" "${APP_DIR:-/app}"

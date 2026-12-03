#!/usr/bin/env bash
set -uo pipefail
# Usage: run_script.sh <tests_dir> <app_dir>
TESTS_DIR="${1:-$(cd "$(dirname "$0")" && pwd)}"
APP="${2:-/app}"
mkdir -p /logs/verifier

# Derive the unique test files named in the F2P/P2P manifests and run ONLY
# the ones that are present in the current tree. Naming a missing path makes
# pytest abort before running anything -- including the tests that exist.
FILES=$(python3 - "$TESTS_DIR" <<\PY
import json, sys
from pathlib import Path
tests_dir = Path(sys.argv[1])
ids = []
for name in ('fail_to_pass.json', 'pass_to_pass.json'):
    p = tests_dir / name
    if p.is_file():
        ids.extend(json.loads(p.read_text()))
files = []
for tid in ids:
    f = tid.split('::', 1)[0]
    if f not in files:
        files.append(f)
print(' '.join(files))
PY
)

PRESENT_FILES=""
for f in $FILES; do
  if [ -f "$APP/$f" ]; then
    PRESENT_FILES="$PRESENT_FILES $f"
  else
    echo "SKIP missing: $f" >&2
  fi
done

if [ -z "$PRESENT_FILES" ]; then
  echo "no manifest test files present" >&2
  exit 0
fi

cd "$APP"
# -o addopts= clears repo-configured addopts (e.g. coverage) that would
# otherwise interfere with a targeted run.
python3 -m pytest $PRESENT_FILES -rA --tb=short -p no:cacheprovider -o addopts= 2>/logs/verifier/stderr.log

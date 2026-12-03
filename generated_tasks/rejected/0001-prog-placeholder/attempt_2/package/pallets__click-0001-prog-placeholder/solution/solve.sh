#!/usr/bin/env bash
set -euo pipefail
# apply the gold reference implementation into the repo at /app
APP="${APP_DIR:-/app}"
git -C "$APP" apply --verbose "$(dirname "$0")/patch.diff"
echo "Gold patch applied"

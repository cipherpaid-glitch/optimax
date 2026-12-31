#!/usr/bin/env bash
# Launch Optimax from anywhere (desktop entry friendly).
set -euo pipefail
DIR="$(cd "$(dirname "$(readlink -f "${BASH_SOURCE[0]}")")" && pwd)"
cd "$DIR"
exec /usr/bin/python3 "$DIR/main.py" "$@"

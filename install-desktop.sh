#!/usr/bin/env bash
# Install the Optimax desktop entry for this checkout into the KDE launcher.
set -euo pipefail

DIR="$(cd "$(dirname "$(readlink -f "${BASH_SOURCE[0]}")")" && pwd)"
APPS="${XDG_DATA_HOME:-$HOME/.local/share}/applications"
TARGET="$APPS/optimax.desktop"
mkdir -p "$APPS"

python3 - "$DIR" "$TARGET" <<'PY'
import sys
from pathlib import Path

src_dir = Path(sys.argv[1]).resolve()
target = Path(sys.argv[2])
text = (src_dir / "optimax.desktop").read_text(encoding="utf-8")
text = text.replace("Exec=optimax", f'Exec="{src_dir / "launch.sh"}"')
text = text.replace("Icon=optimax", f'Icon={src_dir / "assets" / "icon.svg"}')
target.write_text(text, encoding="utf-8")
PY

chmod 644 "$TARGET"

if command -v desktop-file-validate >/dev/null 2>&1; then
    desktop-file-validate "$TARGET"
fi
if command -v update-desktop-database >/dev/null 2>&1; then
    update-desktop-database "$APPS" >/dev/null 2>&1 || true
fi
if command -v kbuildsycoca6 >/dev/null 2>&1; then
    kbuildsycoca6 >/dev/null 2>&1 || true
fi

echo "Installed Optimax desktop entry to $TARGET"

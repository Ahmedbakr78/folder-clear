#!/usr/bin/env bash
# Folder Clear launcher - runs directly from the source folder.
set -euo pipefail

DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

if ! command -v python3 >/dev/null 2>&1; then
    echo "Folder Clear: python3 is required." >&2
    exit 1
fi

ZENITY_MODE=0
for arg in "$@"; do
    if [[ "$arg" == "--zenity" ]]; then
        ZENITY_MODE=1
    fi
done

if [[ "$ZENITY_MODE" -eq 0 ]] && ! python3 -c "import gi" >/dev/null 2>&1; then
    echo "Folder Clear: PyGObject (python3-gi) is required for the GTK interface." >&2
    echo "  Ubuntu/Debian: sudo apt install python3-gi gir1.2-gtk-3.0" >&2
    echo "  Or run: $0 --zenity" >&2
    exit 1
fi

exec python3 "$DIR/folder-clear.py" "$@"

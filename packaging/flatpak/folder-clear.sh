#!/usr/bin/env bash
# Launcher inside the Flatpak sandbox.
set -euo pipefail
if ! command -v python3 >/dev/null 2>&1; then
    echo "Folder Clear: python3 is missing from the Flatpak runtime." >&2
    echo "Add a Python module to the manifest or use a runtime that ships it." >&2
    exit 1
fi
exec python3 /app/share/folder-clear/folder-clear.py "$@"

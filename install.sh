#!/usr/bin/env bash
# Install Folder Clear for the current user (no sudo required).
#   ./install.sh            install into ~/.local
#   ./install.sh --uninstall
set -euo pipefail

SRC="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PREFIX="${PREFIX:-$HOME/.local}"
APP_DIR="$PREFIX/share/folder-clear"
BIN="$PREFIX/bin/folder-clear"
DESKTOP="$PREFIX/share/applications/io.github.ahmedbakr78.FolderClear.desktop"
ICON="$PREFIX/share/icons/hicolor/scalable/apps/io.github.ahmedbakr78.FolderClear.svg"

refresh_caches() {
    if command -v update-desktop-database >/dev/null 2>&1; then
        update-desktop-database "$PREFIX/share/applications" >/dev/null 2>&1 || true
    fi
    if command -v gtk-update-icon-cache >/dev/null 2>&1; then
        gtk-update-icon-cache -f -t "$PREFIX/share/icons/hicolor" >/dev/null 2>&1 || true
    fi
}

if [[ "${1:-}" == "--uninstall" ]]; then
    rm -f "$BIN" "$DESKTOP" "$ICON"
    rm -rf "$APP_DIR"
    rm -rf "$PREFIX/share/licenses/folder-clear"
    refresh_caches
    echo "Folder Clear removed from $PREFIX"
    exit 0
fi

if ! command -v python3 >/dev/null 2>&1; then
    echo "python3 is required." >&2
    exit 1
fi

mkdir -p "$APP_DIR" "$PREFIX/bin" "$(dirname "$DESKTOP")" "$(dirname "$ICON")"
install -m 644 "$SRC/folder-clear.py" "$SRC/folder_clear_gui.py" "$SRC/folder_clear_core.py" "$SRC/folder_clear_sync.py" "$SRC/folder_clear_docker.py" "$APP_DIR/"

cat >"$BIN" <<EOF
#!/usr/bin/env bash
exec python3 "$APP_DIR/folder-clear.py" "\$@"
EOF
chmod 755 "$BIN"

install -d "$PREFIX/share/licenses/folder-clear"
install -m 644 "$SRC/LICENSE" "$SRC/NOTICE" "$PREFIX/share/licenses/folder-clear/"
install -m 644 "$SRC/data/io.github.ahmedbakr78.FolderClear.desktop" "$DESKTOP"
install -m 644 "$SRC/data/io.github.ahmedbakr78.FolderClear.svg" "$ICON"
for size in 32 48 64 128 256 512; do
    install -Dm644 "$SRC/data/icons/io.github.ahmedbakr78.FolderClear-$size.png" \
        "$PREFIX/share/icons/hicolor/${size}x${size}/apps/io.github.ahmedbakr78.FolderClear.png"
done
refresh_caches

echo "Folder Clear installed."
echo "  Run:  folder-clear"
echo "  Menu: Folder Clear (in $DESKTOP)"
echo "  Remove with: $0 --uninstall"

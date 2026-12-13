#!/usr/bin/env bash
# Build a Folder Clear AppImage.
#
#   ./packaging/appimage/build-appimage.sh
#
# The AppImage is "thin": it bundles Folder Clear's Python sources, icon and
# desktop entry, and uses the host's python3 + PyGObject/GTK 3 (preinstalled on
# Ubuntu/Debian desktops). Bundling the whole GTK stack is intentionally left
# to the Flatpak package.
#
# appimagetool is downloaded from the official AppImage project on first use.
set -euo pipefail

SRC="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
VERSION="$(cd "$SRC" && python3 -c 'import folder_clear_core; print(folder_clear_core.APP_VERSION)')"
ARCH="${ARCH:-x86_64}"
WORK="${WORKDIR:-$(mktemp -d)}"
APPDIR="$WORK/FolderClear.AppDir"
OUTPUT="$SRC/dist/FolderClear-${VERSION}-${ARCH}.AppImage"
TOOL="$WORK/appimagetool.AppImage"
TOOL_URL="https://github.com/AppImage/appimagetool/releases/download/continuous/appimagetool-${ARCH}.AppImage"

cleanup() {
    if [[ -z "${WORKDIR:-}" ]]; then
        rm -rf "$WORK"
    fi
}
trap cleanup EXIT

download_tool() {
    echo "Downloading appimagetool..."
    if command -v curl >/dev/null 2>&1; then
        curl -fsSL -o "$TOOL" "$TOOL_URL"
    elif command -v wget >/dev/null 2>&1; then
        wget -qO "$TOOL" "$TOOL_URL"
    elif command -v gh >/dev/null 2>&1; then
        gh release download continuous --repo AppImage/appimagetool \
            --pattern "appimagetool-${ARCH}.AppImage" --output "$TOOL"
    else
        echo "Need curl, wget or gh to download appimagetool." >&2
        exit 1
    fi
    chmod +x "$TOOL"
}

rm -rf "$APPDIR"
mkdir -p "$APPDIR/usr/share/folder-clear" "$APPDIR/usr/share/applications"
mkdir -p "$APPDIR/usr/share/icons/hicolor/256x256/apps"

install -m 644 "$SRC/folder-clear.py" "$SRC/folder_clear_gui.py" \
    "$SRC/folder_clear_core.py" "$SRC/folder_clear_sync.py" \
    "$SRC/folder_clear_docker.py" "$APPDIR/usr/share/folder-clear/"
install -m 644 "$SRC/LICENSE" "$SRC/NOTICE" "$APPDIR/usr/share/folder-clear/"

icon="$SRC/data/icons/io.github.ahmedbakr78.FolderClear-256.png"
install -m 644 "$icon" "$APPDIR/io.github.ahmedbakr78.FolderClear.png"
install -m 644 "$icon" "$APPDIR/.DirIcon"
install -m 644 "$icon" "$APPDIR/usr/share/icons/hicolor/256x256/apps/io.github.ahmedbakr78.FolderClear.png"
install -m 644 "$SRC/packaging/appimage/folder-clear.desktop" \
    "$APPDIR/folder-clear.desktop"
install -m 644 "$SRC/packaging/appimage/folder-clear.desktop" \
    "$APPDIR/usr/share/applications/folder-clear.desktop"

cat >"$APPDIR/AppRun" <<'EOF'
#!/usr/bin/env bash
set -euo pipefail
HERE="$(dirname "$(readlink -f "${0}")")"
if ! command -v python3 >/dev/null 2>&1; then
    echo "Folder Clear: python3 is required on the host." >&2
    exit 1
fi
exec python3 "$HERE/usr/share/folder-clear/folder-clear.py" "$@"
EOF
chmod 755 "$APPDIR/AppRun"

echo "Testing the AppDir launcher..."
"$APPDIR/AppRun" --help >/dev/null

if [[ ! -x "$TOOL" ]]; then
    download_tool
fi

mkdir -p "$SRC/dist"
(
    cd "$WORK"
    if [[ ! -d squashfs-root ]]; then
        "$TOOL" --appimage-extract >/dev/null
    fi
    ARCH="$ARCH" ./squashfs-root/AppRun --no-appstream "$APPDIR" "$OUTPUT"
)
chmod +x "$OUTPUT"
echo "Built: $OUTPUT"

#!/usr/bin/env bash
# Build a native .deb package for Folder Clear.
# Requires: dpkg-deb, python3.  Output: dist/folder-clear_<version>_all.deb
set -euo pipefail

SRC="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
VERSION="$(cd "$SRC" && python3 -c 'import folder_clear_core; print(folder_clear_core.APP_VERSION)')"
PKG="folder-clear"
ARCH="all"
STAGE="$(mktemp -d)"
trap 'rm -rf "$STAGE"' EXIT

ROOT="$STAGE/${PKG}_${VERSION}_${ARCH}"
mkdir -p \
    "$ROOT/DEBIAN" \
    "$ROOT/usr/bin" \
    "$ROOT/usr/share/folder-clear" \
    "$ROOT/usr/share/applications" \
    "$ROOT/usr/share/icons/hicolor/scalable/apps" \
    "$ROOT/usr/share/doc/$PKG"

install -m 644 "$SRC/folder-clear.py" "$SRC/folder_clear_gui.py" "$SRC/folder_clear_core.py" "$SRC/folder_clear_sync.py" "$SRC/folder_clear_docker.py" \
    "$ROOT/usr/share/folder-clear/"
cat >"$ROOT/usr/bin/folder-clear" <<'EOF'
#!/usr/bin/env bash
exec python3 /usr/share/folder-clear/folder-clear.py "$@"
EOF
chmod 755 "$ROOT/usr/bin/folder-clear"

install -m 644 "$SRC/data/io.github.ahmedbakr78.FolderClear.desktop" \
    "$ROOT/usr/share/applications/"
install -Dm644 "$SRC/packaging/flatpak/io.github.ahmedbakr78.FolderClear.metainfo.xml" \
    "$ROOT/usr/share/metainfo/io.github.ahmedbakr78.FolderClear.metainfo.xml"
install -m 644 "$SRC/data/io.github.ahmedbakr78.FolderClear.svg" \
    "$ROOT/usr/share/icons/hicolor/scalable/apps/"
for size in 32 48 64 128 256 512; do
    install -Dm644 "$SRC/data/icons/io.github.ahmedbakr78.FolderClear-$size.png" \
        "$ROOT/usr/share/icons/hicolor/${size}x${size}/apps/io.github.ahmedbakr78.FolderClear.png"
done
install -m 644 "$SRC/README.md" "$ROOT/usr/share/doc/$PKG/README.md"
install -m 644 "$SRC/LICENSE" "$ROOT/usr/share/doc/$PKG/LICENSE"
install -m 644 "$SRC/NOTICE" "$ROOT/usr/share/doc/$PKG/NOTICE"

cat >"$ROOT/DEBIAN/control" <<EOF
Package: $PKG
Version: $VERSION
Section: utils
Priority: optional
Architecture: $ARCH
Depends: python3, python3-gi, gir1.2-gtk-3.0
Recommends: zenity, pkexec | policykit-1
Maintainer: Folder Clear Contributors <noreply@example.invalid>
Homepage: https://github.com/Ahmedbakr78/folder-clear
Description: full-system folder scanner and file controller
 Folder Clear is a GTK 3 application to browse, scan and manage folders
 across the whole Linux filesystem: parallel size scanning, multi-select,
 trash or permanent deletion, move/copy/rename, permissions, pkexec
 elevation, dry-run mode, an inspector panel and JSON/CSV/Markdown reports.
 .
 It also includes duplicate, empty-folder and big-file finders, a Docker
 image/container/volume/cache manager, archive and checksum tools, a Trash
 manager, live folder watching and optional Matrix device sync, with a
 Zenity fallback for systems without a GTK interface.
EOF

mkdir -p "$SRC/dist"
OUT="$SRC/dist/${PKG}_${VERSION}_${ARCH}.deb"
if command -v dpkg-deb >/dev/null 2>&1; then
    dpkg-deb --build --root-owner-group "$ROOT" "$OUT"
else
    echo "dpkg-deb not found - using the pure-Python builder"
    python3 "$SRC/packaging/make_deb.py" "$ROOT" "$OUT"
fi
echo "Built: $OUT"

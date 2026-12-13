# Folder Clear 2.2.0

**Every package format, and a new face.**

## New rounded logo

The app icon is generated from the supplied artwork: a rounded black icon with
the white emblem, produced at 32, 48, 64, 128, 256 and 512 px plus an SVG
wrapper and a 1280x640 social preview. `tools/generate_icons.py` reproduces
everything (Pillow needed for development only).

## Packaging

- **AppImage** - `packaging/appimage/build-appimage.sh` builds a portable
  AppImage using the official `appimagetool` (downloaded on first build, run
  without FUSE if needed). The AppImage bundles Folder Clear's sources and uses
  the host's Python + GTK 3, which every Ubuntu/Debian desktop already has.
- **Flatpak / Flathub** - `packaging/flatpak/` contains the GNOME-runtime
  manifest, AppStream metainfo and launcher; `docs/FLATPAK.md` walks through
  local builds and the Flathub pull request. Submission needs your GitHub
  account and a real screenshot of the running app.
- **.deb** - the build script now falls back to a pure-Python builder when
  `dpkg-deb` is missing, installs every icon size, the AppStream metadata and
  the NOTICE file.

## Install

```bash
./install.sh && folder-clear

./packaging/build-deb.sh && sudo apt install ./dist/folder-clear_2.2.0_all.deb

./packaging/appimage/build-appimage.sh && ./dist/FolderClear-2.2.0-x86_64.AppImage
```

Requires Python 3.9+ and GTK 3 (`python3-gi`, `gir1.2-gtk-3.0`) for the graphical app.

Full changelog: [CHANGELOG.md](https://github.com/Ahmedbakr78/folder-clear/blob/main/CHANGELOG.md)

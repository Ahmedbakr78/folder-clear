# Repository metadata

Everything below is ready to paste into GitHub when you create the repository.

## Name

`folder-clear`

## About / description

> Full-system folder scanner and file controller for Linux - GTK 3, parallel size scanning, Trash/permanent delete, duplicates, Docker cleanup, archives, checksums, previews, live reload, light/dark themes and optional Matrix device sync. Zero pip dependencies.

Short version (About field, <= 350 chars):

> Scan and control every folder on Linux: parallel size scanning, multi-select, Trash or permanent delete, move/copy/rename, permissions, duplicates, archives, checksums, previews, live reload, light and dark themes, small-screen layout and optional Matrix device sync. GTK 3 + Zenity fallback, no pip dependencies.

## Topics (GitHub allows up to 20)

`linux` `gtk3` `python` `file-manager` `disk-usage` `system-tools` `pygobject`
`ubuntu` `debian` `desktop-app` `file-browser` `cleanup` `matrix` `sync`
`duplicate-finder` `archive-manager` `trash` `docker` `wayland` `x11`

## Tags / keywords

folder scanner, disk usage, file manager, delete files, trash, duplicates,
empty folders, big files, checksums, compress, extract, matrix sync, gtk3,
python, linux, ubuntu, debian, zenity, dark mode, light mode.

## Website

GitHub Pages from the `docs/` folder -> `https://ahmedbakr78.github.io/folder-clear/`

## Release

- Tag: `v2.2.0`
- Title: `Folder Clear 2.2.0 - AppImage, Flatpak, .deb and the new rounded logo`
- Notes: [release/RELEASE_NOTES_v2.2.0.md](../release/RELEASE_NOTES_v2.2.0.md)
- Assets: `dist/folder-clear-2.2.0.tar.gz`, `dist/folder-clear_2.2.0_all.deb`, `dist/FolderClear-2.2.0-x86_64.AppImage`

## Commands (run in this folder, with gh authenticated)

```bash
git init -b main
git add .
git commit -m "Folder Clear 2.0.0"

# create the public repository and push
gh repo create folder-clear --public --source=. --remote=origin --push

# description, homepage and topics
gh repo edit --description "Full-system folder scanner and file controller for Linux - GTK 3, parallel size scanning, Trash/permanent delete, duplicates, archives, checksums, previews, live reload, light/dark themes and optional Matrix device sync. Zero pip dependencies." \
  --homepage "https://ahmedbakr78.github.io/folder-clear/" \
  --add-topic linux --add-topic gtk3 --add-topic python --add-topic file-manager \
  --add-topic disk-usage --add-topic system-tools --add-topic pygobject \
  --add-topic ubuntu --add-topic debian --add-topic desktop-app \
  --add-topic file-browser --add-topic cleanup --add-topic matrix \
  --add-topic sync --add-topic duplicate-finder --add-topic archive-manager \
  --add-topic trash --add-topic docker --add-topic wayland --add-topic x11

# enable Pages from GitHub Actions (or do it in Settings -> Pages)
gh api repos/{owner}/{repo}/pages -X POST -f build_type=workflow

# release
gh release create v2.2.0 \
  dist/folder-clear-2.2.0.tar.gz \
  dist/folder-clear_2.2.0_all.deb \
  dist/FolderClear-2.2.0-x86_64.AppImage \
  --title "Folder Clear 2.2.0" \
  --notes-file release/RELEASE_NOTES_v2.2.0.md
```

## Suggested social preview

Upload `data/io.github.ahmedbakr78.FolderClear.svg` converted to PNG (1280x640)
in Settings -> General -> Social preview.

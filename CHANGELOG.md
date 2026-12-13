# Changelog

All notable changes to Folder Clear are documented here.
The format follows [Keep a Changelog](https://keepachangelog.com/).

## [2.3.0] - 2026-12-13

The power-tools release: seven new tools and a recursive permissions option,
all with CSV export.

### Added

- **Content Search** - find text inside files with case-sensitive matching,
  an extension filter and a per-file size cap. Binary and oversized files are
  skipped; matches show the file, line number and the matching line.
- **Junk Finder** - one pass finds broken symlinks, sockets, named pipes,
  device nodes and empty (0-byte) files. Empty files can be excluded.
- **Old Files** - files untouched for N days and above a minimum size,
  oldest first, with bulk trash.
- **Type Breakdown** - file count and total size per extension.
- **Biggest Folders** - every directory weighed in a single pass and ranked
  by total size.
- **Compare Folders** - compare the current tree with another one by size
  (fast), size + modification date, or content hash (deep).
- **Mounts** - every real mounted filesystem with size/used/free and an
  unmount action (direct `fusermount` for FUSE, `pkexec umount` otherwise).
- Every tool result can be exported to CSV.
- Permissions can now be applied **recursively** to everything inside a
  folder (`chmod -R` / `chown -R`).

### Changed

- The Tools menu groups the finders, the mount manager and the existing
  managers in one place, and the in-app feature catalog documents them all.

## [2.2.4] - 2026-12-13

### Fixed

- The "This folder is empty" overlay could reappear on top of a non-empty
  folder after the window was shown, because `show_all()` overrides an earlier
  `hide()`. It is now excluded from `show_all()` and its state is refreshed on
  show.
- A collapsed sidebar is re-applied on show, so a saved "hidden" state cannot
  come back as an empty strip.

### Added

- Clicking a stale FUSE mount ("Transport endpoint is not connected") now
  explains the problem and offers to **copy** the
  `sudo umount -l -- <path>` command or to **unmount it now** with
  administrator rights (`pkexec`). The sidebar refreshes afterwards.

## [2.2.3] - 2026-12-13

Full-app audit release.

### Fixed

- Pseudo-filesystem detection walks parent directories against a set instead
  of comparing every path with every mount - much faster on systems with many
  Docker/snap mounts.
- Network drives no longer risk freezing the sidebar while their free space is
  queried (`statvfs` can block on a dead NFS/CIFS server); they are labelled
  "network drive" instead.
- Keyboard shortcuts like `F5`, `F2`, `F9`, `Delete` or `Space` no longer fire
  from text fields (path bar, search, editor) where they would interrupt typing.
- The permissions dialog no longer runs `chown` when owner/group are unchanged,
  and changing only the owner preserves the existing group.
- Docker manager deletion now acts only on checked rows that are currently
  visible - filtering cannot leave a hidden checked item to be deleted.
- Copying items checks read *and* traverse permission for directories.
- Inspector item counts are cancelled when the selection changes, so selecting
  huge folders repeatedly no longer piles up threads.
- Emptying the Trash keeps the `.trashinfo` metadata when a payload could not
  be deleted, instead of orphaning the files.
- Zip archives now preserve empty directories.
- `folder-clear /path` opens a new window at that path instead of being
  swallowed by the already-running instance (`NON_UNIQUE`).
- Bulk rename defaults to `{name}{ext}` so it no longer strips extensions by
  default.
- AppImage and per-user installs ship the LICENSE/NOTICE files.

### Changed

- Sidebar mounts are listed once from the mount table; system/container
  internals stay filtered.

## [2.2.2] - 2026-12-13

### Fixed

- The sidebar no longer lists container/system internals as drives: Docker
  overlay mounts below `/var/lib/docker`, plus containerd, kubelet, snapd,
  `/run`, `/snap` and similar paths are filtered. A dedicated disk mounted
  exactly at `/var/lib/docker` still appears.
- Opening a folder you cannot read (for example a root-owned Docker overlay
  directory) now reports **Permission denied** with an explanation instead of
  the incorrect **Not a folder** error. `isdir()` returns false when a parent
  is not traversable, even though the path is a directory.
- System Information omits those internal mounts too.

## [2.2.1] - 2026-12-13

### Added

- The **sidebar is resizable**: drag the divider between the sidebar and the
  file list. Its width is saved and restored (180-1000 px), and collapsing it
  still works with `F9` / the header button.

### Fixed

- The **details inspector no longer stretches** across wide windows. It keeps
  a sensible width (default 340 px, minimum 280), can still be dragged, and its
  width is remembered per window size.
- Folder rows that are **still being scanned show `…`** instead of a
  misleading `0 B`, and the status bar shows the checked total with
  `scanning…` while sizes are pending.

## [2.2.0] - 2026-12-13

### Added

- **New rounded logo** generated from the supplied artwork:
  `data/icons/io.github.ahmedbakr78.FolderClear-{32..512}.png`, an SVG wrapper,
  a 1280x640 social preview and `tools/generate_icons.py` to reproduce them.
- **AppImage packaging** (`packaging/appimage/build-appimage.sh`): builds an
  AppDir, downloads the official `appimagetool` on first use, works without
  FUSE when building, and produces `dist/FolderClear-<version>-x86_64.AppImage`.
- **Flatpak packaging** (`packaging/flatpak/`): GNOME-runtime manifest,
  AppStream metainfo, sandbox launcher, plus a Flathub submission guide in
  `docs/FLATPAK.md`.
- **Pure-Python `.deb` builder** (`packaging/make_deb.py`) used automatically
  when `dpkg-deb` is not installed; the produced package is a valid ar archive
  with control/data members and md5sums.

### Changed

- `install.sh` and the `.deb` install the icon in every hicolor size.
- The `.deb` ships the AppStream metainfo and the NOTICE file.
- The website uses the new logo and documents the AppImage/Flatpak packages.
- Version 2.2.0; the AppImage and `.deb` are built as 2.2.0 artifacts.

## [2.1.1] - 2026-12-13

### Changed

- **License changed from MIT to the GNU Affero General Public License v3.0 or
  later (AGPL-3.0-or-later).** LICENSE now contains the official AGPL text,
  NOTICE the project copyright statement; the About dialog, README and website
  state AGPL-3.0.

## [2.1.0] - 2026-12-13

### Added

- **Docker manager** (`folder_clear_docker.py` + `DockerDialog`):
  - Images tab: repository/tag/size/created/ID, name filter, dangling-only
    filter, delete selected, prune dangling, prune all unused images.
  - Containers tab: name/image/state/status/ID, filter, stopped-only, stop,
    remove, prune every stopped container.
  - Volumes tab: name/driver/mountpoint, delete selected, prune unused - both
    guarded by a "permanently deletes data" checkbox.
  - Cache & Summary tab: `docker system df` plus prune build cache, networks
    and a full system prune.
  - Administrator mode through `pkexec` for root-only daemon sockets, a real
    command log with Docker's output, and an explicit "Docker not installed"
    state instead of invented data.
- `tests/test_docker.py`: size parsing, image/container/volume/summary parsing
  and permission detection (59 tests in total).

### Changed

- Version bumped to 2.1.0; installers, `.deb` builder and CI include the new
  module.
- Repository topics now include `docker`.

## [2.0.0] - 2026-12-13

### Added

- **Navigation**: back/forward history, persistent bookmarks with a manager,
  Navigate submenu, collapsible sidebar (`F9`), saved sidebar state.
- **Search**: contains / glob / regex modes, saved preference, inline errors
  for invalid patterns.
- **Live folder watching** with Linux inotify, debounced silent reload that
  preserves expansion, selection and checked items.
- **Scanning**: stop button for size scans, progressive child-size streaming,
  status-bar scan indicator.
- **Tools**: duplicate finder (size + SHA-256, hard-link aware), empty-folder
  finder with safe `rmdir` cleanup, big-file finder with adjustable minimum,
  freedesktop Trash manager (restore / empty / open), system information,
  checksum viewer, preview/editor (text and images), bulk rename with
  `{name}`/`{ext}`/`{n}` preview, compress to tar.gz/tar.xz/zip, safe extract,
  bookmark manager.
- **Matrix device sync** (`folder_clear_sync.py`): direct client-server API,
  long-poll sync, media upload/download with SHA-256 verification, activity
  events, token stored with mode 600, sync dialog. Optional and experimental.
- **Context menu** with the full toolbox.
- **Design**: rounded window frame, redesigned light and dark themes, 4 px
  overlay scrollbars, icon-driven toolbar, empty-state overlay, responsive
  layout for small screens (sidebar auto-collapse, inspector hide, icon-only
  buttons), animations disabled for silent reloads.
- **In-app feature catalog** (`Features & Shortcuts` dialog).
- **Docs**: long README, FEATURES, USAGE, ARCHITECTURE, SAFETY, SYNC, MOBILE,
  CONTRIBUTING, SECURITY, CODE_OF_CONDUCT, website, issue templates, CI and
  Pages workflows, release notes, repository metadata.

### Changed

- Window minimum size is 380 x 420 for small screens.
- Toolbar reduced to icon buttons; secondary actions live in the menu.
- Settings gained sidebar, live watch, bookmarks, search mode and sync fields.

### Fixed

- Shutdown race when a scan is submitted after the pool closed.
- Bulk-rename Apply button now actually applies.
- Editing is disabled for non-UTF-8 files (no silent corruption).
- Matrix token reveal icon logic.
- Atomic Matrix config writes.

## [1.0.0] - 2026-12-13

### Added

- GTK 3 full-system folder browser with lazy tree expansion.
- 4-worker background size scanner with progressive per-child updates,
  64-bit sizes and session caching.
- Recursive name search with reveal-in-tree.
- Checkbox multi-select and row multi-selection.
- Trash (`gio`) and permanent delete, move, copy, rename, new folder/file,
  permissions (mode/owner/group), properties, open, open terminal, copy path.
- `pkexec` elevation for system paths (single prompt per delete batch).
- Mandatory confirmation with per-item checkboxes, typed `DELETE` confirmation
  outside the home folder, and Trash as the safe default.
- Protected system/home roots, dry-run mode, and an action log.
- Light and dark themes, details inspector, sidebar disk usage, status bar.
- JSON, CSV and Markdown report export of the loaded tree.
- Zenity fallback UI for systems without GTK.
- Per-user installer, desktop entry, SVG icon and `.deb` build script.
- Headless unit test suite for the scanning/safety engine.

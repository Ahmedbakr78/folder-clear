# Changelog

All notable changes to Folder Clear are documented here.
The format follows [Keep a Changelog](https://keepachangelog.com/).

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

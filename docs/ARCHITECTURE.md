# Architecture

Folder Clear is a small, layered GTK 3 application with no GUI imports in its
engine.

```mermaid
flowchart TB
    subgraph Entry
        CLI[folder-clear.py<br/>argparse, Zenity fallback]
    end
    subgraph UI
        GUI[folder_clear_gui.py<br/>FolderClearWindow + dialogs]
    end
    subgraph Engine
        CORE[folder_clear_core.py<br/>scanning, safety, archive, trash, reports, settings]
    end
    subgraph Optional
        SYNC[folder_clear_sync.py<br/>Matrix HTTP + sync thread]
    end
    CLI -->|--zenity path| ZEN[Zenity checklists]
    CLI -->|GUI path| GUI
    GUI --> CORE
    GUI --> SYNC
    SYNC --> CORE
    CORE --> FS[(Filesystem)]
    SYNC --> HS[(Matrix homeserver)]
```

## Modules

| File | Contents |
| --- | --- |
| `folder-clear.py` | CLI parsing, dispatch, Zenity fallback |
| `folder_clear_gui.py` | All GTK code: window, models, dialogs, workers |
| `folder_clear_core.py` | Pure engine: mounts, listing, scanning, safety, archives, Trash, previews, inotify, reports, settings |
| `folder_clear_sync.py` | Matrix config, HTTP client, sync thread, file sharing |
| `folder_clear_docker.py` | Docker CLI runner and parsers for images, containers, volumes and summary |
| `tests/` | Headless unit tests for core and sync |

## UI object graph

```mermaid
flowchart TB
    W[FolderClearWindow] --> HB[HeaderBar]
    W --> TB[Toolbar: search + actions]
    W --> MAIN[Main HBox]
    W --> SB[Status bar]
    MAIN --> REV[Sidebar Revealer + ListBox places]
    MAIN --> RIGHT[Right VBox]
    RIGHT --> PANED[Gtk.Paned]
    PANED --> STACK[Gtk.Stack]
    PANED --> INSP[Inspector]
    STACK --> OVERLAY[Overlay: TreeView + empty state]
    STACK --> SEARCH[Search TreeView]
```

- **Main model**: `Gtk.TreeStore` with 10 columns (checked, name, path, kind,
  size int64, permissions, owner, group, modified, icon).
- **Search model**: `Gtk.ListStore` (icon, name, path, type, size, modified).
- Sorting is done when a folder is populated; the TreeView's own sort model is
  deliberately not used, so renderer paths always equal model paths.
- Row updates after a background scan use `Gtk.TreeRowReference`, which stays
  valid while rows move or are removed.

## Threading model

```mermaid
sequenceDiagram
    participant M as Main thread
    participant P as Size pool (4)
    participant W as Watch thread
    participant S as Matrix sync thread
    M->>P: submit scan(folder, generation, callbacks)
    P-->>M: GLib.idle_add(child size)...
    P-->>M: GLib.idle_add(final result)
    W-->>M: GLib.idle_add(reload request)
    S-->>M: GLib.idle_add(status / event)
    M->>M: update widgets only on the main thread
```

Rules:

1. GTK calls happen **only** on the main thread. Workers post through
   `GLib.idle_add`.
2. Each navigation creates a new `threading.Event` generation. Stale workers
   see their event set and drop their results; they cannot overwrite a newer
   view.
3. Long operations (delete, move, copy, compress, extract, hashing) run in
   daemon threads and stream into a modal log dialog.
4. Inotify watching runs in its own thread; a Matrix sync service runs in
   another. Both stop on window destroy.

## Size scanning

```mermaid
flowchart LR
    A[expand row] --> B[remove dummy child]
    B --> C[populate with os.scandir]
    C --> D[register TreeRowReference per dir]
    C --> E[queue scan]
    E --> F{cached?}
    F -- yes --> G[callback immediately]
    F -- no --> H[thread pool worker]
    H --> I[walk subtree, skip pseudo mounts]
    I --> J[stream direct child sizes]
    I --> K[cache total + children]
    J --> L[GLib.idle_add apply to rows]
    K --> L
```

Sizing is O(entries) per expanded folder, never follows symlinks, and prunes
virtual filesystems using mount data from `/proc/mounts`.

## Live reload state preservation

Before a silent reload the window records:

- every expanded row path
- the selected row paths
- the set of checked paths

After repopulating the folder it re-expands the same branches (loading them as
needed), re-selects rows and re-ticks checkboxes, so a background file change
does not disturb your work.

## Safety boundary

Path validation happens in the engine (`is_protected`, `path_needs_root`,
`owns_path`) and again in the UI before any action. Privileged operations are
individual `pkexec` invocations - the application itself never runs as root.
See [SAFETY.md](SAFETY.md).

## Matrix sync

`folder_clear_sync.MatrixClient` is a tiny Matrix client:

- `GET /_matrix/client/v3/account/whoami`
- `GET /_matrix/client/v3/sync` (long poll, room-filtered)
- `PUT /_matrix/client/v3/rooms/{room}/send/{type}/{txn}`
- media upload/download with v1/v3 endpoint fallbacks

`MatrixSyncService` is a thread that long-polls, de-duplicates events by ID,
saves the `since` token, downloads file events (skipping its own device), and
verifies SHA-256 before saving. The GUI wraps every callback in
`GLib.idle_add`.

## Settings and files

| Path | Purpose |
| --- | --- |
| `~/.config/folder-clear/settings.json` | UI preferences, bookmarks, last path |
| `~/.config/folder-clear/matrix.json` | Matrix credentials (mode 600) |
| `~/.config/folder-clear/actions.log` | Audit log |
| `~/.local/share/Trash/` | Freedesktop Trash (managed by the app) |
| `~/Downloads/FolderClearSync/` | Default Matrix download folder |

Settings writes are atomic (temp file + rename).

## Docker management

`folder_clear_docker.py` is a GUI-free wrapper around the real `docker` CLI:

- `DockerRunner` builds `docker ...` or `pkexec docker ...` commands and
  returns a `DockerResult` (ok, stdout, stderr, code). It never fabricates
  output.
- Parsers consume the JSON line output of `docker image ls`,
  `docker ps -a`, `docker volume ls` and `docker system df`
  (`--format '{{json .}}'`), plus `docker volume inspect` for mount points.
- Docker sizes are decimal units (`77.8MB`) and are converted to bytes by
  `parse_docker_size` for sorting and display.
- The dialog runs listings and mutations on worker threads, streams every
  command and its output into a log view, and refreshes the lists afterwards.
- Destructive prune/delete actions go through a confirmation dialog; volumes
  additionally require a "permanently deletes data" checkbox.
- When the daemon socket is root-only the dialog can run commands through
  `pkexec`; otherwise it explains the `docker` group fix.

No Docker daemon is required to run the tests - the parsers are tested with
recorded CLI output.

## Extending

- Engine features belong in `folder_clear_core.py` with tests in
  `tests/test_core.py`.
- UI code calls the engine; avoid putting filesystem logic in the GUI.
- Long work always goes through a worker + `GLib.idle_add`.
- Every destructive path must pass the confirmation flow.

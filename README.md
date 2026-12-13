# Folder Clear

<p align="center"><img src="data/icons/io.github.ahmedbakr78.FolderClear-128.png" width="120" alt="Folder Clear logo"></p>

**A full-system folder scanner and file controller for Linux.**

Folder Clear lets you walk the entire filesystem, see where the space went, and
act on anything you find: trash, delete, move, copy, rename, change permissions,
preview, hash, archive, extract - or share a file to another device through
Matrix. It is a GTK 3 desktop app with a Zenity fallback, no third-party Python
dependencies, and no invented data: every number, device and file comes from
your machine or your Matrix room.

It is an independent project in the spirit of
[linux-app-deleter](https://github.com/Ahmedbakr78/linux-app-deleter) - same
zero-pip GTK approach and safety-first attitude, but built for the whole
filesystem instead of only uninstalling applications.

---

## Contents

- [Why Folder Clear?](#why-folder-clear)
- [Feature catalog](#feature-catalog)
- [Install](#install)
- [Quick start](#quick-start)
- [Command line](#command-line)
- [Keyboard shortcuts](#keyboard-shortcuts)
- [Safety model](#safety-model)
- [How scanning works](#how-scanning-works)
- [Device sync over Matrix](#device-sync-over-matrix)
- [Small screens and mobile](#small-screens-and-mobile)
- [Architecture](#architecture)
- [Project layout](#project-layout)
- [Reports](#reports)
- [Testing](#testing)
- [Documentation](#documentation)
- [FAQ](#faq)
- [Topics](#topics)
- [License](#license)

---

## Why Folder Clear?

Most Linux cleanup tools only know one ecosystem, and most file managers hide
the interesting numbers. Folder Clear is built around three ideas:

1. **The whole filesystem is the workspace.** Start at `/`, a mounted drive,
   your home folder - anywhere - and expand lazily, so nothing loads that you
   did not ask for.
2. **Sizes must be honest and fast.** A four-worker background scanner computes
   real sizes, streams them into the tree as each folder finishes, caches the
   results, and can be stopped at any moment.
3. **Power needs brakes.** Anything destructive asks first: per-item
   confirmation, a typed `DELETE` outside your home, Trash by default, a
   dry-run mode, and a permanent audit log.

Typical uses:

- Find out what is eating your disk before deleting anything.
- Clean a project folder: duplicates, empty folder trees, huge files.
- Inspect or change permissions on files you struggled to reach.
- Recover something from Trash without opening a file manager.
- Preview, edit, hash, compress or extract a file in place.
- Send a file to another device in real time through Matrix.

---

## Feature catalog

### Browse and navigate

| Feature | Details |
| --- | --- |
| Lazy filesystem tree | Any folder can be expanded; only opened folders are read |
| Editable path bar | Type any absolute path, press Enter |
| Places sidebar | Home, File System, Downloads, /tmp and the usual system folders |
| Real drives | Every non-pseudo mount from `/proc/mounts`, with free space |
| Back / forward history | 100 locations, `Alt+Left` / `Alt+Right` |
| Bookmarks | Persistent, managed from the sidebar or a dedicated dialog |
| Collapsible sidebar | `F9`, rounded rows, draggable width, optional slide |
| Hidden files | Shown by default, toggled with `Ctrl+H` |
| Sorting | Name, size or modification date, folders first |

### Scan and inspect

| Feature | Details |
| --- | --- |
| Parallel size scanner | 4 worker threads, 64-bit counters, session cache |
| Progressive results | Each direct child's size appears as soon as it is computed |
| Stop button | Cancels the running scan generation without freezing the UI |
| Live folder watching | inotify watches the current folder and reloads silently |
| Details inspector | Type, size, item counts, permissions, owner, group, mount, symlink target |
| Properties dialog | Full `lstat` data: inode, links, device, atime/mtime/ctime |
| Disk usage | Free / total space for every mounted filesystem |
| Pseudo filesystems | `/proc`, `/sys`, `/dev` and friends are listed but never sized |

### Full file control

| Feature | Details |
| --- | --- |
| Multi-select | Checkboxes or rubber-band / Ctrl / Shift row selection |
| Trash or delete | `gio trash` by default when possible, permanent otherwise |
| Move / copy | To any destination, with conflict skipping |
| Rename | Single rename or bulk rename with `{name}` `{ext}` `{n}` and live preview |
| Create | New folder / new empty file |
| Permissions | Mode bits, owner and group, optionally applied recursively to a whole folder (pkexec when needed) |
| Preview / edit | Text editor with UTF-8 validation, image viewer |
| Checksums | SHA-256 and MD5, streamed, copyable |
| Compress | `.tar.gz`, `.tar.xz` or `.zip` |
| Extract | Safe extraction of tar/zip (no path traversal, no device nodes) |
| Open | Default app via `xdg-open`, or a terminal in the current folder |
| Copy path | One or many paths to the clipboard |
| Context menu | Right-click any row for the whole toolbox |

### Power tools

| Tool | What it does |
| --- | --- |
| Content search | Finds text inside files: case-sensitive option, extension filter, per-file size cap, line numbers |
| Duplicate finder | Groups by size, hashes candidates, ignores hard links, shows reclaimable space |
| Empty-folder finder | Finds empty trees (parents included) and removes them deepest-first with `rmdir` |
| Big-file finder | Adjustable minimum size, up to 300 largest files, reveal or trash |
| Biggest-folders ranking | Weighs every directory in one pass and ranks the heaviest |
| Type breakdown | Per-extension file counts and total size, largest first |
| Old-file finder | Age and minimum-size filters, oldest first, trash in bulk |
| Junk finder | Broken symlinks, sockets, named pipes, device nodes and 0-byte files |
| Folder comparison | Compare two trees by size, size + date, or content hash |
| Mount manager | Every real mount with usage; unmounts FUSE directly and system mounts via `pkexec` |
| Trash manager | Lists the freedesktop Trash, restores items (renaming conflicts), empties it |
| Docker manager | Images, containers, volumes, build cache: filter, delete, prune, pkexec mode, command log |
| Checksum viewer | Background hashing with a stop button |
| System information | Account, groups, home, shell, host, distro, kernel, architecture, uptime, mounts |
| Bookmark manager | Add the current folder, remove entries |
| Report export | JSON, CSV or Markdown of every loaded row |
| Device sync | Real Matrix client-server transport for files and activity (optional, experimental) |

### Interface

| Feature | Details |
| --- | --- |
| Light and dark themes | Instant switch, remembered between runs |
| Rounded design | Rounded window frame, header bar, cards and pills |
| Thin scrollbars | 4 px overlay scrollbars that stay out of the way |
| Icon-driven toolbar | Every action has an icon and a tooltip |
| Responsive | Sidebar auto-collapses under 820 px, buttons shed labels under 600 px |
| Silent reloads | Animations disabled; live refreshes keep expansion, selection and ticks |
| Zenity fallback | A minimal checklist UI for systems without GTK |

---

## Install

### Requirements

| Component | Needed for | Ubuntu / Debian install |
| --- | --- | --- |
| Python 3.9+ | everything | preinstalled |
| PyGObject + GTK 3 | the graphical window | `sudo apt install python3-gi gir1.2-gtk-3.0` |
| `pkexec` | changing system files | `sudo apt install pkexec` |
| `gio` | moving items to Trash | part of `libglib2.0-bin` |
| `zenity` | the `--zenity` fallback | `sudo apt install zenity` |

No `pip install` is required.

### Run from the source folder

```bash
cd Linux_Folder_clear
./folder-clear.sh
```

### Per-user install (no sudo)

```bash
./install.sh
folder-clear
```

Installs the launcher, app files, icon and desktop entry into `~/.local`.
Remove with `./install.sh --uninstall`.

### Native `.deb`

```bash
./packaging/build-deb.sh
sudo apt install ./dist/folder-clear_*_all.deb
folder-clear
```

The builder uses `dpkg-deb` when available and otherwise a built-in pure-Python
Debian package writer, so it also works on minimal systems.

### AppImage

```bash
./packaging/appimage/build-appimage.sh
./dist/FolderClear-*-x86_64.AppImage
```

The AppImage bundles Folder Clear's sources and uses your system's Python and
GTK 3. The official `appimagetool` is downloaded on the first build. On systems
without FUSE, run it with `APPIMAGE_EXTRACT_AND_RUN=1`.

### Flatpak (Flathub-ready draft)

```bash
flatpak-builder --user --install --force-clean build-dir \
    packaging/flatpak/io.github.ahmedbakr78.FolderClear.yml
flatpak run io.github.ahmedbakr78.FolderClear
```

Manifest, AppStream metadata and a full Flathub submission guide live in
[packaging/flatpak](packaging/flatpak) and [docs/FLATPAK.md](docs/FLATPAK.md).

---

## Quick start

1. Open the app. It starts where you left off (the first run starts at `/`).
2. Use the sidebar or the path bar to go anywhere. Expand folders to scan them.
3. Tick checkboxes (or select rows) for the items you want.
4. Use the toolbar, the right-click menu, or the inspector buttons.
5. Destructive actions show a confirmation; long ones stream a log window.
6. Open **Menu -> Features & Shortcuts** for the full in-app documentation.

Every action is logged to `~/.config/folder-clear/actions.log`. Settings live in
`~/.config/folder-clear/settings.json`.

---

## Command line

| Option | Meaning |
| --- | --- |
| `path` | Folder to open (default: last used folder, or `/`) |
| `--light` / `--dark` | Force a theme for this run |
| `--dry-run` | Simulate every action |
| `--zenity` | Use the Zenity fallback (works without GTK) |
| `--version` | Print the version |
| `-h`, `--help` | Usage summary |

Examples:

```bash
./folder-clear.sh /var/log --dark
./folder-clear.sh --dry-run ~/Downloads
./folder-clear.sh --zenity /home
```

---

## Keyboard shortcuts

| Shortcut | Action |
| --- | --- |
| `Ctrl+F` | Focus search |
| `Ctrl+L` | Focus the path bar |
| `Ctrl+A` | Select every loaded item |
| `Space` | Toggle ticks on the selected rows |
| `Delete` | Trash the checked / selected items |
| `F2` | Rename one item |
| `F3` | Preview / edit the selected file |
| `F4` | Open a terminal here |
| `F5` | Rescan (clears the size cache) |
| `F9` | Show / hide the sidebar |
| `Ctrl+D` | Bookmark this folder |
| `Ctrl+H` | Show / hide hidden files |
| `Ctrl+Shift+N` | New folder |
| `Alt+Left` / `Alt+Right` | Back / forward |
| `Alt+Up` | Parent folder |
| `Esc` | Stop the search / clear it |

---

## Safety model

```mermaid
flowchart TD
    A[User selects items] --> B{Path is a protected root?}
    B -- yes --> C[Refuse: /, /usr, /etc, /home, ~, ~/.ssh ...]
    B -- no --> D[Confirmation dialog with per-item checkboxes]
    D -- cancel --> E[Nothing happens]
    D -- confirm --> F{Outside home folder?}
    F -- yes --> G[Require typing DELETE]
    F -- no --> H[Trash by default when possible]
    G --> H
    H --> I{Needs root?}
    I -- no --> J[User-space worker]
    I -- yes --> K[One pkexec prompt per batch]
    J --> L[Audit log]
    K --> L
```

- **Protected roots** can never be deleted as a whole: `/`, `/usr`, `/etc`,
  `/home`, `/boot`, `/var`, your home directory itself, and sensitive folders
  such as `~/.ssh`, `~/.config`, `~/Documents`. Their *contents* remain
  manageable.
- **Mandatory confirmation** lists every path with an individual checkbox and
  a size estimate. Cancel is the default button.
- **Typed confirmation** outside `$HOME`: the Delete button stays disabled
  until you type `DELETE`.
- **Trash by default** when `gio` is available and everything is in your home.
- **Least privilege:** user files are handled as your user; only system paths
  go through `pkexec`.
- **Dry run** logs the exact commands that would run.
- **Audit log** in `~/.config/folder-clear/actions.log`.
- **No symlink traversal** while sizing or deleting.

---

## How scanning works

```mermaid
flowchart LR
    N[Navigate to folder] --> P[Populate rows with os.scandir]
    P --> Q[Queue background scan]
    Q --> W1[Worker 1]
    Q --> W2[Worker 2]
    Q --> W3[Worker 3]
    Q --> W4[Worker 4]
    W1 & W2 & W3 & W4 --> S[Size of every direct child]
    S --> U[Update tree rows via TreeRowReference]
    U --> Cache[(Session cache)]
    Cache --> P
```

- Expanding a folder lists it synchronously (one directory read) and queues a
  size scan.
- One scan returns the total size **and** every direct child's size, so a whole
  level fills at once; children are streamed as they finish.
- Results are cached per session; already-known children render instantly.
- Pseudo filesystems from `/proc/mounts` are pruned while sizing.
- Sizes are apparent sizes (`st_size`, directory metadata included), like a
  cleanup tool should report. Hard links are counted per path, except in the
  duplicate finder, which de-duplicates them by inode.
- Live watching uses Linux inotify on the current folder; a 450 ms debounce
  coalesces bursts, and the silent reload preserves expansion, selection and
  checkboxes.

---

## Device sync over Matrix

Folder Clear can share files and activity between devices through the
[Matrix](https://matrix.org) client-server API - implemented directly with
`urllib`, no extra packages.

```mermaid
sequenceDiagram
    participant A as Device A
    participant H as Homeserver
    participant B as Device B
    A->>H: upload file (media API)
    A->>H: send com.folderclear.file event
    H-->>B: /sync long-poll delivers event
    B->>H: download media
    B->>B: verify SHA-256, save
```

Setup:

1. Create a Matrix account and an **unencrypted private room**; join the same
   room from every device.
2. Get an access token (e.g. Element: Settings -> Help & About -> Access token).
3. In Folder Clear: **Menu -> Tools -> Device Sync**, enter the homeserver,
   token and room (`!id:server` or `#alias:server`), then **Connect**.
4. Select files in the main window and press **Send Selected Files**, or share
   the current folder's activity.

Honest limits:

- **No end-to-end encryption.** Use an unencrypted private room. E2EE needs a
  crypto stack this app does not include.
- **Speed is bounded by your homeserver and network.** The interface updates
  the instant an event arrives, but no app can beat the network - deliveries are
  real-time, not literally faster than light.
- **Media size limits** apply (often 50 MB per file on public servers).
- Folders are sent as a `.tar.gz` archive; send files individually if you want
  them directly usable on the other side.
- The access token is stored in `~/.config/folder-clear/matrix.json` with mode
  `600`. The sync dialog is experimental until you have tested it with your
  server - there is no simulated peer anywhere in the app.

See [docs/SYNC.md](docs/SYNC.md) for details.

---

## Small screens and mobile

Folder Clear adapts to narrow screens:

- Under 820 px the sidebar collapses; under 600 px the inspector hides, header
  extras disappear, labels collapse to icons, and the path bar shrinks.
- The minimum window size is 380 x 420, touch-friendly rows, and every action
  remains reachable from the menu.

It is a GTK 3 application, so it runs on Linux desktops, tablets and Linux
phones in a GTK-friendly environment. It **does not run on Android or iOS** -
those need a separate app. If you want a real Android/iOS client, that is a new
project (a web or Flutter front-end talking to a sync backend), not something a
GTK desktop app can become. See [docs/MOBILE.md](docs/MOBILE.md).

---

## Architecture

```mermaid
flowchart LR
    E[folder-clear.py<br/>CLI + Zenity] --> G[folder_clear_gui.py<br/>GTK 3]
    G --> C[folder_clear_core.py<br/>engine]
    G --> M[folder_clear_sync.py<br/>Matrix]
    M --> C
    C --> FS[(Filesystem)]
    M --> HS[(Homeserver)]
```

| Module | Responsibility |
| --- | --- |
| `folder-clear.py` | Argument parsing, Zenity fallback, launching GTK |
| `folder_clear_gui.py` | Window, trees, dialogs, background workers |
| `folder_clear_core.py` | Scanning, safety, archives, Trash, reports, settings |
| `folder_clear_sync.py` | Matrix HTTP client, sync service, file sharing |

The engine has no GUI imports, which is why it can be tested headlessly and
shared by the GTK and Zenity interfaces. See
[docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

---

## Project layout

```
folder-clear.py            entry point: CLI + Zenity fallback
folder-clear.sh            launcher for the source folder
folder_clear_gui.py        GTK 3 window and dialogs
folder_clear_core.py       engine (no GUI imports)
folder_clear_sync.py       optional Matrix sync
folder_clear_docker.py     Docker images / containers / volumes / cache manager
install.sh                 per-user installer / uninstaller
data/                      desktop entry, SVG and PNG icons, source artwork
docs/                      architecture, features, safety, sync, mobile, flatpak, website
packaging/                 .deb builder (+ pure-Python fallback), AppImage, Flatpak
tools/                     icon generator (development only)
tests/                     headless unit tests
```

---

## Reports

**Menu -> Export Report** writes the currently loaded tree:

- **JSON**: metadata plus one object per entry (`path`, `name`, `type`,
  `size_bytes`, `size_human`, `permissions`, `owner`, `group`, `modified`).
- **CSV**: the same fields as spreadsheet columns.
- **Markdown**: a readable table for issues or audits.

Nothing is uploaded anywhere; the file is written where you choose.

---

## Testing

```bash
python3 -m unittest discover -s tests -v
```

The suite covers size formatting, protected paths, listings, recursive scans
(symlinks, pseudo mounts, cancellation, progressive callbacks), search modes,
the threaded scanner cache, mount parsing, report generation, settings, the v2
toolbox (duplicates, archives, safe extraction, Trash restore, previews, inotify)
and the Matrix pure helpers/config. The GTK layer is exercised with a stub in
development and must be visually checked on a real desktop.

---

## Documentation

- [docs/FEATURES.md](docs/FEATURES.md) - every feature in detail
- [docs/USAGE.md](docs/USAGE.md) - workflows and tips
- [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) - code and data flow
- [docs/SAFETY.md](docs/SAFETY.md) - the safety model
- [docs/SYNC.md](docs/SYNC.md) - Matrix setup and limits
- [docs/MOBILE.md](docs/MOBILE.md) - small screens, Linux phones, Android/iOS
- [docs/FLATPAK.md](docs/FLATPAK.md) - Flatpak build and Flathub submission
- [docs/index.html](docs/index.html) - the project website
- [CHANGELOG.md](CHANGELOG.md) - version history
- [CONTRIBUTING.md](CONTRIBUTING.md) - development setup
- [SECURITY.md](SECURITY.md) - reporting vulnerabilities
- [repo-meta.md](repo-meta.md) - description, topics and release text for GitHub

---

## FAQ

**Does it really scan the whole system?**
Yes - start at `/` and expand; everything is scanned lazily, so it stays usable
on multi-TB systems. Pseudo filesystems are never recursed into.

**Can it delete system files?**
It can modify system paths when you explicitly confirm and authenticate with
`pkexec`, but whole critical roots are refused (`/`, `/usr`, `/etc`, ...). The
guard is intentionally about catastrophic mistakes, not a sandbox.

**Does it need root?**
No. It runs as your user. Individual privileged operations raise one `pkexec`
prompt.

**Is the Matrix sync private?**
The transport is private to your room and account, but it is **not**
end-to-end encrypted. Use an unencrypted private room, or wait for an E2EE
implementation.

**Why do some folder sizes show "…"?**
The scan for that folder is still running - the row updates as soon as it finishes. A stop button appears in the status bar while scans are in flight. A folder can also stay empty-looking if it is a pseudo filesystem or unreadable by your user; `0 B` means a folder was really scanned and is empty.

**Why does it show apparent size instead of disk usage?**
Apparent size is stable across filesystems and is what most cleanup decisions
are based on. Sparse files may therefore look bigger than they are on disk.

---

## Topics

`linux` `gtk3` `python` `file-manager` `disk-usage` `system-tools` `pygobject`
`ubuntu` `debian` `desktop-app` `file-browser` `cleanup` `matrix` `sync`
`duplicate-finder` `archive-manager` `trash` `docker` `wayland` `x11`

---

## License

GNU Affero General Public License v3.0 or later (AGPL-3.0-or-later) - see
[LICENSE](LICENSE) and the copyright notice in [NOTICE](NOTICE).

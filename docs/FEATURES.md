# Features in detail

Every feature below is real and implemented in this repository. There are no
demo entries, placeholder devices or invented numbers anywhere in the app.

## Browsing and navigation

### Lazy filesystem tree
The main view shows one folder at a time. Expanding a folder reads only that
folder (`os.scandir`), appends its entries and queues a background size scan.
Millions of files can exist below a row without slowing the window down.

### Path bar
The header contains an editable path field. Type `/var/log` (or a relative
path, or `~/Downloads`), press Enter, and the view jumps there. The secondary
icon does the same.

### Sidebar places and drives
- Home, File System, Downloads, Temporary and the common system folders.
- Every real mount point found in `/proc/mounts` (internal disks, USB sticks,
  network shares), each with free/total space from `statvfs`.
- A BOOKMARKS section when you have saved folders.
- The sidebar collapses with `F9` and is resizable: drag the divider, the
  width is remembered.

### History
Every location you visit is pushed onto a 100-entry history. Back and forward
buttons in the header (and `Alt+Left` / `Alt+Right`) move through it. Reloads
and live updates do not pollute the history.

### Bookmarks
`Ctrl+D` (or Menu -> Navigate -> Bookmark This Folder) toggles the current
folder. The bookmark manager adds/removes entries and the sidebar shows them.

### Hidden files, sorting
`Ctrl+H` toggles dot-files (shown by default, because this is a system tool).
Sort by name, size or modification time, folders first.

## Scanning and inspection

### Size scanner
- A `SizeScanner` wraps a 4-thread pool around `scan_path`.
- One scan of a folder returns its total and every direct child's size.
- Child sizes are streamed to the UI as soon as each child finishes, so a huge
  folder fills progressively instead of freezing.
- Results are cached per session; expansion of a previously scanned branch is
  instant.
- Sizes are 64-bit (`GObject.TYPE_INT64`) - no 2 GiB overflow.
- Cancellation is cooperative: navigating or pressing the stop button sets an
  event checked on every directory entry.
- Pseudo mounts (`/proc`, `/sys`, `/dev`, cgroups...) are pruned.

### Stop button
A small stop icon appears in the status bar while scans are pending. Pressing
it cancels the current generation without leaving the page.

### Live folder watching
When enabled (Menu -> "Live Reload"), an inotify watch is placed on the current
folder. A burst of events is debounced (450 ms) and the folder reloads
silently: expanded branches, the selection and checked items are restored, no
animation is played. The watch is restarted on navigation and stopped when the
window closes.

### Inspector
Right-hand panel for the selected row:
- name, full path, icon
- type, size, item counts (files/dirs, computed in the background)
- permissions (symbolic and octal), owner, group, modified time
- mount point and symlink target
- buttons: Open, Terminal, Copy Path, Permissions, Trash, Delete

### Properties
Complete `lstat` view: path, type, apparent size, mode, uid/gid names and
numbers, timestamps, inode, hard links, device, mount point, symlink target.

### Disk usage
Each sidebar entry shows the filesystem's free and total space; the status bar
repeats it for the current location.

## File control

### Selection
Tick the checkbox column or select rows (Ctrl/Shift, rubber band). When any
checkbox is ticked, bulk actions use the ticks; otherwise they use the selected
rows. "Select All" ticks every loaded row, "Clear" resets both.

### Delete
- **Trash** uses `gio trash` when available and the item is inside home.
- **Delete** removes permanently (`rmtree` for directories, `unlink` otherwise).
- Anything whose parent is not writable is batched into a single `pkexec rm`
  call.
- Confirmation lists each item with a checkbox and size estimate.
- Outside `$HOME` you must type `DELETE`.
- `Dry Run` logs the commands instead of running them.

### Move, copy
Choose a destination folder; conflicting names are skipped, never overwritten.
Large operations run in a worker thread with a streaming log. Privileged
transfers use one `pkexec cp -a` / `mv`.

### Rename and bulk rename
- Single rename (F2) works in place, with elevation if needed.
- Bulk rename supports `{name}`, `{ext}` and `{n}` tokens, with automatic
  zero-padding, a live preview, duplicate/conflict detection and a disabled
  Apply button until the plan is valid.

### Create
New folder / new empty file in the current directory (via pkexec when the
directory is root-owned).

### Permissions
A dialog with the familiar 3x3 read/write/execute matrix for owner/group/other,
an octal field kept in sync, and owner/group entries. `chmod` is done directly
when you own the file, otherwise through `pkexec`; `chown` always uses
`pkexec`. Symlinks are refused.

### Preview and edit
- Images under 30 MB are shown scaled.
- Text files are shown in a monospace editor.
- Editing is enabled only when the file is writable, not a symlink, not
  truncated, and valid UTF-8 (so saving can never corrupt binary data).
- A truncated (>128 KiB) preview is read-only.

### Checksums
SHA-256 and MD5 for any selected files, computed in the background with a
stop button. Results are copyable.

### Compress and extract
- Compress to `.tar.gz`, `.tar.xz` or `.zip`; a folder inside itself is
  refused.
- Extraction supports tar and zip, rejects path traversal (`../`), absolute
  member names and device nodes, and never writes outside the chosen folder.

### Open, terminal, copy path
`xdg-open` for the default app; a terminal is detected from a list of common
emulators (`ptyxis`, `kgx`, `gnome-terminal`, `konsole`, `xfce4-terminal`,
`alacritty`, `kitty`, `x-terminal-emulator`); paths go to the clipboard.

### Context menu
Right-click a row for Open, Terminal, Preview/Edit, Checksum, Compress, Extract,
Rename, Bulk Rename, Permissions, Properties, Copy Path, Move, Copy, Trash,
Delete - with icons and correct sensitivity.

## Power tools

### Duplicate finder
Groups regular files by exact size, hashes only candidates (SHA-256), skips
hard links by inode, and shows each group with every copy. All copies except
the first are ticked by default ("Check All But First" restores that). Trash
Checked hands the list to the normal confirmation flow.

### Empty-folder finder
Walks the tree, marks directories that have no files and whose subdirectories
are all empty too, and deletes them deepest-first with `rmdir` (which can never
remove a non-empty folder). Rescans after deletion.

### Docker manager
A dedicated window with four tabs fed by the real `docker` CLI:

- **Images** - repository/tag/size/created/ID, search filter, "dangling only",
  delete ticked images, prune dangling images, prune all unused images.
- **Containers** - name/image/state/status/ID, search, "stopped only", stop or
  remove selected containers, prune every stopped container.
- **Volumes** - name/driver/mountpoint, delete selected or prune unused
  volumes. Both require the "I understand this permanently deletes data"
  checkbox.
- **Cache & Summary** - `docker system df` table plus prune buttons for build
  cache, stopped containers, dangling images, unused networks and a full
  system prune.

Every command is shown in a log with its real output. If the Docker socket is
root-only, an administrator toggle runs commands through `pkexec`. If Docker
is not installed, the dialog says so - it never shows invented containers or
images. There is no fake daemon anywhere.

### Big-file finder
Adjustable minimum size (MB), up to 300 results, reveal in the tree or trash
selected files.

### Trash manager
Reads the standard freedesktop Trash (`~/.local/share/Trash/info/*.trashinfo`),
lists name, original location and deletion date, restores items (renaming on
conflict), empties the Trash, or opens it in the file manager.

### System information
Account (user, uid, groups, home, shell), machine (host, distro, kernel,
architecture, Python, uptime) and every mounted filesystem's size/used/free.
Copyable to the clipboard.

### Bookmark manager
Adds the current folder, lists bookmarks, removes them.

### Reports
JSON, CSV or Markdown export of the loaded tree, plus metadata (app version,
timestamp, host, root).

## Interface and design

- **Light and dark themes** switch instantly and are persisted.
- **Rounded** window frame, header bar, menus, entries, buttons and pills.
- **Thin overlay scrollbars** (4 px) instead of chunky ones.
- **Icons with tooltips** on every toolbar action; icons in menus and the
  context menu.
- **Responsive layout**: the sidebar auto-collapses below 820 px, the inspector
  hides below 600 px, secondary header/toolbar buttons disappear, labels become
  icons, and the path bar shrinks. Minimum window: 380 x 420.
- **Silent reloads**: GTK animations are disabled, stack transitions are
  instant, and live refreshes restore state instead of flickering.
- **Zenity fallback** for minimal systems (`--zenity`), including folder
  navigation, multi-select, trash/permanent choice and dry-run text output.

## Distribution and packaging

- Per-user installer (`install.sh`, no sudo).
- Native `.deb` with desktop entry, AppStream metadata, every icon size and license files.
- AppImage built with the official appimagetool.
- Flatpak manifest and Flathub submission documentation.
- Icon set generated reproducibly by `tools/generate_icons.py`.

## Device sync (Matrix)

Real Matrix client-server API transport (see the README and SYNC.md):
long-poll `/sync`, media upload/download with SHA-256 verification, custom
`com.folderclear.file` and `com.folderclear.activity` events, token stored with
mode 600, no E2EE. It requires your own homeserver, account and room - the app
never simulates a peer.

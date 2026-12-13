# Usage guide

## Starting

```bash
./folder-clear.sh                 # GUI, resumes the last folder
./folder-clear.sh /var/log        # GUI at a specific folder
./folder-clear.sh --dry-run ~     # preview every action
./folder-clear.sh --zenity /home  # no-GTK fallback
```

The first run opens `/`. Your last location, theme, sidebar/inspector state,
search mode and bookmarks are remembered in
`~/.config/folder-clear/settings.json`.

## Finding your way

- **Sidebar**: click a place or a drive, drag its edge to resize it.
- **Path bar**: type any path and press Enter.
- **Up / Home / Back / Forward** in the header (or `Alt+Up`, `Alt+Left`,
  `Alt+Right`).
- **Bookmarks**: `Ctrl+D` to save the current folder.
- **Search**: type in the search field. Choose the mode next to it:
  - `contains` - substring, case-insensitive
  - `glob` - `*.png`, `config*`, `[abc]*`
  - `regex` - Python regular expressions, case-insensitive
  Double-click a result to reveal it in the tree.

## Scanning sizes

Expand a folder and its size appears in the status bar and per child row as the
workers finish. The status bar shows the current folder's total, the number of
entries, checked totals and free disk space.

- Scans continue in the background while you browse.
- A stop icon appears in the status bar while scans are pending.
- `F5` clears the size cache and rescans.
- Very large folders (millions of files) simply take longer; the UI stays
  responsive because the work happens on worker threads.

## Working with items

1. Tick checkboxes, or select rows with the mouse/keyboard.
2. Use one of:
   - toolbar: Trash, Delete
   - right-click menu: everything
   - inspector buttons on the right
   - menu bar: rename, move, copy, permissions, preview, checksum, compress...
3. Destructive actions show a confirmation dialog:
   - uncheck anything you changed your mind about
   - pick Trash or permanent deletion
   - outside your home folder, type `DELETE` to enable the button
4. Long operations open a log window with their progress. Close it when done.

### Ticks vs. selection

- If at least one checkbox is ticked, bulk actions use the ticked items.
- Otherwise they use the selected rows.
- "Clear" resets both.

### Editing a text file

Select a file and press `F3`. Small, writable, valid UTF-8 text files can be
edited and saved. Big files are shown truncated and read-only. Images open as a
preview.

### Compressing and extracting

- Select anything -> right-click -> Compress... -> choose name and format.
- Select an archive -> right-click -> Extract Here... -> choose destination.
- Extraction is restricted to the destination folder; malicious archive
  members are refused.

### Duplicates

Menu -> Tools -> Duplicate Finder. It scans the current folder (recursively),
hashes only same-size candidates and lists each group. By default all copies
but the first are ticked; adjust, then Trash Checked.

### Docker images and caches

Menu -> Tools -> Docker Images & Caches. Requires Docker Engine.

- **Images** tab: filter by name, show dangling only, tick images and press
  Delete Selected, or use Prune Dangling / Prune Unused Images.
- **Containers** tab: stop or remove selected containers, or prune everything
  stopped.
- **Volumes** tab: deleting or pruning volumes needs the extra confirmation
  checkbox - volume data is not recoverable.
- **Cache & Summary** tab: see `docker system df` and prune the build cache,
  networks or run a system prune.
- If listings fail with "permission denied", enable the administrator toggle
  (commands run through pkexec) or add yourself to the docker group:
  `sudo usermod -aG docker $USER`, then log out and in.
- Every command and its output appears in the log at the bottom.

### Empty folders

Menu -> Tools -> Empty Folders. The scan can be stopped. Delete All removes the
listed folders deepest-first with `rmdir` - files are never touched. Then it
rescans.

### Big files

Menu -> Tools -> Big Files. Set the minimum size in MB, scan, then reveal or
trash selected files.

### Trash

Menu -> Tools -> Trash Manager. Restore selected entries (conflicts are
renamed, never overwritten), empty the Trash, or open it in the file manager.

### System information

Menu -> Tools -> System Information shows your account, groups, shell, host,
distro, kernel, architecture, uptime and every mounted filesystem. "Copy
Information" puts it on the clipboard.

## Live reload

Menu -> "Live Reload (watch folder)" starts watching the current folder. When
files change on disk the view reloads silently after a short debounce,
preserving expansion, selection and ticks. It is off by default; it stops when
you close the app.

## Dry run

The header toggle (also in the menu) turns every operation into a logged
simulation. The progress window prints the exact commands that would have run.
Nothing is written except the audit log entry.

## Themes

The moon/sun button switches light and dark instantly. The choice is saved.

## Keyboard-only workflow

`Ctrl+L` (path) -> type -> Enter -> arrows to a row -> `Space` (tick) -> `F3`
(preview), `F2` (rename), `Delete` (trash) or the context menu via
`Shift+F10` (GTK's standard context-menu key) -> confirmation.

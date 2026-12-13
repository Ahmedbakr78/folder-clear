# Safety model

Folder Clear is a system tool: it can delete, move and re-permission real files,
including system files. It is not a sandbox. These layers reduce the chance of
catastrophic mistakes while keeping the power you asked for.

## 1. Protected roots

`is_protected()` refuses to delete these as a whole:

- Top-level system directories: `/`, `/bin`, `/boot`, `/dev`, `/etc`, `/home`,
  `/lib*`, `/media`, `/mnt`, `/opt`, `/proc`, `/root`, `/run`, `/sbin`, `/srv`,
  `/sys`, `/tmp`, `/usr`, `/var`, `/snap`, `/lost+found`, `/nix`.
- Your home directory itself.
- Sensitive home folders: `Desktop`, `Documents`, `Downloads`, `Music`,
  `Pictures`, `Videos`, `Public`, `Templates`, `.config`, `.local`,
  `.local/share`, `.local/state`, `.cache`, `.ssh`, `.gnupg`, `.pki`, `.var`,
  `.var/app`, `snap`, `AppImages`, `Applications`, keyrings, applications,
  Trash, dconf, GTK config, PulseAudio, systemd user units and Folder Clear's
  own configuration.

The **contents** of those folders remain fully manageable. The guard stops
`rm -rf /usr`, not `rm -rf /usr/share/doc/old-package`.

## 2. Mandatory confirmation

Every destructive action opens a modal dialog that:

- lists each target with an individual checkbox (uncheck to skip),
- shows the known size per item and in total,
- offers **Move to Trash** (recoverable) or **Delete permanently**,
- defaults to **Cancel**,
- is red-flagged when targets are outside your home folder.

## 3. Typed confirmation

If at least one target is outside `$HOME`, the Delete button stays disabled
until the word `DELETE` is typed exactly. This forces you to read the list.

## 4. Trash first

When `gio` is available and every target is inside your home, Trash is the
default choice. Items can be restored from the app's Trash Manager or any file
manager.

## 5. Least privilege

- The app runs as your user. It never relaunches itself as root.
- Deletions in root-owned locations are batched into a single
  `pkexec rm -rf -- ...` call, which shows the polkit password dialog.
- `chmod` is direct when you own the file; otherwise `pkexec chmod`.
  `chown` always uses `pkexec`.
- Archive extraction is performed as your user into the destination you chose.

## 6. Symlinks

Sizing and deletion use `lstat` and never follow symlinked roots. Deleting a
symlink removes the link, not its target. The duplicate finder skips hard-link
copies by inode.

## 7. Dry run and audit log

- The Dry Run toggle simulates every operation and prints the exact commands in
  the progress window.
- Real actions append to `~/.config/folder-clear/actions.log`
  (`timestamp  action: details`).

## 8. Archive safety

Extraction rejects members that would escape the destination (path traversal),
absolute paths and special files (device nodes, FIFOs). It extracts files and
directories only.

## What is *not* protected

- Individual system files (e.g. `/etc/passwd`) can be modified or deleted when
  you confirm and authenticate. That is intentional "full control".
- Running processes are not stopped before deletion; deleting files of a
  running program is allowed.
- The Trash manager operates on your home Trash; trashes on other mounts are
  not listed.
- No undo exists for permanent deletion (that is what Trash and Dry Run are
  for).

## Reporting a security problem

See [SECURITY.md](../SECURITY.md). Please do not open a public issue for a
vulnerability that could destroy data without consent.

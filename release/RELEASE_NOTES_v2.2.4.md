# Folder Clear 2.2.4

**Overlay and stale-mount fixes from desktop screenshots.**

- The "This folder is empty" overlay no longer reappears over a non-empty
  folder after the window is shown.
- A collapsed sidebar stays collapsed after showing the window.
- Clicking a stale FUSE mount ("Transport endpoint is not connected") now
  explains the problem and offers to copy the
  `sudo umount -l -- <path>` command or unmount it right away with
  administrator rights. The sidebar refreshes afterwards.

Download the `.deb`, AppImage or source tarball from the assets.

Full changelog: [CHANGELOG.md](https://github.com/Ahmedbakr78/folder-clear/blob/main/CHANGELOG.md)

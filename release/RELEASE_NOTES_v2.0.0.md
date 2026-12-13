# Folder Clear 2.0.0

**The full-system folder scanner and controller for Linux.**

## Highlights

- **Power tools everywhere**: duplicate finder, empty-folder cleanup, big-file
  finder, Trash manager with restore, checksum viewer, preview/editor for text
  and images, bulk rename, compress/extract, bookmark manager, system
  information.
- **Matrix device sync** (optional): share files and activity between devices in
  real time through your own homeserver. Direct client-server API, SHA-256
  verified downloads, token stored with mode 600. Experimental, unencrypted
  rooms only.
- **Live reload**: inotify watches the current folder and silently refreshes,
  keeping expanded branches, selection and ticks.
- **Redesigned interface**: rounded window frame, polished light and dark
  themes, 4 px overlay scrollbars, icon-driven toolbar, empty state, right-click
  context menu, and a responsive layout that works down to 380 x 420 - on
  small laptops, tablets and Linux phones.
- **In-app feature catalog** with every feature and shortcut.
- **More navigation**: back/forward history, bookmarks, collapsible sidebar,
  glob/regex search.

## Also improved

- Progressive size streaming: each folder's size appears as soon as it is
  computed.
- Stop button for long scans.
- Shutdown race fix, bulk-rename Apply fix, UTF-8-safe editing, atomic Matrix
  config writes.

## Install

```bash
# per user, no sudo
./install.sh
folder-clear

# or build a .deb
./packaging/build-deb.sh
sudo apt install ./dist/folder-clear_2.0.0_all.deb
```

Requirements: Python 3.9+, `python3-gi`, `gir1.2-gtk-3.0`. `pkexec` for system
paths, `gio` for Trash, `zenity` for the fallback.

## Honest limits

- Not an Android/iOS app - GTK 3 is a Linux desktop toolkit; the layout is
  responsive for small screens and Linux phones.
- Matrix sync is not end-to-end encrypted and its speed depends on your
  homeserver. The UI is instant; the network is not faster than light.
- No fake data anywhere: every device, file and number is real.

Full changelog: [CHANGELOG.md](https://github.com/Ahmedbakr78/folder-clear/blob/main/CHANGELOG.md)

# Folder Clear 2.2.3

**Full-app audit release - 12 fixes.**

- Faster pseudo-mount detection on Docker/snap-heavy systems.
- Network drives no longer risk blocking the sidebar on free-space checks.
- Shortcuts no longer fire while typing in the path bar, search or editor.
- Permissions: no unnecessary chown prompt, group preserved when only the owner changes.
- Docker manager: only visible checked rows can be deleted after filtering.
- Copy checks directory traverse permission too.
- Inspector counts are cancelled on selection change.
- Trash metadata is kept when a payload cannot be deleted.
- Zip archives keep empty directories.
- `folder-clear /path` opens a new window instead of being ignored.
- Bulk rename no longer strips extensions by default.
- AppImage and user installs include LICENSE/NOTICE.

64 headless tests pass. Download the `.deb`, AppImage or source tarball from the assets.

Full changelog: [CHANGELOG.md](https://github.com/Ahmedbakr78/folder-clear/blob/main/CHANGELOG.md)

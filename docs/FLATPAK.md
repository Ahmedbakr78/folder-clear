# Flatpak and Flathub

The repository contains everything needed for a Flatpak build in
`packaging/flatpak/`:

| File | Purpose |
| --- | --- |
| `io.github.ahmedbakr78.FolderClear.yml` | Flatpak manifest (GNOME runtime, modules, finish-args) |
| `io.github.ahmedbakr78.FolderClear.metainfo.xml` | AppStream metadata required by Flathub |
| `folder-clear.sh` | Launcher installed as `/app/bin/folder-clear` |

The desktop entry and icons come from `data/`.

## Build locally

```bash
flatpak install flathub org.gnome.Platform//48 org.gnome.Sdk//48
flatpak-builder --user --install --force-clean build-dir \
    packaging/flatpak/io.github.ahmedbakr78.FolderClear.yml
flatpak run io.github.ahmedbakr78.FolderClear
```

Run `flatpak run --command=sh io.github.ahmedbakr78.FolderClear` to inspect the
sandbox if something is missing.

## Submit to Flathub

Flathub accepts apps through a pull request against
[flathub/flathub](https://github.com/flathub/flathub); you need your own GitHub
account.

1. Build and test the manifest locally (above), including the dark/light themes
   and a real file operation.
2. Add at least one real screenshot to the metainfo XML (there is a commented
   placeholder). Flathub reviewers expect screenshots; this project has none
   checked in because they must show the real running app.
3. Pin the source commit in the manifest (`commit:` under `sources`).
   `git rev-parse v2.2.0` gives it.
4. Fork `flathub/flathub`, check out the `new-pr` branch, create the folder
   `io.github.ahmedbakr78.FolderClear/` and copy the manifest there (Flathub
   keeps the manifest at the repository root of that folder).
5. Commit, push to your fork and open a pull request titled
   `Add io.github.ahmedbakr78.FolderClear`.
6. Answer the reviewers. They may ask you to remove broad permissions, bundle
   Python, or add screenshots.

You cannot submit on someone else's behalf without their GitHub account, so
this step is intentionally left to you.

## Sandbox permissions and honest caveats

Folder Clear is a *system* file manager, which is unusual for Flathub:

- `--filesystem=host` is required to browse and manage the whole machine.
  Flathub allows host filesystem access for file managers, but reviewers will
  look closely.
- Docker socket access (`--filesystem=/var/run/docker.sock`) and `pkexec`
  (`--talk-name=org.freedesktop.PolicyKit1`) are privileged. They are commented
  out in the manifest and may be rejected. Without them the app still browses,
  edits and deletes user files; Docker and system-path elevation are the
  privileged extras.
- The Matrix sync only needs `--share=network`.
- The manifest expects `python3` to exist in the runtime. If the GNOME runtime
  does not provide it, add a CPython module to the manifest before submitting -
  a Python app must not rely on SDK-only tools at runtime.
- The Flatpak has not been built in this repository's development environment
  (no `flatpak` command there), so treat the manifest as a reviewed draft until
  your local build succeeds.

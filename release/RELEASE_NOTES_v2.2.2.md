# Folder Clear 2.2.2

**Fix for the "Not a folder" error on root-owned mounts.**

- Clicking a directory you cannot read (such as a Docker overlay mount under
  `/var/lib/docker/rootfs/overlayfs/...`) now shows an honest
  **Permission denied** message instead of the wrong **Not a folder** error.
- Docker/containerd/kubelet/snapd internals no longer appear as drives in the
  sidebar or in System Information. A real disk mounted exactly at
  `/var/lib/docker` still shows up.
- One new headless test (60 total).

Full changelog: [CHANGELOG.md](https://github.com/Ahmedbakr78/folder-clear/blob/main/CHANGELOG.md)

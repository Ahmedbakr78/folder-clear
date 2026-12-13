# Folder Clear 2.1.0

**Docker images, containers, volumes and caches - managed from the same app.**

## New: Docker manager

Menu -> Tools -> Docker Images & Caches.

- **Images** - repository, tag, size, creation date and ID; filter by name;
  dangling-only view; delete ticked images; prune dangling images; prune all
  unused images.
- **Containers** - name, image, state, status and ID; filter; stopped-only
  view; stop, remove, or prune every stopped container.
- **Volumes** - name, driver and mountpoint; delete selected or prune unused.
  Both actions require the "I understand this permanently deletes data"
  checkbox.
- **Cache & Summary** - the `docker system df` table plus prune buttons for
  build cache, stopped containers, dangling images, unused networks and a full
  system prune.

Details:

- Real `docker` CLI only. If Docker is not installed the dialog says so - no
  invented containers or images.
- Every command and its actual output is shown in the log.
- Root-only Docker socket? Enable the administrator toggle and commands run
  through `pkexec`.
- No Docker daemon is needed to run the test suite: 10 new tests cover the
  size and JSON parsers and permission detection (59 tests total).

## Install

```bash
./install.sh && folder-clear
# or
./packaging/build-deb.sh && sudo apt install ./dist/folder-clear_2.1.0_all.deb
```

Requires Docker Engine for the Docker tab and Python 3.9+ / GTK 3 for the app.

Full changelog: [CHANGELOG.md](https://github.com/Ahmedbakr78/folder-clear/blob/main/CHANGELOG.md)

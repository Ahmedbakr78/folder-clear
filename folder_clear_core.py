"""Folder Clear - pure-Python engine.

Filesystem scanning, path safety, reporting and settings for the
Folder Clear GTK application.  This module deliberately has no GUI
imports so it can be tested head-less and reused by the Zenity mode.
"""

from __future__ import annotations

import csv
import fnmatch
import hashlib
import heapq
import io
import json
import mimetypes
import os
import pwd
import grp
import re
import shutil
import stat
import sys
import tarfile
import threading
import time
import urllib.parse
import zipfile
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from datetime import datetime
from typing import Callable, Iterable, Optional

APP_NAME = "Folder Clear"
APP_VERSION = "2.3.0"
APP_ID = "io.github.ahmedbakr78.FolderClear"
APP_DIR_NAME = "folder-clear"

# ---------------------------------------------------------------------------
# Mounts / pseudo filesystems
# ---------------------------------------------------------------------------

# Filesystems that are kernel/virtual interfaces: listing them is fine but
# recursing into them for sizes is meaningless and can be very slow.
PSEUDO_FS_TYPES = frozenset(
    {
        "proc",
        "sysfs",
        "devtmpfs",
        "devpts",
        "cgroup",
        "cgroup2",
        "securityfs",
        "debugfs",
        "tracefs",
        "configfs",
        "fusectl",
        "mqueue",
        "hugetlbfs",
        "pstore",
        "bpf",
        "autofs",
        "efivarfs",
        "binfmt_misc",
        "rpc_pipefs",
        "nsfs",
        "fuse.lxcfs",
        "selinuxfs",
        "smackfs",
        "apparmorfs",
        "procfs",
    }
)


@dataclass(frozen=True)
class Mount:
    device: str
    mountpoint: str
    fstype: str


_OCTAL_ESCAPE = re.compile(r"\\([0-7]{3})")


def _unescape_mount_field(value: str) -> str:
    """Decode the octal escapes used in /proc/mounts (e.g. ``\\040``)."""
    return _OCTAL_ESCAPE.sub(lambda m: chr(int(m.group(1), 8)), value)


def read_mounts(mounts_file: str = "/proc/mounts") -> list[Mount]:
    mounts: list[Mount] = []
    try:
        with open(mounts_file, "r", encoding="utf-8", errors="replace") as fh:
            for line in fh:
                parts = line.split()
                if len(parts) < 3:
                    continue
                mounts.append(
                    Mount(
                        device=_unescape_mount_field(parts[0]),
                        mountpoint=_unescape_mount_field(parts[1]),
                        fstype=parts[2],
                    )
                )
    except OSError:
        pass
    return mounts


def pseudo_mountpoints(mounts: Optional[Iterable[Mount]] = None) -> frozenset[str]:
    """Return pseudo mount points as a set for fast ancestor lookups."""
    if mounts is None:
        mounts = read_mounts()
    return frozenset(
        (m.mountpoint.rstrip("/") or "/")
        for m in mounts
        if m.fstype in PSEUDO_FS_TYPES
    )


def is_pseudo_path(path: str, pseudo: frozenset[str]) -> bool:
    if not pseudo:
        return False
    p = os.path.abspath(path)
    while True:
        if p in pseudo:
            return True
        if p == "/":
            return False
        parent = os.path.dirname(p)
        if parent == p:
            return False
        p = parent


NETWORK_FS_TYPES = frozenset(
    {
        "nfs",
        "nfs4",
        "cifs",
        "smb3",
        "smbfs",
        "sshfs",
        "fuse.sshfs",
        "davfs",
        "davfs2",
        "9p",
        "afs",
        "ceph",
        "glusterfs",
        "fuse.rclone",
        "fuse.smbnetfs",
        "lustre",
        "gpfs",
    }
)


def is_network_fs(fstype: str) -> bool:
    """True for filesystems where statvfs could block on a dead server."""
    return fstype in NETWORK_FS_TYPES


def real_mountpoints(mounts: Iterable[Mount]) -> list[str]:
    """Real (non pseudo) mount points, de-duplicated, shortest first."""
    seen: set[str] = set()
    result: list[str] = []
    for m in mounts:
        if m.fstype in PSEUDO_FS_TYPES:
            continue
        if m.mountpoint in seen:
            continue
        seen.add(m.mountpoint)
        result.append(m.mountpoint)
    result.sort(key=len)
    return result


SYSTEM_MOUNT_ROOTS = ("/dev", "/proc", "/sys", "/run", "/snap")
CONTAINER_MOUNT_ROOTS = (
    "/var/lib/docker",
    "/var/lib/containerd",
    "/var/lib/containers",
    "/var/lib/kubelet",
    "/var/lib/snapd",
    "/var/lib/lxcfs",
    "/var/lib/lxd",
    "/var/lib/machines",
    "/var/lib/portables",
)


def is_noise_mountpoint(path: str) -> bool:
    """True for system/container mounts that should not appear as drives.

    An exact mount at a container data root is still interesting (a dedicated
    disk mounted at /var/lib/docker), but anything below it is internal.
    """
    p = normalize_path(path)
    for root in SYSTEM_MOUNT_ROOTS:
        if p == root or p.startswith(root + "/"):
            return True
    for root in CONTAINER_MOUNT_ROOTS:
        if p.startswith(root + "/"):
            return True
    return False


# ---------------------------------------------------------------------------
# Formatting helpers
# ---------------------------------------------------------------------------

_UNITS = ("KB", "MB", "GB", "TB", "PB", "EB")


def human_size(num: int) -> str:
    """Format a byte count with binary units (1024 based)."""
    try:
        num = int(num)
    except (TypeError, ValueError):
        return "-"
    if num < 0:
        return "-"
    if num < 1024:
        return f"{num} B"
    value = float(num)
    for unit in _UNITS:
        value /= 1024.0
        if value < 1024.0 or unit == _UNITS[-1]:
            if value >= 100:
                return f"{value:.0f} {unit}"
            if value >= 10:
                return f"{value:.1f}".rstrip("0").rstrip(".") + f" {unit}"
            text = f"{value:.2f}".rstrip("0").rstrip(".")
            return f"{text} {unit}"
    return f"{num} B"


def format_time(timestamp: float) -> str:
    try:
        return datetime.fromtimestamp(timestamp).strftime("%Y-%m-%d %H:%M")
    except (OSError, OverflowError, ValueError):
        return "-"


def format_mode(mode: int) -> str:
    return stat.filemode(mode)


def owner_name(uid: int) -> str:
    try:
        return pwd.getpwuid(uid).pw_name
    except KeyError:
        return str(uid)


def group_name(gid: int) -> str:
    try:
        return grp.getgrgid(gid).gr_name
    except KeyError:
        return str(gid)


def guess_mime_type(path: str) -> str:
    mime, _encoding = mimetypes.guess_type(path)
    return mime or "application/octet-stream"


# ---------------------------------------------------------------------------
# Path safety
# ---------------------------------------------------------------------------

# Top level system directories can never be deleted as a whole.
PROTECTED_TOP_DIRS = frozenset(
    {
        "/",
        "/bin",
        "/boot",
        "/dev",
        "/etc",
        "/home",
        "/lib",
        "/lib32",
        "/lib64",
        "/libx32",
        "/lost+found",
        "/media",
        "/mnt",
        "/nix",
        "/opt",
        "/proc",
        "/root",
        "/run",
        "/sbin",
        "/srv",
        "/sys",
        "/tmp",
        "/usr",
        "/var",
        "/snap",
    }
)

# Important directories directly inside $HOME that can never be deleted as a
# whole (their contents are still fair game).
PROTECTED_HOME_REL = frozenset(
    {
        "Desktop",
        "Documents",
        "Downloads",
        "Music",
        "Pictures",
        "Videos",
        "Public",
        "Templates",
        ".config",
        ".local",
        ".local/bin",
        ".local/share",
        ".local/state",
        ".cache",
        ".ssh",
        ".gnupg",
        ".pki",
        ".var",
        ".var/app",
        "snap",
        "AppImages",
        "Applications",
        ".local/share/keyrings",
        ".local/share/applications",
        ".local/share/Trash",
        ".config/dconf",
        ".config/gtk-3.0",
        ".config/gtk-4.0",
        ".config/pulse",
        ".config/systemd",
        os.path.join(".config", APP_DIR_NAME),
    }
)


def user_home() -> str:
    return os.path.abspath(os.path.expanduser("~"))


def normalize_path(path: str) -> str:
    try:
        p = os.path.abspath(os.path.expanduser(path))
    except (OSError, ValueError):
        return "/"
    return p.rstrip("/") or "/"


def is_protected(path: str) -> bool:
    """True when *path* is a root that must never be deleted outright."""
    p = normalize_path(path)
    if p in PROTECTED_TOP_DIRS:
        return True
    home = user_home()
    if p == home:
        return True
    for rel in PROTECTED_HOME_REL:
        if p == os.path.join(home, rel):
            return True
    return False


def is_inside_home(path: str) -> bool:
    home = user_home()
    p = normalize_path(path)
    return p == home or p.startswith(home + "/")


def path_needs_root(path: str) -> bool:
    """True when the parent directory is not writable by this user."""
    p = normalize_path(path)
    parent = os.path.dirname(p) or "/"
    try:
        return not os.access(parent, os.W_OK | os.X_OK)
    except OSError:
        return True


def owns_path(path: str) -> bool:
    try:
        return os.lstat(path).st_uid == os.geteuid()
    except OSError:
        return False


def can_elevate() -> bool:
    return os.geteuid() != 0 and shutil.which("pkexec") is not None


def trash_available() -> bool:
    return shutil.which("gio") is not None


# ---------------------------------------------------------------------------
# Directory listing
# ---------------------------------------------------------------------------


@dataclass
class EntryInfo:
    path: str
    name: str
    kind: str  # dir | file | link | other
    size: int
    mode: int
    mtime: float
    uid: int
    gid: int
    target: Optional[str] = None

    @property
    def is_dir(self) -> bool:
        return self.kind == "dir"

    @property
    def is_link(self) -> bool:
        return self.kind == "link"

    @property
    def mode_str(self) -> str:
        return format_mode(self.mode)

    @property
    def owner(self) -> str:
        return owner_name(self.uid)

    @property
    def group(self) -> str:
        return group_name(self.gid)

    @property
    def mtime_str(self) -> str:
        return format_time(self.mtime)

    @property
    def type_label(self) -> str:
        return {
            "dir": "Folder",
            "file": "File",
            "link": "Symlink",
            "other": "Special",
        }.get(self.kind, "Special")


def _entry_info(path: str, name: str, st: os.stat_result) -> EntryInfo:
    if stat.S_ISDIR(st.st_mode):
        kind = "dir"
    elif stat.S_ISLNK(st.st_mode):
        kind = "link"
    elif stat.S_ISREG(st.st_mode):
        kind = "file"
    else:
        kind = "other"
    target = None
    if kind == "link":
        try:
            target = os.readlink(path)
        except OSError:
            target = None
    return EntryInfo(
        path=path,
        name=name,
        kind=kind,
        size=st.st_size,
        mode=st.st_mode,
        mtime=st.st_mtime,
        uid=st.st_uid,
        gid=st.st_gid,
        target=target,
    )


def list_dir(path: str, show_hidden: bool = True) -> list[EntryInfo]:
    """List one directory (never follows symlinks)."""
    entries: list[EntryInfo] = []
    with os.scandir(path) as iterator:
        for entry in iterator:
            if not show_hidden and entry.name.startswith("."):
                continue
            try:
                st = entry.stat(follow_symlinks=False)
            except OSError:
                continue
            entries.append(_entry_info(entry.path, entry.name, st))
    return entries


def path_info(path: str) -> EntryInfo:
    st = os.lstat(path)
    return _entry_info(os.path.abspath(path), os.path.basename(path.rstrip("/")) or "/", st)


def sort_entries(entries: list[EntryInfo], key: str = "name") -> list[EntryInfo]:
    """Sort folders first, then by the requested key."""
    if key == "size":
        return sorted(entries, key=lambda e: (not e.is_dir, -e.size, e.name.lower()))
    if key == "modified":
        return sorted(entries, key=lambda e: (not e.is_dir, -e.mtime, e.name.lower()))
    return sorted(entries, key=lambda e: (not e.is_dir, e.name.lower()))


# ---------------------------------------------------------------------------
# Scanning
# ---------------------------------------------------------------------------


class ScanCancelled(Exception):
    """Raised inside a worker when its generation was cancelled."""


@dataclass
class ScanResult:
    path: str
    size: int = 0
    files: int = 0
    dirs: int = 0
    children: dict[str, int] = field(default_factory=dict)


def _check_stop(stop_event: Optional[threading.Event]) -> None:
    if stop_event is not None and stop_event.is_set():
        raise ScanCancelled()


def _accumulate(
    root: str,
    stop_event: Optional[threading.Event],
    pseudo: frozenset[str],
) -> tuple[int, int, int]:
    """Recursively total apparent size / file count / dir count below root."""
    total = 0
    files = 0
    dirs = 0
    stack = [root]
    while stack:
        _check_stop(stop_event)
        path = stack.pop()
        try:
            st = os.lstat(path)
        except OSError:
            continue
        total += st.st_size
        if stat.S_ISDIR(st.st_mode):
            dirs += 1
            try:
                with os.scandir(path) as iterator:
                    for entry in iterator:
                        if (
                            pseudo
                            and entry.is_dir(follow_symlinks=False)
                            and is_pseudo_path(entry.path, pseudo)
                        ):
                            continue
                        stack.append(entry.path)
            except OSError:
                continue
        elif stat.S_ISREG(st.st_mode):
            files += 1
    return total, files, dirs


def scan_path(
    path: str,
    stop_event: Optional[threading.Event] = None,
    pseudo: Optional[frozenset[str]] = None,
    on_child: Optional[Callable[[str, int], None]] = None,
) -> ScanResult:
    """Scan *path* recursively.

    For directories the result contains the size of every direct child in
    ``children`` so a UI can fill a whole level at once.  ``on_child`` is
    called from the scanning thread as soon as each direct child is done,
    which lets a UI update progressively.
    """
    path = normalize_path(path)
    if pseudo is None:
        pseudo = pseudo_mountpoints()
    if is_pseudo_path(path, pseudo):
        return ScanResult(path)
    try:
        st = os.lstat(path)
    except OSError:
        return ScanResult(path)
    if not stat.S_ISDIR(st.st_mode) or stat.S_ISLNK(st.st_mode):
        return ScanResult(
            path,
            size=st.st_size,
            files=1 if stat.S_ISREG(st.st_mode) else 0,
        )
    children: dict[str, int] = {}
    total = 0
    files = 0
    dirs = 0
    try:
        with os.scandir(path) as iterator:
            entries = list(iterator)
    except OSError:
        entries = []
    for entry in entries:
        if (
            pseudo
            and entry.is_dir(follow_symlinks=False)
            and is_pseudo_path(entry.path, pseudo)
        ):
            continue
        _check_stop(stop_event)
        size, child_files, child_dirs = _accumulate(entry.path, stop_event, pseudo)
        children[entry.path] = size
        total += size
        files += child_files
        dirs += child_dirs
        if on_child is not None:
            on_child(entry.path, size)
    return ScanResult(path, total, files, dirs, children)


def count_tree(
    path: str,
    stop_event: Optional[threading.Event] = None,
    pseudo: Optional[frozenset[str]] = None,
) -> tuple[int, int, int]:
    """Return (files, dirs, size) for the contents of *path*."""
    path = normalize_path(path)
    if pseudo is None:
        pseudo = pseudo_mountpoints()
    if is_pseudo_path(path, pseudo):
        return 0, 0, 0
    try:
        st = os.lstat(path)
    except OSError:
        return 0, 0, 0
    if not stat.S_ISDIR(st.st_mode) or stat.S_ISLNK(st.st_mode):
        return (1 if stat.S_ISREG(st.st_mode) else 0), 0, st.st_size
    total = files = dirs = 0
    try:
        with os.scandir(path) as iterator:
            entries = list(iterator)
    except OSError:
        entries = []
    for entry in entries:
        if (
            pseudo
            and entry.is_dir(follow_symlinks=False)
            and is_pseudo_path(entry.path, pseudo)
        ):
            continue
        size, child_files, child_dirs = _accumulate(entry.path, stop_event, pseudo)
        total += size
        files += child_files
        dirs += child_dirs
    return files, dirs, total


def search_tree(
    root: str,
    query: str,
    limit: int = 5000,
    stop_event: Optional[threading.Event] = None,
    pseudo: Optional[frozenset[str]] = None,
    mode: str = "contains",
) -> list[str]:
    """Recursively find names matching *query*.

    ``mode`` is one of ``contains`` (case-insensitive substring), ``glob``
    (shell wildcards such as ``*.png``) or ``regex`` (Python regular
    expression, case-insensitive).  Raises ``ValueError`` for a broken regex.
    """
    root = normalize_path(root)
    query = query.strip()
    if not query:
        return []
    if mode == "glob":
        pattern = query.lower()

        def matches(name: str) -> bool:
            return fnmatch.fnmatch(name.lower(), pattern)

    elif mode == "regex":
        compiled = re.compile(query, re.IGNORECASE)  # may raise re.error

        def matches(name: str) -> bool:
            return compiled.search(name) is not None

    else:
        needle = query.lower()

        def matches(name: str) -> bool:
            return needle in name.lower()

    if pseudo is None:
        pseudo = pseudo_mountpoints()
    results: list[str] = []
    if not os.path.isdir(root) or os.path.islink(root):
        if matches(os.path.basename(root)):
            results.append(root)
        return results
    for dirpath, dirnames, filenames in os.walk(
        root, topdown=True, onerror=lambda _e: None, followlinks=False
    ):
        if stop_event is not None and stop_event.is_set():
            break
        if pseudo:
            dirnames[:] = [
                d
                for d in dirnames
                if not is_pseudo_path(os.path.join(dirpath, d), pseudo)
            ]
        for name in dirnames + filenames:
            if matches(name):
                results.append(os.path.join(dirpath, name))
                if len(results) >= limit:
                    return results
    return results


class SizeScanner:
    """Small thread-pool wrapper around :func:`scan_path` with caching.

    Callbacks run on a worker thread; a GUI must marshal them to its main
    loop (e.g. with ``GLib.idle_add``).
    """

    def __init__(self, workers: int = 4):
        self._pool = ThreadPoolExecutor(
            max_workers=max(1, workers), thread_name_prefix="folder-clear-size"
        )
        self._lock = threading.Lock()
        self._scanned: dict[str, ScanResult] = {}
        self._sizes: dict[str, int] = {}
        self._pending: set[str] = set()

    def known_size(self, path: str) -> Optional[int]:
        with self._lock:
            return self._sizes.get(path)

    def scan_count(self) -> int:
        with self._lock:
            return len(self._pending)

    def clear_cache(self) -> None:
        with self._lock:
            self._scanned.clear()
            self._sizes.clear()

    def submit(
        self,
        path: str,
        stop_event: threading.Event,
        callback: Callable[[ScanResult], None],
        progress: Optional[Callable[[str, int], None]] = None,
    ) -> None:
        path = normalize_path(path)
        with self._lock:
            cached = self._scanned.get(path)
            if cached is not None:
                result: Optional[ScanResult] = cached
            elif path in self._pending:
                return
            else:
                self._pending.add(path)
                result = None
        if result is not None:
            callback(result)
            return
        try:
            self._pool.submit(self._run, path, stop_event, callback, progress)
        except RuntimeError:
            # The pool was shut down while the app was closing.
            with self._lock:
                self._pending.discard(path)

    def _run(
        self,
        path: str,
        stop_event: threading.Event,
        callback: Callable[[ScanResult], None],
        progress: Optional[Callable[[str, int], None]],
    ) -> None:
        def on_child(child_path: str, size: int) -> None:
            if progress is not None and not stop_event.is_set():
                progress(child_path, size)

        result: Optional[ScanResult] = None
        try:
            result = scan_path(path, stop_event, on_child=on_child)
        except ScanCancelled:
            result = None
        except Exception:  # never kill the worker pool because of one path
            result = None
        with self._lock:
            self._pending.discard(path)
            if result is not None:
                self._scanned[path] = result
                self._sizes[path] = result.size
                for child_path, child_size in result.children.items():
                    self._sizes[child_path] = child_size
        if result is not None and not stop_event.is_set():
            callback(result)

    def shutdown(self, wait: bool = False) -> None:
        self._pool.shutdown(wait=wait, cancel_futures=True)


# ---------------------------------------------------------------------------
# Disk usage
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class DiskUsage:
    total: int
    used: int
    free: int


def disk_usage(path: str) -> Optional[DiskUsage]:
    try:
        usage = shutil.disk_usage(path)
    except OSError:
        return None
    return DiskUsage(total=usage.total, used=usage.used, free=usage.free)


# ---------------------------------------------------------------------------
# Reports
# ---------------------------------------------------------------------------

REPORT_FIELDS = (
    "path",
    "name",
    "type",
    "size_bytes",
    "size_human",
    "permissions",
    "owner",
    "group",
    "modified",
)


def entry_to_row(entry: EntryInfo) -> dict:
    return {
        "path": entry.path,
        "name": entry.name,
        "type": entry.type_label,
        "size_bytes": entry.size,
        "size_human": human_size(entry.size),
        "permissions": entry.mode_str,
        "owner": entry.owner,
        "group": entry.group,
        "modified": entry.mtime_str,
    }


def report_rows(entries: Iterable[EntryInfo]) -> list[dict]:
    return [entry_to_row(e) for e in entries]


def _report_meta(extra: Optional[dict] = None) -> dict:
    meta = {
        "app": APP_NAME,
        "version": APP_VERSION,
        "generated": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "host": os.uname().nodename if hasattr(os, "uname") else "",
    }
    if extra:
        meta.update(extra)
    return meta


def rows_to_json(rows: Iterable[dict], meta: Optional[dict] = None) -> str:
    return json.dumps(
        {"metadata": _report_meta(meta), "entries": list(rows)},
        indent=2,
        ensure_ascii=False,
    )


def rows_to_csv(rows: Iterable[dict]) -> str:
    buffer = io.StringIO()
    writer = csv.DictWriter(buffer, fieldnames=list(REPORT_FIELDS), extrasaction="ignore")
    writer.writeheader()
    for row in rows:
        writer.writerow(row)
    return buffer.getvalue()


def rows_to_markdown(rows: Iterable[dict], meta: Optional[dict] = None) -> str:
    rows = list(rows)
    info = _report_meta(meta)
    lines = [
        f"# {APP_NAME} scan report",
        "",
        f"- **Generated:** {info['generated']}",
        f"- **Host:** {info['host']}",
        f"- **Entries:** {len(rows)}",
    ]
    for key, value in info.items():
        if key in {"app", "version", "generated", "host"}:
            continue
        lines.append(f"- **{key}:** {value}")
    lines += [
        "",
        "| Name | Type | Size | Permissions | Owner | Modified | Path |",
        "| --- | --- | ---: | --- | --- | --- | --- |",
    ]
    for row in rows:
        path = str(row.get("path", "")).replace("|", "\\|")
        name = str(row.get("name", "")).replace("|", "\\|")
        lines.append(
            "| {name} | {type} | {size_human} | {permissions} | {owner} | {modified} | `{path}` |".format(
                name=name,
                type=row.get("type", ""),
                size_human=row.get("size_human", ""),
                permissions=row.get("permissions", ""),
                owner=row.get("owner", ""),
                modified=row.get("modified", ""),
                path=path,
            )
        )
    lines.append("")
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# Settings
# ---------------------------------------------------------------------------

DEFAULT_SETTINGS: dict = {
    "theme": "dark",
    "dry_run": False,
    "show_inspector": True,
    "show_hidden": True,
    "sidebar_visible": True,
    "live_watch": False,
    "bookmarks": [],
    "search_mode": "contains",
    "last_path": "/",
    "window_width": 1280,
    "window_height": 820,
    "sidebar_width": 235,
    "inspector_width": 340,
}


def config_dir() -> str:
    base = os.environ.get("XDG_CONFIG_HOME") or os.path.join(user_home(), ".config")
    return os.path.join(base, APP_DIR_NAME)


def settings_path() -> str:
    return os.path.join(config_dir(), "settings.json")


def log_path() -> str:
    return os.path.join(config_dir(), "actions.log")


def load_settings(path: Optional[str] = None) -> dict:
    path = path or settings_path()
    data = dict(DEFAULT_SETTINGS)
    try:
        with open(path, "r", encoding="utf-8") as fh:
            stored = json.load(fh)
    except (OSError, ValueError):
        return data
    if isinstance(stored, dict):
        for key in DEFAULT_SETTINGS:
            if key in stored:
                data[key] = stored[key]
    return data


def save_settings(data: dict, path: Optional[str] = None) -> bool:
    path = path or settings_path()
    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        tmp = path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as fh:
            json.dump(data, fh, indent=2)
        os.replace(tmp, path)
        return True
    except OSError:
        return False


def append_action_log(message: str, path: Optional[str] = None) -> None:
    path = path or log_path()
    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "a", encoding="utf-8") as fh:
            fh.write(f"{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}  {message}\n")
    except OSError:
        pass


# ---------------------------------------------------------------------------
# v2 toolbox: hashing, duplicates, archives, Trash, previews, live watching
# ---------------------------------------------------------------------------


def hash_file(
    path: str,
    algorithm: str = "sha256",
    stop_event: Optional[threading.Event] = None,
    chunk_size: int = 1024 * 1024,
) -> str:
    """Stream-hash a file (sha256 by default)."""
    digest = hashlib.new(algorithm)
    with open(path, "rb") as fh:
        while True:
            _check_stop(stop_event)
            chunk = fh.read(chunk_size)
            if not chunk:
                break
            digest.update(chunk)
    return digest.hexdigest()


@dataclass
class DuplicateGroup:
    size: int
    digest: str
    paths: list[str]

    @property
    def wasted(self) -> int:
        return self.size * (len(self.paths) - 1)


def find_duplicates(
    root: str,
    min_size: int = 1,
    stop_event: Optional[threading.Event] = None,
    progress: Optional[Callable[[str], None]] = None,
) -> list[DuplicateGroup]:
    """Find files with identical content below *root*.

    Files are grouped by size first and only candidates are hashed, so a
    multi-TB tree does not read every byte twice.  Hard links are counted
    once.  Raises :class:`ScanCancelled` when *stop_event* is set.
    """
    root = normalize_path(root)
    pseudo = pseudo_mountpoints()
    by_size: dict[int, list[str]] = {}
    seen_links: set[tuple[int, int]] = set()
    for dirpath, dirnames, filenames in os.walk(
        root, topdown=True, onerror=lambda _e: None, followlinks=False
    ):
        _check_stop(stop_event)
        if pseudo:
            dirnames[:] = [
                d
                for d in dirnames
                if not is_pseudo_path(os.path.join(dirpath, d), pseudo)
            ]
        for name in filenames:
            path = os.path.join(dirpath, name)
            try:
                st = os.lstat(path)
            except OSError:
                continue
            if not stat.S_ISREG(st.st_mode) or st.st_size < max(1, min_size):
                continue
            if st.st_nlink > 1:
                key = (st.st_dev, st.st_ino)
                if key in seen_links:
                    continue
                seen_links.add(key)
            by_size.setdefault(st.st_size, []).append(path)

    candidates = {size: paths for size, paths in by_size.items() if len(paths) > 1}
    groups: list[DuplicateGroup] = []
    total = len(candidates)
    for index, (size, paths) in enumerate(sorted(candidates.items(), reverse=True), start=1):
        _check_stop(stop_event)
        if progress is not None:
            progress(f"Hashing group {index}/{total} - {len(paths)} files of {human_size(size)}")
        by_digest: dict[str, list[str]] = {}
        for path in paths:
            _check_stop(stop_event)
            try:
                digest = hash_file(path, stop_event=stop_event)
            except OSError:
                continue
            by_digest.setdefault(digest, []).append(path)
        for digest, same in by_digest.items():
            if len(same) > 1:
                groups.append(DuplicateGroup(size, digest, sorted(same)))
    groups.sort(key=lambda g: (-g.wasted, g.paths[0]))
    return groups


def find_empty_dirs(
    root: str,
    stop_event: Optional[threading.Event] = None,
    limit: int = 5000,
) -> list[str]:
    """Return directories that are empty or contain only empty directories.

    Deepest paths come first, so deleting them in order cleans the tree.
    The root itself is never reported.
    """
    root = normalize_path(root)
    pseudo = pseudo_mountpoints()
    records: list[tuple[str, bool, list[str]]] = []
    stack = [root]
    while stack:
        _check_stop(stop_event)
        directory = stack.pop()
        try:
            with os.scandir(directory) as iterator:
                entries = list(iterator)
        except OSError:
            continue
        has_content = False
        child_dirs: list[str] = []
        for entry in entries:
            if entry.is_dir(follow_symlinks=False):
                if pseudo and is_pseudo_path(entry.path, pseudo):
                    has_content = True
                    continue
                child_dirs.append(entry.path)
                stack.append(entry.path)
            else:
                has_content = True
        records.append((directory, has_content, child_dirs))

    empty: list[str] = []
    status: dict[str, bool] = {}
    for directory, has_content, child_dirs in sorted(
        records, key=lambda record: record[0].count(os.sep), reverse=True
    ):
        is_empty = not has_content and all(status.get(child, False) for child in child_dirs)
        status[directory] = is_empty
        if is_empty and directory != root:
            empty.append(directory)
            if len(empty) >= limit:
                break
    return empty


def find_large_files(
    root: str,
    min_bytes: int = 100 * 1024 * 1024,
    limit: int = 200,
    stop_event: Optional[threading.Event] = None,
) -> list[tuple[str, int]]:
    """Return the biggest regular files below *root* as ``(path, size)``."""
    root = normalize_path(root)
    pseudo = pseudo_mountpoints()

    def candidates():
        for dirpath, dirnames, filenames in os.walk(
            root, topdown=True, onerror=lambda _e: None, followlinks=False
        ):
            _check_stop(stop_event)
            if pseudo:
                dirnames[:] = [
                    d
                    for d in dirnames
                    if not is_pseudo_path(os.path.join(dirpath, d), pseudo)
                ]
            for name in filenames:
                path = os.path.join(dirpath, name)
                try:
                    st = os.lstat(path)
                except OSError:
                    continue
                if stat.S_ISREG(st.st_mode) and st.st_size >= min_bytes:
                    yield (st.st_size, path)

    largest = heapq.nlargest(limit, candidates())
    return [(path, size) for size, path in largest]


@dataclass
class ContentMatch:
    """One matching line found by :func:`search_file_contents`."""

    path: str
    line: int
    text: str


def search_file_contents(
    root: str,
    query: str,
    case_sensitive: bool = False,
    extensions: Optional[Iterable[str]] = None,
    max_file_size: int = 8 * 1024 * 1024,
    limit: int = 2000,
    stop_event: Optional[threading.Event] = None,
) -> list[ContentMatch]:
    """Search for *query* inside text files below *root*.

    Files larger than *max_file_size* and binary files (a NUL byte in the
    first 8 KB) are skipped so the search stays fast and safe.  *extensions*
    limits the walk to the given suffixes (``"py"`` or ``".py"``).  Matching
    lines are returned with their 1-based line number.
    """
    root = normalize_path(root)
    query = query.strip()
    if not query:
        return []
    suffixes: Optional[set[str]] = None
    if extensions:
        suffixes = {
            (ext.strip() if ext.strip().startswith(".") else "." + ext.strip()).lower()
            for ext in extensions
            if ext.strip()
        }
        if not suffixes:
            suffixes = None
    needle = query if case_sensitive else query.lower()
    pseudo = pseudo_mountpoints()
    matches: list[ContentMatch] = []
    for dirpath, dirnames, filenames in os.walk(
        root, topdown=True, onerror=lambda _e: None, followlinks=False
    ):
        _check_stop(stop_event)
        if pseudo:
            dirnames[:] = [
                d
                for d in dirnames
                if not is_pseudo_path(os.path.join(dirpath, d), pseudo)
            ]
        for name in filenames:
            _check_stop(stop_event)
            if suffixes is not None and os.path.splitext(name)[1].lower() not in suffixes:
                continue
            path = os.path.join(dirpath, name)
            try:
                st = os.lstat(path)
            except OSError:
                continue
            if (
                not stat.S_ISREG(st.st_mode)
                or st.st_size == 0
                or st.st_size > max_file_size
            ):
                continue
            try:
                with open(path, "rb") as fh:
                    if b"\x00" in fh.read(8192):
                        continue
                    fh.seek(0)
                    for number, raw in enumerate(fh, start=1):
                        if stop_event is not None and stop_event.is_set():
                            raise ScanCancelled()
                        if len(raw) > 65536:
                            raw = raw[:65536]
                        text = raw.decode("utf-8", errors="replace")
                        haystack = text if case_sensitive else text.lower()
                        if needle in haystack:
                            snippet = text.strip()
                            if len(snippet) > 240:
                                snippet = snippet[:240] + "..."
                            matches.append(ContentMatch(path, number, snippet))
                            if len(matches) >= limit:
                                return matches
            except OSError:
                continue
    return matches


@dataclass
class JunkItem:
    """A leftover entry found by :func:`find_junk`."""

    kind: str
    path: str
    detail: str = ""


def find_junk(
    root: str,
    include_empty_files: bool = True,
    limit: int = 5000,
    stop_event: Optional[threading.Event] = None,
) -> list[JunkItem]:
    """Find broken symlinks, sockets, pipes, device nodes and empty files."""
    root = normalize_path(root)
    pseudo = pseudo_mountpoints()
    items: list[JunkItem] = []
    stack = [root]
    while stack:
        _check_stop(stop_event)
        directory = stack.pop()
        try:
            with os.scandir(directory) as iterator:
                entries = list(iterator)
        except OSError:
            continue
        for entry in entries:
            try:
                st = entry.stat(follow_symlinks=False)
            except OSError:
                continue
            path = entry.path
            if stat.S_ISLNK(st.st_mode):
                try:
                    target = os.readlink(path)
                except OSError:
                    target = ""
                try:
                    os.stat(path)
                except OSError:
                    items.append(JunkItem("Broken symlink", path, target))
            elif stat.S_ISSOCK(st.st_mode):
                items.append(JunkItem("Socket", path))
            elif stat.S_ISFIFO(st.st_mode):
                items.append(JunkItem("Named pipe", path))
            elif stat.S_ISBLK(st.st_mode) or stat.S_ISCHR(st.st_mode):
                items.append(JunkItem("Device file", path))
            elif stat.S_ISDIR(st.st_mode):
                if pseudo and is_pseudo_path(path, pseudo):
                    continue
                stack.append(path)
            elif (
                include_empty_files
                and stat.S_ISREG(st.st_mode)
                and st.st_size == 0
            ):
                items.append(JunkItem("Empty file", path))
            if len(items) >= limit:
                items.sort(key=lambda item: (item.kind, item.path))
                return items
    items.sort(key=lambda item: (item.kind, item.path))
    return items


def find_old_files(
    root: str,
    older_than_days: int = 180,
    min_bytes: int = 0,
    limit: int = 1000,
    stop_event: Optional[threading.Event] = None,
) -> list[tuple[str, int, float]]:
    """Return the oldest regular files as ``(path, size, mtime)``.

    Only files untouched for at least *older_than_days* days and at least
    *min_bytes* large are considered.  Oldest comes first.
    """
    root = normalize_path(root)
    cutoff = time.time() - max(0, int(older_than_days)) * 86400
    pseudo = pseudo_mountpoints()

    def candidates():
        for dirpath, dirnames, filenames in os.walk(
            root, topdown=True, onerror=lambda _e: None, followlinks=False
        ):
            _check_stop(stop_event)
            if pseudo:
                dirnames[:] = [
                    d
                    for d in dirnames
                    if not is_pseudo_path(os.path.join(dirpath, d), pseudo)
                ]
            for name in filenames:
                path = os.path.join(dirpath, name)
                try:
                    st = os.lstat(path)
                except OSError:
                    continue
                if (
                    stat.S_ISREG(st.st_mode)
                    and st.st_mtime <= cutoff
                    and st.st_size >= min_bytes
                ):
                    yield (st.st_mtime, path, st.st_size)

    oldest = heapq.nsmallest(limit, candidates())
    return [(path, size, mtime) for mtime, path, size in oldest]


def type_breakdown(
    root: str, stop_event: Optional[threading.Event] = None
) -> list[tuple[str, int, int]]:
    """Group every regular file below *root* by extension.

    Returns ``(extension, file count, total size)`` sorted by size, largest
    first.  Files without an extension are grouped as ``(no extension)``.
    """
    root = normalize_path(root)
    pseudo = pseudo_mountpoints()
    totals: dict[str, list[int]] = {}
    for dirpath, dirnames, filenames in os.walk(
        root, topdown=True, onerror=lambda _e: None, followlinks=False
    ):
        _check_stop(stop_event)
        if pseudo:
            dirnames[:] = [
                d
                for d in dirnames
                if not is_pseudo_path(os.path.join(dirpath, d), pseudo)
            ]
        for name in filenames:
            path = os.path.join(dirpath, name)
            try:
                st = os.lstat(path)
            except OSError:
                continue
            if not stat.S_ISREG(st.st_mode):
                continue
            extension = os.path.splitext(name)[1].lower() or "(no extension)"
            record = totals.setdefault(extension, [0, 0])
            record[0] += 1
            record[1] += st.st_size
    rows = [(ext, count, size) for ext, (count, size) in totals.items()]
    rows.sort(key=lambda row: (-row[2], row[0]))
    return rows


def find_large_dirs(
    root: str,
    min_bytes: int = 0,
    limit: int = 200,
    stop_event: Optional[threading.Event] = None,
) -> list[tuple[str, int]]:
    """Return the biggest directories below *root* as ``(path, size)``.

    Every file is counted once, then summed up through its parent folders in
    a single pass - no repeated scans of the same subtree.
    """
    root = normalize_path(root)
    pseudo = pseudo_mountpoints()
    own: dict[str, int] = {}
    order: list[str] = []
    for dirpath, dirnames, filenames in os.walk(
        root, topdown=True, onerror=lambda _e: None, followlinks=False
    ):
        _check_stop(stop_event)
        if pseudo:
            dirnames[:] = [
                d
                for d in dirnames
                if not is_pseudo_path(os.path.join(dirpath, d), pseudo)
            ]
        order.append(dirpath)
        total = 0
        for name in filenames:
            path = os.path.join(dirpath, name)
            try:
                st = os.lstat(path)
            except OSError:
                continue
            if stat.S_ISREG(st.st_mode):
                total += st.st_size
        own[dirpath] = total

    totals = dict(own)
    for directory in sorted(order, key=lambda path: path.count(os.sep), reverse=True):
        parent = os.path.dirname(directory)
        if parent != directory and parent in totals:
            totals[parent] += totals[directory]
    rows = [(size, path) for path, size in totals.items() if size >= min_bytes]
    largest = heapq.nlargest(limit, rows)
    return [(path, size) for size, path in largest]


@dataclass
class CompareResult:
    """The differences between two folder trees."""

    only_left: list[str]
    only_right: list[str]
    different: list[str]
    same: int = 0

    @property
    def total_differences(self) -> int:
        return len(self.only_left) + len(self.only_right) + len(self.different)


def _tree_records(
    root: str, stop_event: Optional[threading.Event]
) -> dict[str, tuple[str, int, float]]:
    records: dict[str, tuple[str, int, float]] = {}
    if not os.path.isdir(root) or os.path.islink(root):
        return records
    pseudo = pseudo_mountpoints()
    for dirpath, dirnames, filenames in os.walk(
        root, topdown=True, onerror=lambda _e: None, followlinks=False
    ):
        _check_stop(stop_event)
        if pseudo:
            dirnames[:] = [
                d
                for d in dirnames
                if not is_pseudo_path(os.path.join(dirpath, d), pseudo)
            ]
        for name in filenames:
            path = os.path.join(dirpath, name)
            try:
                st = os.lstat(path)
            except OSError:
                continue
            relative = os.path.relpath(path, root)
            if stat.S_ISREG(st.st_mode):
                records[relative] = ("file", st.st_size, st.st_mtime)
            elif stat.S_ISLNK(st.st_mode):
                records[relative] = ("link", -1, st.st_mtime)
    return records


def compare_trees(
    left: str,
    right: str,
    mode: str = "size",
    stop_event: Optional[threading.Event] = None,
) -> CompareResult:
    """Compare two folder trees by relative path.

    ``mode`` is ``size`` (fastest), ``date`` (size and modification time) or
    ``content`` (same-size files are hashed).  Symlinks are compared as
    entries, never followed.
    """
    left = normalize_path(left)
    right = normalize_path(right)
    left_map = _tree_records(left, stop_event)
    right_map = _tree_records(right, stop_event)
    only_left = sorted(set(left_map) - set(right_map))
    only_right = sorted(set(right_map) - set(left_map))
    common = set(left_map) & set(right_map)
    different: list[str] = []
    same = 0
    for relative in sorted(common):
        _check_stop(stop_event)
        left_kind, left_size, left_mtime = left_map[relative]
        right_kind, right_size, right_mtime = right_map[relative]
        changed = left_kind != right_kind or left_size != right_size
        if not changed and mode == "date":
            changed = abs(left_mtime - right_mtime) > 1.0
        elif not changed and mode == "content" and left_kind == "file":
            try:
                changed = hash_file(
                    os.path.join(left, relative), stop_event=stop_event
                ) != hash_file(os.path.join(right, relative), stop_event=stop_event)
            except OSError:
                changed = True
        if changed:
            different.append(relative)
        else:
            same += 1
    return CompareResult(only_left, only_right, different, same)


def read_text_preview(
    path: str, max_bytes: int = 128 * 1024
) -> tuple[str, bool, bool]:
    """Read the start of a file for previewing.

    Returns ``(text, truncated, binary)``.  A NUL byte in the sample marks
    the file as binary.
    """
    st = os.lstat(path)
    with open(path, "rb") as fh:
        data = fh.read(max_bytes)
    if b"\x00" in data:
        return "", False, True
    text = data.decode("utf-8", errors="replace")
    return text, st.st_size > len(data), False


def create_archive(
    paths: Iterable[str],
    destination: str,
    fmt: str = "tar.gz",
    stop_event: Optional[threading.Event] = None,
) -> str:
    """Compress *paths* into *destination* (tar.gz, tar.xz, tar or zip)."""
    sources = [normalize_path(p) for p in paths]
    if not sources:
        raise ValueError("no paths to archive")
    destination = normalize_path(destination)
    for source in sources:
        if os.path.isdir(source) and (
            destination == source or destination.startswith(source.rstrip("/") + "/")
        ):
            raise ValueError("the archive cannot be created inside a folder being archived")
    os.makedirs(os.path.dirname(destination) or "/", exist_ok=True)

    if fmt == "zip":
        with zipfile.ZipFile(destination, "w", zipfile.ZIP_DEFLATED) as archive:
            for source in sources:
                _check_stop(stop_event)
                base = os.path.basename(source.rstrip("/")) or "root"
                if os.path.isdir(source) and not os.path.islink(source):
                    for dirpath, dirnames, filenames in os.walk(
                        source, onerror=lambda _e: None
                    ):
                        if not dirnames and not filenames:
                            relative = os.path.relpath(dirpath, source)
                            empty_name = (
                                base
                                if relative == "."
                                else os.path.join(base, relative)
                            )
                            archive.writestr(empty_name.rstrip("/") + "/", b"")
                        for name in filenames:
                            full = os.path.join(dirpath, name)
                            relative = os.path.relpath(full, source)
                            archive.write(full, os.path.join(base, relative))
                elif os.path.isfile(source):
                    archive.write(source, base)
                else:
                    archive.writestr(base + "/", b"")
        return destination

    mode = {"tar.gz": "w:gz", "tar.xz": "w:xz", "tar": "w"}.get(fmt)
    if mode is None:
        raise ValueError(f"unsupported archive format: {fmt}")
    with tarfile.open(destination, mode) as archive:
        for source in sources:
            _check_stop(stop_event)
            archive.add(
                source,
                arcname=os.path.basename(source.rstrip("/")) or "root",
                recursive=True,
            )
    return destination


def _safe_extract_target(base: str, member_name: str) -> str:
    target = os.path.abspath(os.path.join(base, member_name))
    try:
        common = os.path.commonpath([base, target])
    except ValueError:
        common = ""
    if common != base:
        raise ValueError(f"unsafe archive member: {member_name}")
    return target


def archive_kind(path: str) -> Optional[str]:
    """Return 'zip', 'tar' or None for an archive path."""
    try:
        if zipfile.is_zipfile(path):
            return "zip"
        if tarfile.is_tarfile(path):
            return "tar"
    except OSError:
        pass
    return None


def extract_archive(
    archive_path: str,
    destination: str,
    stop_event: Optional[threading.Event] = None,
) -> int:
    """Extract a tar/zip archive safely (no path traversal, no device nodes).

    Returns the number of extracted files.
    """
    archive_path = normalize_path(archive_path)
    base = os.path.abspath(destination)
    os.makedirs(base, exist_ok=True)
    count = 0
    if zipfile.is_zipfile(archive_path):
        with zipfile.ZipFile(archive_path) as archive:
            for member in archive.infolist():
                _check_stop(stop_event)
                target = _safe_extract_target(base, member.filename)
                if member.is_dir():
                    os.makedirs(target, exist_ok=True)
                    continue
                os.makedirs(os.path.dirname(target), exist_ok=True)
                with archive.open(member) as source, open(target, "wb") as output:
                    shutil.copyfileobj(source, output)
                count += 1
        return count
    if tarfile.is_tarfile(archive_path):
        with tarfile.open(archive_path) as archive:
            for member in archive:
                _check_stop(stop_event)
                if not (member.isfile() or member.isdir()):
                    continue
                target = _safe_extract_target(base, member.name)
                if member.isdir():
                    os.makedirs(target, exist_ok=True)
                    continue
                source = archive.extractfile(member)
                if source is None:
                    continue
                os.makedirs(os.path.dirname(target), exist_ok=True)
                with source, open(target, "wb") as output:
                    shutil.copyfileobj(source, output)
                count += 1
        return count
    raise ValueError("unsupported archive format")


@dataclass
class TrashItem:
    name: str
    original: str
    deletion_date: str
    files_path: str
    info_path: str


def trash_dir(root: Optional[str] = None) -> str:
    if root:
        return root
    data_home = os.environ.get("XDG_DATA_HOME") or os.path.join(
        user_home(), ".local", "share"
    )
    return os.path.join(data_home, "Trash")


def list_trash_items(root: Optional[str] = None) -> list[TrashItem]:
    """List the freedesktop Trash (the same one the file manager uses)."""
    base = trash_dir(root)
    info_dir = os.path.join(base, "info")
    files_dir = os.path.join(base, "files")
    items: list[TrashItem] = []
    try:
        names = os.listdir(info_dir)
    except OSError:
        return items
    suffix = ".trashinfo"
    for name in names:
        if not name.endswith(suffix):
            continue
        info_path = os.path.join(info_dir, name)
        original = ""
        deletion_date = ""
        try:
            with open(info_path, "r", encoding="utf-8", errors="replace") as fh:
                in_section = False
                for line in fh:
                    line = line.strip()
                    if line == "[Trash Info]":
                        in_section = True
                        continue
                    if not in_section or "=" not in line:
                        continue
                    key, value = line.split("=", 1)
                    if key == "Path":
                        original = urllib.parse.unquote(value)
                    elif key == "DeletionDate":
                        deletion_date = value
        except OSError:
            continue
        stem = name[: -len(suffix)]
        items.append(
            TrashItem(
                name=stem,
                original=original,
                deletion_date=deletion_date,
                files_path=os.path.join(files_dir, stem),
                info_path=info_path,
            )
        )
    items.sort(key=lambda item: item.deletion_date, reverse=True)
    return items


def restore_trash_item(item: TrashItem) -> str:
    """Restore one Trashed item to its original place (renaming on conflicts)."""
    if not os.path.lexists(item.files_path):
        raise FileNotFoundError(item.files_path)
    destination = item.original or os.path.join(user_home(), item.name)
    if os.path.lexists(destination):
        base, extension = os.path.splitext(destination)
        index = 2
        while os.path.lexists(f"{base} (restored {index}){extension}"):
            index += 1
        destination = f"{base} (restored {index}){extension}"
    parent = os.path.dirname(destination)
    if parent:
        os.makedirs(parent, exist_ok=True)
    shutil.move(item.files_path, destination)
    try:
        os.unlink(item.info_path)
    except OSError:
        pass
    return destination


def empty_trash(root: Optional[str] = None) -> int:
    """Permanently remove everything in the Trash; returns removed file count.

    Metadata is only removed for items whose payload is really gone, so a
    failed deletion never orphans files without their .trashinfo.
    """
    base = trash_dir(root)
    files_dir = os.path.join(base, "files")
    info_dir = os.path.join(base, "info")
    removed = 0
    try:
        names = os.listdir(files_dir)
    except OSError:
        names = []
    for name in names:
        path = os.path.join(files_dir, name)
        try:
            if os.path.isdir(path) and not os.path.islink(path):
                shutil.rmtree(path)
            else:
                os.unlink(path)
            removed += 1
        except OSError:
            pass
    try:
        infos = os.listdir(info_dir)
    except OSError:
        infos = []
    for name in infos:
        stem = name[: -len(".trashinfo")] if name.endswith(".trashinfo") else name
        if os.path.lexists(os.path.join(files_dir, stem)):
            continue
        try:
            os.unlink(os.path.join(info_dir, name))
        except OSError:
            pass
    return removed


class InotifyWatcher(threading.Thread):
    """Watch one directory for changes using Linux inotify.

    The callback runs on this thread; a GUI must marshal it itself.  Events
    are debounced so a burst of writes results in one callback.
    """

    IN_MODIFY = 0x00000002
    IN_ATTRIB = 0x00000004
    IN_CLOSE_WRITE = 0x00000008
    IN_MOVED_FROM = 0x00000040
    IN_MOVED_TO = 0x00000080
    IN_CREATE = 0x00000100
    IN_DELETE = 0x00000200
    IN_DELETE_SELF = 0x00000400
    IN_MOVE_SELF = 0x00000800
    MASK = (
        IN_MODIFY
        | IN_ATTRIB
        | IN_CLOSE_WRITE
        | IN_MOVED_FROM
        | IN_MOVED_TO
        | IN_CREATE
        | IN_DELETE
        | IN_DELETE_SELF
        | IN_MOVE_SELF
    )

    def __init__(
        self,
        path: str,
        callback: Callable[[], None],
        debounce: float = 0.4,
    ):
        super().__init__(daemon=True, name="folder-clear-watch")
        self.path = path
        self.callback = callback
        self.debounce = debounce
        self.ready = threading.Event()
        self._stop_event = threading.Event()

    def stop(self) -> None:
        self._stop_event.set()

    def run(self) -> None:  # pragma: no cover - exercised by the GUI
        import ctypes
        import select

        try:
            libc = ctypes.CDLL("libc.so.6", use_errno=True)
            libc.inotify_init1.restype = ctypes.c_int
            libc.inotify_add_watch.argtypes = [
                ctypes.c_int,
                ctypes.c_char_p,
                ctypes.c_uint32,
            ]
            fd = libc.inotify_init1(os.O_NONBLOCK | os.O_CLOEXEC)
            if fd < 0:
                return
            try:
                watch = libc.inotify_add_watch(fd, os.fsencode(self.path), self.MASK)
                if watch < 0:
                    return
                self.ready.set()
                while not self._stop_event.is_set():
                    ready, _, _ = select.select([fd], [], [], 0.5)
                    if not ready:
                        continue
                    try:
                        os.read(fd, 4096)
                    except BlockingIOError:
                        continue
                    deadline = time.monotonic() + self.debounce
                    while not self._stop_event.is_set():
                        remaining = deadline - time.monotonic()
                        if remaining <= 0:
                            break
                        ready, _, _ = select.select([fd], [], [], remaining)
                        if ready:
                            try:
                                os.read(fd, 4096)
                            except BlockingIOError:
                                pass
                    if not self._stop_event.is_set():
                        try:
                            self.callback()
                        except Exception:
                            pass
            finally:
                os.close(fd)
        except OSError:
            return


def system_info() -> dict:
    """Real information about this machine, user and mounted filesystems."""
    uname = os.uname()
    try:
        user = pwd.getpwuid(os.getuid())
        user_name = user.pw_name
        shell = user.pw_shell
    except KeyError:
        user_name = str(os.getuid())
        shell = os.environ.get("SHELL", "")
    groups = []
    try:
        groups = [grp.getgrgid(gid).gr_name for gid in os.getgroups()]
    except KeyError:
        pass
    distro = "Linux"
    try:
        with open("/etc/os-release", "r", encoding="utf-8", errors="replace") as fh:
            for line in fh:
                if line.startswith("PRETTY_NAME="):
                    distro = line.split("=", 1)[1].strip().strip('"')
                    break
    except OSError:
        pass
    uptime = 0.0
    try:
        with open("/proc/uptime", "r", encoding="ascii", errors="replace") as fh:
            uptime = float(fh.read().split()[0])
    except (OSError, ValueError, IndexError):
        pass
    mounts = []
    for mount in read_mounts():
        if mount.fstype in PSEUDO_FS_TYPES or is_noise_mountpoint(mount.mountpoint):
            continue
        usage = disk_usage(mount.mountpoint)
        mounts.append(
            {
                "mountpoint": mount.mountpoint,
                "device": mount.device,
                "fstype": mount.fstype,
                "total": usage.total if usage else 0,
                "used": usage.used if usage else 0,
                "free": usage.free if usage else 0,
            }
        )
    return {
        "user": user_name,
        "uid": os.getuid(),
        "groups": groups,
        "home": user_home(),
        "shell": shell,
        "host": uname.nodename,
        "kernel": uname.release,
        "arch": uname.machine,
        "distro": distro,
        "python": ".".join(str(part) for part in sys.version_info[:3]),
        "uptime_seconds": uptime,
        "mounts": mounts,
    }

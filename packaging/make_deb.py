#!/usr/bin/env python3
"""Build a Debian .deb package with only the Python standard library.

Used by packaging/build-deb.sh when dpkg-deb is not installed.  The format is
the classic ar archive with three members:

    debian-binary    "2.0\\n"
    control.tar.gz   ./control, ./md5sums, ...
    data.tar.gz      ./usr/..., ./etc/...

Usage: make_deb.py <staged-root-with-DEBIAN> <output.deb>
"""

from __future__ import annotations

import hashlib
import io
import os
import sys
import tarfile
import time


def _tar_add(tar: tarfile.TarFile, full: str, arcname: str) -> None:
    info = tar.gettarinfo(full, arcname=arcname)
    info.uid = 0
    info.gid = 0
    info.uname = "root"
    info.gname = "root"
    if info.isreg():
        with open(full, "rb") as handle:
            tar.addfile(info, handle)
    else:
        tar.addfile(info)
    if info.isdir():
        for name in sorted(os.listdir(full)):
            _tar_add(tar, os.path.join(full, name), arcname.rstrip("/") + "/" + name)


def _tar_gz(base: str, skip: tuple[str, ...] = (), prefix: str = "./") -> bytes:
    buffer = io.BytesIO()
    with tarfile.open(fileobj=buffer, mode="w:gz", format=tarfile.GNU_FORMAT) as tar:
        for name in sorted(os.listdir(base)):
            if name in skip:
                continue
            _tar_add(tar, os.path.join(base, name), prefix + name)
    return buffer.getvalue()


def _md5sums(root: str) -> str:
    lines = []
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames.sort()
        if os.path.abspath(dirpath).startswith(os.path.join(os.path.abspath(root), "DEBIAN")):
            continue
        for name in sorted(filenames):
            full = os.path.join(dirpath, name)
            if os.path.islink(full):
                continue
            relative = os.path.relpath(full, root)
            digest = hashlib.md5()
            with open(full, "rb") as handle:
                for chunk in iter(lambda: handle.read(1024 * 1024), b""):
                    digest.update(chunk)
            lines.append(f"{digest.hexdigest()}  {relative}")
    return "\n".join(lines) + ("\n" if lines else "")


def _control_tar_gz(control_dir: str, md5_text: str) -> bytes:
    buffer = io.BytesIO()
    with tarfile.open(fileobj=buffer, mode="w:gz", format=tarfile.GNU_FORMAT) as tar:
        entries = sorted(os.listdir(control_dir))
        if "md5sums" not in entries:
            entries.append("md5sums")
        for name in entries:
            full = os.path.join(control_dir, name)
            if name == "md5sums" and not os.path.exists(full):
                data = md5_text.encode("utf-8")
                info = tarfile.TarInfo("./md5sums")
                info.size = len(data)
                info.mode = 0o644
                info.mtime = int(os.environ.get("SOURCE_DATE_EPOCH") or time.time())
                tar.addfile(info, io.BytesIO(data))
                continue
            _tar_add(tar, full, "./" + name)
    return buffer.getvalue()


def _ar_member(name: str, data: bytes, mtime: int) -> bytes:
    if len(name) > 16:
        raise ValueError(f"ar member name too long: {name}")
    header = (
        f"{name:<16}{mtime:<12}{0:<6}{0:<6}{'100644':<8}{len(data):<10}`\n"
    ).encode("ascii")
    padding = b"\n" if len(data) % 2 else b""
    return header + data + padding


def build_deb(stage: str, output: str) -> None:
    control_dir = os.path.join(stage, "DEBIAN")
    if not os.path.isfile(os.path.join(control_dir, "control")):
        raise SystemExit(f"missing {control_dir}/control")
    md5_text = _md5sums(stage)
    control_gz = _control_tar_gz(control_dir, md5_text)
    data_gz = _tar_gz(stage, skip=("DEBIAN",))
    mtime = int(os.environ.get("SOURCE_DATE_EPOCH") or time.time())
    with open(output, "wb") as handle:
        handle.write(b"!<arch>\n")
        handle.write(_ar_member("debian-binary", b"2.0\n", mtime))
        handle.write(_ar_member("control.tar.gz", control_gz, mtime))
        handle.write(_ar_member("data.tar.gz", data_gz, mtime))


def main(argv: list[str]) -> int:
    if len(argv) != 3:
        print(__doc__, file=sys.stderr)
        return 2
    build_deb(argv[1], argv[2])
    print(f"Built: {argv[2]}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))

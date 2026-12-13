"""Docker images, containers, volumes and build-cache management.

Pure parsing helpers plus a small command runner.  No GUI imports, no
third-party packages: it shells out to the real ``docker`` CLI (only when the
user asks the app to), parses its JSON line output and never invents entries.
"""

from __future__ import annotations

import json
import re
import shutil
import subprocess
from dataclasses import dataclass
from typing import Optional


@dataclass
class DockerResult:
    ok: bool
    stdout: str = ""
    stderr: str = ""
    code: int = 0


@dataclass
class DockerImage:
    id: str
    repository: str
    tag: str
    size: int
    created: str

    @property
    def name(self) -> str:
        return f"{self.repository}:{self.tag}"

    @property
    def dangling(self) -> bool:
        return self.repository in ("", "<none>") or self.tag in ("", "<none>")


@dataclass
class DockerContainer:
    id: str
    name: str
    image: str
    state: str
    status: str

    @property
    def running(self) -> bool:
        return self.state == "running"


@dataclass
class DockerVolume:
    name: str
    driver: str
    mountpoint: str = ""


@dataclass
class DockerSummaryRow:
    kind: str
    total: str
    active: str
    size: str
    reclaimable: str


_SIZE_RE = re.compile(r"([0-9]+(?:\.[0-9]+)?)\s*([kKmMgGtTpPeE]?i?B)")


def parse_docker_size(text: str) -> int:
    """Convert Docker's human sizes ("77.8MB", "1.2GB", "512kB") to bytes."""
    if not text:
        return 0
    match = _SIZE_RE.search(str(text))
    if not match:
        return 0
    value = float(match.group(1))
    unit = match.group(2)
    base = 1024 if "i" in unit else 1000
    prefix = unit[0].upper()
    power = {"B": 0, "K": 1, "M": 2, "G": 3, "T": 4, "P": 5, "E": 6}.get(prefix, 0)
    return int(value * (base ** power))


def _json_lines(text: str) -> list[dict]:
    rows = []
    for line in (text or "").splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            row = json.loads(line)
        except ValueError:
            continue
        if isinstance(row, dict):
            rows.append(row)
    return rows


def parse_images(text: str) -> list[DockerImage]:
    images = [
        DockerImage(
            id=str(row.get("ID") or ""),
            repository=str(row.get("Repository") or "<none>"),
            tag=str(row.get("Tag") or "<none>"),
            size=parse_docker_size(str(row.get("Size") or "")),
            created=str(row.get("CreatedAt") or row.get("CreatedSince") or ""),
        )
        for row in _json_lines(text)
    ]
    images.sort(key=lambda image: (image.dangling, image.repository.lower(), image.tag.lower()))
    return images


def parse_containers(text: str) -> list[DockerContainer]:
    containers = [
        DockerContainer(
            id=str(row.get("ID") or ""),
            name=str(row.get("Names") or row.get("Name") or ""),
            image=str(row.get("Image") or ""),
            state=str(row.get("State") or "").lower(),
            status=str(row.get("Status") or ""),
        )
        for row in _json_lines(text)
    ]
    containers.sort(key=lambda c: (not c.running, c.name.lower()))
    return containers


def parse_volumes(text: str) -> list[DockerVolume]:
    volumes = [
        DockerVolume(
            name=str(row.get("Name") or ""),
            driver=str(row.get("Driver") or "local"),
            mountpoint=str(row.get("Mountpoint") or ""),
        )
        for row in _json_lines(text)
    ]
    volumes.sort(key=lambda volume: volume.name.lower())
    return volumes


def parse_volume_inspect(text: str) -> dict[str, tuple[str, str]]:
    """Parse ``docker volume inspect --format '{{.Name}}\\t{{.Driver}}\\t{{.Mountpoint}}'``."""
    details: dict[str, tuple[str, str]] = {}
    for line in (text or "").splitlines():
        parts = line.split("\t")
        if len(parts) >= 3 and parts[0]:
            details[parts[0]] = (parts[1], parts[2])
    return details


def parse_summary(text: str) -> list[DockerSummaryRow]:
    return [
        DockerSummaryRow(
            kind=str(row.get("Type") or ""),
            total=str(row.get("TotalCount") or ""),
            active=str(row.get("Active") or ""),
            size=str(row.get("Size") or ""),
            reclaimable=str(row.get("Reclaimable") or ""),
        )
        for row in _json_lines(text)
    ]


def permission_problem(text: str) -> bool:
    lowered = (text or "").lower()
    return (
        "permission denied" in lowered
        or "cannot connect to the docker daemon" in lowered
        or "is the docker daemon running" in lowered
    )


def docker_available() -> bool:
    return shutil.which("docker") is not None


def pkexec_available() -> bool:
    return shutil.which("pkexec") is not None


class DockerRunner:
    """Run docker commands, optionally through pkexec for the daemon socket."""

    def __init__(self, use_pkexec: bool = False):
        self.use_pkexec = use_pkexec

    def base_command(self) -> list[str]:
        if self.use_pkexec:
            return ["pkexec", "docker"]
        return ["docker"]

    def run(self, args, timeout: int = 300) -> DockerResult:
        command = self.base_command() + [str(a) for a in args]
        try:
            result = subprocess.run(
                command,
                capture_output=True,
                text=True,
                timeout=timeout,
            )
        except FileNotFoundError:
            return DockerResult(False, "", "docker (or pkexec) is not installed", 127)
        except subprocess.TimeoutExpired:
            return DockerResult(False, "", f"command timed out after {timeout}s", 124)
        except OSError as exc:
            return DockerResult(False, "", str(exc), 1)
        return DockerResult(
            result.returncode == 0,
            result.stdout,
            result.stderr,
            result.returncode,
        )

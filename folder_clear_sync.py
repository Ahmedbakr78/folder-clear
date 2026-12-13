"""Optional Matrix device sync for Folder Clear.

This talks to the Matrix client-server API directly with ``urllib`` - no
third-party packages.  It needs a Matrix account, an access token and a room;
the Sync dialog in the app stores them in
``~/.config/folder-clear/matrix.json`` with mode 600.

What it does
------------
* Long-polls ``/sync`` for real-time events in one room.
* Shares files through the Matrix media repository (upload/download,
  SHA-256 verified on the receiving side).
* Sends activity notes (folder opened, action performed) between devices.

Limitations (honest ones)
-------------------------
* No end-to-end encryption: use an unencrypted private room.  E2EE needs a
  crypto stack that this app does not include.
* Delivery speed is bounded by the homeserver and the network - the UI
  itself updates instantly when an event arrives.
* Files are limited by the homeserver's media size limit.
"""

from __future__ import annotations

import hashlib
import json
import os
import tempfile
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
from dataclasses import dataclass
from typing import Callable, Optional

import folder_clear_core as core

FILE_EVENT = "com.folderclear.file"
ACTIVITY_EVENT = "com.folderclear.activity"
SYNC_EVENT_TYPES = (FILE_EVENT, ACTIVITY_EVENT, "m.room.message")


class MatrixError(Exception):
    """A failed Matrix request."""

    def __init__(self, message: str, status: Optional[int] = None, errcode: Optional[str] = None):
        super().__init__(message)
        self.status = status
        self.errcode = errcode


# ---------------------------------------------------------------------------
# Pure helpers (unit tested)
# ---------------------------------------------------------------------------


def normalize_homeserver(url: str) -> str:
    url = (url or "").strip().rstrip("/")
    if not url:
        raise ValueError("homeserver URL is empty")
    if not url.startswith(("http://", "https://")):
        url = "https://" + url
    return url


def mxc_parts(mxc: str) -> tuple[str, str]:
    if not mxc.startswith("mxc://"):
        raise ValueError(f"not a Matrix media URI: {mxc}")
    server, _, media_id = mxc[len("mxc://") :].partition("/")
    if not server or not media_id:
        raise ValueError(f"incomplete Matrix media URI: {mxc}")
    return server, media_id


def mxc_to_path(mxc: str, endpoint: str = "v3") -> str:
    server, media_id = mxc_parts(mxc)
    server = urllib.parse.quote(server, safe="")
    media_id = urllib.parse.quote(media_id, safe="")
    if endpoint == "v1":
        return f"/_matrix/client/v1/media/download/{server}/{media_id}"
    return f"/_matrix/media/v3/download/{server}/{media_id}"


def mxc_to_http(mxc: str, homeserver: str, endpoint: str = "v3") -> str:
    return normalize_homeserver(homeserver) + mxc_to_path(mxc, endpoint)


def sanitize_filename(name: str) -> str:
    name = os.path.basename((name or "file").replace("\x00", "_")).strip()
    if name in ("", ".", ".."):
        name = "file"
    return name


def unique_destination(directory: str, name: str) -> str:
    candidate = os.path.join(directory, sanitize_filename(name))
    base, extension = os.path.splitext(candidate)
    index = 2
    while os.path.lexists(candidate):
        candidate = f"{base} ({index}){extension}"
        index += 1
    return candidate


def build_file_event(
    filename: str,
    size: int,
    sha256: str,
    mxc: str,
    sender: str = "",
    device_id: str = "",
) -> dict:
    return {
        "filename": sanitize_filename(filename),
        "size": int(size),
        "sha256": sha256,
        "mxc": mxc,
        "sender": sender,
        "device_id": device_id,
        "ts": int(time.time()),
    }


def parse_sync_events(sync: dict, room_id: str) -> list[dict]:
    """Extract relevant events for *room_id* from a /sync response."""
    events: list[dict] = []
    rooms = (sync or {}).get("rooms", {}).get("join", {})
    room = rooms.get(room_id)
    if not room:
        return events
    for chunk_name in ("timeline", "state"):
        chunk = (room.get(chunk_name) or {}).get("events") or []
        for event in chunk:
            if isinstance(event, dict) and event.get("type") in SYNC_EVENT_TYPES:
                events.append(event)
    return events


def describe_event(event: dict) -> str:
    event_type = event.get("type", "")
    content = event.get("content") or {}
    if event_type == FILE_EVENT:
        try:
            size = int(content.get("size") or 0)
        except (TypeError, ValueError):
            size = 0
        return (
            f"File shared: {content.get('filename', '?')} "
            f"({core.human_size(size)})"
        )
    if event_type == ACTIVITY_EVENT:
        return f"Activity: {content.get('action', '')} {content.get('path', '')}".strip()
    if event_type == "m.room.message":
        return f"Message: {content.get('body', '')}"
    return f"{event_type}: {content}"


# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------


def config_path() -> str:
    return os.path.join(core.config_dir(), "matrix.json")


@dataclass
class MatrixConfig:
    homeserver: str = ""
    access_token: str = ""
    user_id: str = ""
    room_id: str = ""
    since: str = ""
    auto_download: bool = True
    download_dir: str = ""

    def __post_init__(self):
        if not self.download_dir:
            self.download_dir = os.path.join(
                core.user_home(), "Downloads", "FolderClearSync"
            )

    def to_dict(self) -> dict:
        return {
            "homeserver": self.homeserver,
            "access_token": self.access_token,
            "user_id": self.user_id,
            "room_id": self.room_id,
            "since": self.since,
            "auto_download": self.auto_download,
            "download_dir": self.download_dir,
        }

    @classmethod
    def from_dict(cls, data: dict) -> "MatrixConfig":
        data = data if isinstance(data, dict) else {}
        return cls(
            homeserver=str(data.get("homeserver") or ""),
            access_token=str(data.get("access_token") or ""),
            user_id=str(data.get("user_id") or ""),
            room_id=str(data.get("room_id") or ""),
            since=str(data.get("since") or ""),
            auto_download=bool(data.get("auto_download", True)),
            download_dir=str(data.get("download_dir") or ""),
        )


def load_config(path: Optional[str] = None) -> MatrixConfig:
    path = path or config_path()
    try:
        with open(path, "r", encoding="utf-8") as handle:
            return MatrixConfig.from_dict(json.load(handle))
    except (OSError, ValueError):
        return MatrixConfig()


def save_config(config: MatrixConfig, path: Optional[str] = None) -> None:
    path = path or config_path()
    os.makedirs(os.path.dirname(path), exist_ok=True)
    payload = json.dumps(config.to_dict(), indent=2).encode("utf-8")
    temporary = f"{path}.{os.getpid()}.{threading.get_ident()}.tmp"
    descriptor = os.open(
        temporary, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600
    )
    with os.fdopen(descriptor, "wb") as handle:
        handle.write(payload)
    os.replace(temporary, path)
    try:
        os.chmod(path, 0o600)
    except OSError:
        pass


# ---------------------------------------------------------------------------
# Matrix client
# ---------------------------------------------------------------------------


class MatrixClient:
    def __init__(self, homeserver: str, access_token: str, timeout: float = 60):
        self.homeserver = normalize_homeserver(homeserver)
        self.access_token = (access_token or "").strip()
        if not self.access_token:
            raise ValueError("an access token is required")
        self.timeout = timeout
        self.user_id = ""
        self.device_id = ""

    # -- HTTP ----------------------------------------------------------

    def _request(
        self,
        method: str,
        path: str,
        body: Optional[dict] = None,
        query: Optional[dict] = None,
        raw: bool = False,
        timeout: Optional[float] = None,
        body_data: Optional[bytes] = None,
        content_type: Optional[str] = None,
    ):
        url = self.homeserver + path
        if query:
            url += ("&" if "?" in url else "?") + urllib.parse.urlencode(query)
        headers = {"Authorization": f"Bearer {self.access_token}"}
        data = None
        if body_data is not None:
            data = body_data
            headers["Content-Type"] = content_type or "application/octet-stream"
        elif body is not None:
            data = json.dumps(body).encode("utf-8")
            headers["Content-Type"] = "application/json"
        request = urllib.request.Request(url, data=data, headers=headers, method=method)
        try:
            with urllib.request.urlopen(request, timeout=timeout or self.timeout) as response:
                payload = response.read()
        except urllib.error.HTTPError as exc:
            try:
                error = json.loads(exc.read().decode("utf-8", "replace"))
            except Exception:
                error = {}
            raise MatrixError(
                error.get("error") or f"HTTP {exc.code}",
                status=exc.code,
                errcode=error.get("errcode"),
            ) from None
        except urllib.error.URLError as exc:
            raise MatrixError(f"cannot reach {self.homeserver}: {exc.reason}") from None
        if raw:
            return payload
        if not payload:
            return {}
        try:
            return json.loads(payload)
        except ValueError:
            raise MatrixError("the server returned invalid JSON") from None

    # -- API -----------------------------------------------------------

    def whoami(self) -> dict:
        data = self._request("GET", "/_matrix/client/v3/account/whoami")
        self.user_id = data.get("user_id", "")
        self.device_id = data.get("device_id", "")
        return data

    def resolve_room_id(self, room: str) -> str:
        room = (room or "").strip()
        if room.startswith("!"):
            return room
        if room.startswith("#"):
            alias = urllib.parse.quote(room, safe="")
            data = self._request(
                "GET", f"/_matrix/client/v3/directory/room/{alias}"
            )
            return data.get("room_id", "")
        raise ValueError("the room must be a room ID (!abc:server) or alias (#name:server)")

    def join_room(self, room: str) -> str:
        encoded = urllib.parse.quote(room, safe="")
        data = self._request("POST", f"/_matrix/client/v3/join/{encoded}")
        return data.get("room_id", "")

    def sync(
        self,
        since: Optional[str] = None,
        timeout_ms: int = 30000,
        room_id: Optional[str] = None,
    ) -> dict:
        query = {"timeout": str(timeout_ms)}
        if since:
            query["since"] = since
        if room_id:
            query["filter"] = json.dumps({"room": {"rooms": [room_id]}})
        return self._request(
            "GET",
            "/_matrix/client/v3/sync",
            query=query,
            timeout=max(30, timeout_ms // 1000 + 30),
        )

    def send_event(self, room_id: str, event_type: str, content: dict) -> dict:
        txn = uuid.uuid4().hex
        path = (
            f"/_matrix/client/v3/rooms/{urllib.parse.quote(room_id, safe='')}"
            f"/send/{urllib.parse.quote(event_type, safe='')}/{txn}"
        )
        return self._request("PUT", path, body=content)

    def upload_file(self, path: str, filename: Optional[str] = None) -> str:
        filename = filename or os.path.basename(path)
        with open(path, "rb") as handle:
            payload = handle.read()
        query = urllib.parse.urlencode({"filename": filename})
        mime = core.guess_mime_type(path)
        errors = []
        for endpoint in ("/_matrix/media/v3/upload", "/_matrix/client/v1/media/upload"):
            try:
                data = self._request(
                    "POST",
                    endpoint + "?" + query,
                    body_data=payload,
                    content_type=mime,
                    timeout=300,
                )
                if isinstance(data, dict) and data.get("content_uri"):
                    return data["content_uri"]
            except MatrixError as exc:
                errors.append(f"{endpoint}: {exc}")
        raise MatrixError("upload failed: " + "; ".join(errors))

    def download_media(
        self,
        mxc: str,
        destination: str,
        expected_sha256: Optional[str] = None,
    ) -> str:
        os.makedirs(os.path.dirname(destination) or ".", exist_ok=True)
        errors = []
        for endpoint in ("v1", "v3"):
            try:
                payload = self._request(
                    "GET", mxc_to_path(mxc, endpoint), raw=True, timeout=300
                )
            except MatrixError as exc:
                errors.append(str(exc))
                continue
            digest = hashlib.sha256(payload).hexdigest()
            if expected_sha256 and digest != expected_sha256:
                raise MatrixError("checksum mismatch - the file was not saved")
            temporary = destination + ".part"
            with open(temporary, "wb") as handle:
                handle.write(payload)
            os.replace(temporary, destination)
            return destination
        raise MatrixError("download failed: " + "; ".join(errors))


# ---------------------------------------------------------------------------
# Background sync service
# ---------------------------------------------------------------------------


class MatrixSyncService(threading.Thread):
    """Long-poll one Matrix room and dispatch Folder Clear events."""

    def __init__(
        self,
        client: MatrixClient,
        room_id: str,
        since: str = "",
        on_event: Optional[Callable[[str], None]] = None,
        on_status: Optional[Callable[[str], None]] = None,
        on_file: Optional[Callable[[str, dict], None]] = None,
        auto_download: bool = True,
        download_dir: str = "",
        save_since: Optional[Callable[[str], None]] = None,
    ):
        super().__init__(daemon=True, name="folder-clear-matrix")
        self.client = client
        self.room_id = room_id
        self.since = since
        self.on_event = on_event
        self.on_status = on_status
        self.on_file = on_file
        self.auto_download = auto_download
        self.download_dir = download_dir or os.path.join(
            core.user_home(), "Downloads", "FolderClearSync"
        )
        self.save_since = save_since
        self._stop_event = threading.Event()
        self._seen: set[str] = set()

    def stop(self) -> None:
        self._stop_event.set()

    def _status(self, message: str) -> None:
        if self.on_status:
            try:
                self.on_status(message)
            except Exception:
                pass

    def _emit(self, message: str) -> None:
        if self.on_event:
            try:
                self.on_event(message)
            except Exception:
                pass

    def run(self) -> None:
        self._status("Connected - waiting for events...")
        while not self._stop_event.is_set():
            try:
                sync = self.client.sync(
                    since=self.since or None, timeout_ms=30000, room_id=self.room_id
                )
            except MatrixError as exc:
                if self._stop_event.is_set():
                    break
                self._status(f"Sync error: {exc} - retrying in 5 s")
                self._stop_event.wait(5)
                continue
            next_batch = sync.get("next_batch")
            if next_batch:
                self.since = next_batch
                if self.save_since:
                    try:
                        self.save_since(next_batch)
                    except Exception:
                        pass
            for event in parse_sync_events(sync, self.room_id):
                event_id = event.get("event_id", "")
                if event_id and event_id in self._seen:
                    continue
                if event_id:
                    self._seen.add(event_id)
                    if len(self._seen) > 800:
                        self._seen = set(list(self._seen)[-400:])
                self._handle(event)
        self._status("Disconnected")

    def _handle(self, event: dict) -> None:
        content = event.get("content") or {}
        if event.get("type") != FILE_EVENT:
            self._emit(describe_event(event))
            return
        self._emit(describe_event(event))
        if not self.auto_download:
            return
        if content.get("device_id") and content.get("device_id") == self.client.device_id:
            return  # our own upload coming back
        mxc = content.get("mxc")
        if not mxc:
            return
        filename = sanitize_filename(content.get("filename", "file"))
        try:
            destination = unique_destination(self.download_dir, filename)
            self._status(f"Downloading {filename}...")
            self.client.download_media(
                mxc, destination, expected_sha256=content.get("sha256")
            )
        except (MatrixError, OSError, ValueError) as exc:
            self._status(f"Download failed: {exc}")
            return
        self._status(f"Received {filename}")
        if self.on_file:
            try:
                self.on_file(destination, content)
            except Exception:
                pass


def send_paths(
    client: MatrixClient,
    room_id: str,
    paths,
    on_status: Optional[Callable[[str], None]] = None,
    stop_event: Optional[threading.Event] = None,
) -> list[str]:
    """Upload files (folders become a tar.gz) and announce them in the room."""
    sent: list[str] = []

    def status(message: str) -> None:
        if on_status:
            on_status(message)

    for path in paths:
        if stop_event is not None and stop_event.is_set():
            break
        temporary = None
        try:
            if os.path.isdir(path) and not os.path.islink(path):
                base = os.path.basename(path.rstrip("/")) or "folder"
                temporary = os.path.join(
                    tempfile.gettempdir(), f"{base}-{uuid.uuid4().hex[:8]}.tar.gz"
                )
                core.create_archive([path], temporary, "tar.gz")
                upload_path = temporary
                filename = base + ".tar.gz"
            else:
                upload_path = path
                filename = os.path.basename(path)
            size = os.path.getsize(upload_path)
            status(f"Uploading {filename} ({core.human_size(size)})...")
            digest = core.hash_file(upload_path)
            mxc = client.upload_file(upload_path, filename)
            content = build_file_event(
                filename,
                size,
                digest,
                mxc,
                sender=client.user_id,
                device_id=client.device_id,
            )
            client.send_event(room_id, FILE_EVENT, content)
            sent.append(filename)
            status(f"Sent {filename}")
        except (MatrixError, OSError, ValueError) as exc:
            status(f"Failed to send {path}: {exc}")
        finally:
            if temporary:
                try:
                    os.unlink(temporary)
                except OSError:
                    pass
    return sent


def send_activity(
    client: MatrixClient,
    room_id: str,
    action: str,
    path: str = "",
) -> None:
    client.send_event(
        room_id,
        ACTIVITY_EVENT,
        {
            "action": action,
            "path": path,
            "sender": client.user_id,
            "device_id": client.device_id,
            "ts": int(time.time()),
        },
    )

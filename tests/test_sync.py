#!/usr/bin/env python3
"""Tests for the optional Matrix sync engine (no network needed)."""

import os
import stat
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import folder_clear_sync as sync


class PureHelperTests(unittest.TestCase):
    def test_normalize_homeserver(self):
        self.assertEqual(sync.normalize_homeserver("matrix.org/"), "https://matrix.org")
        self.assertEqual(
            sync.normalize_homeserver("http://localhost:8008"), "http://localhost:8008"
        )
        with self.assertRaises(ValueError):
            sync.normalize_homeserver("  ")

    def test_mxc_urls(self):
        mxc = "mxc://matrix.org/AbCdEf123"
        self.assertEqual(sync.mxc_parts(mxc), ("matrix.org", "AbCdEf123"))
        self.assertIn(
            "/_matrix/media/v3/download/matrix.org/AbCdEf123", sync.mxc_to_path(mxc)
        )
        self.assertIn(
            "/_matrix/client/v1/media/download/matrix.org/AbCdEf123",
            sync.mxc_to_path(mxc, "v1"),
        )
        self.assertEqual(
            sync.mxc_to_http(mxc, "https://matrix.org"),
            "https://matrix.org/_matrix/media/v3/download/matrix.org/AbCdEf123",
        )
        with self.assertRaises(ValueError):
            sync.mxc_parts("https://example.com/file")

    def test_sanitize_and_unique(self):
        self.assertEqual(sync.sanitize_filename("../../etc/passwd"), "passwd")
        self.assertEqual(sync.sanitize_filename(".."), "file")
        with tempfile.TemporaryDirectory() as directory:
            first = sync.unique_destination(directory, "a.txt")
            self.assertEqual(os.path.basename(first), "a.txt")
            open(first, "w").close()
            second = sync.unique_destination(directory, "a.txt")
            self.assertEqual(os.path.basename(second), "a (2).txt")

    def test_build_file_event(self):
        event = sync.build_file_event("../x.txt", 12, "abc", "mxc://s/m", "u", "D")
        self.assertEqual(event["filename"], "x.txt")
        self.assertEqual(event["size"], 12)
        self.assertEqual(event["sha256"], "abc")
        self.assertIn("ts", event)

    def test_parse_sync_events(self):
        response = {
            "rooms": {
                "join": {
                    "!r:hs": {
                        "timeline": {
                            "events": [
                                {"type": sync.FILE_EVENT, "event_id": "1", "content": {}},
                                {"type": "m.room.member", "event_id": "2", "content": {}},
                                {"type": "m.room.message", "event_id": "3", "content": {"body": "hi"}},
                            ]
                        }
                    }
                }
            }
        }
        events = sync.parse_sync_events(response, "!r:hs")
        self.assertEqual([e["event_id"] for e in events], ["1", "3"])
        self.assertEqual(sync.parse_sync_events({}, "!r:hs"), [])

    def test_describe_event(self):
        text = sync.describe_event(
            {"type": sync.FILE_EVENT, "content": {"filename": "a.bin", "size": 2048}}
        )
        self.assertIn("a.bin", text)
        self.assertIn("2 KB", text)


class ConfigTests(unittest.TestCase):
    def test_roundtrip_and_permissions(self):
        with tempfile.TemporaryDirectory() as directory:
            path = os.path.join(directory, "cfg", "matrix.json")
            config = sync.MatrixConfig(
                homeserver="https://matrix.org",
                access_token="secret-token",
                room_id="!r:hs",
                auto_download=False,
            )
            sync.save_config(config, path)
            loaded = sync.load_config(path)
            self.assertEqual(loaded.access_token, "secret-token")
            self.assertEqual(loaded.room_id, "!r:hs")
            self.assertFalse(loaded.auto_download)
            self.assertEqual(stat.S_IMODE(os.stat(path).st_mode), 0o600)
            with open(path, "w") as handle:
                handle.write("{broken")
            self.assertEqual(sync.load_config(path).room_id, "")

    def test_default_download_dir(self):
        config = sync.MatrixConfig()
        self.assertTrue(config.download_dir.endswith("FolderClearSync"))


class FakeClient:
    def __init__(self):
        self.user_id = "@me:hs"
        self.device_id = "MYDEVICE"
        self.uploaded = []
        self.events = []
        self.downloaded = []

    def upload_file(self, path, filename=None):
        self.uploaded.append((path, filename))
        return "mxc://hs/media1"

    def send_event(self, room_id, event_type, content):
        self.events.append((room_id, event_type, content))
        return {"event_id": "x"}

    def download_media(self, mxc, destination, expected_sha256=None):
        self.downloaded.append((mxc, destination, expected_sha256))
        with open(destination, "wb") as handle:
            handle.write(b"data")
        return destination


class BehaviorTests(unittest.TestCase):
    def test_send_paths(self):
        with tempfile.NamedTemporaryFile(delete=False) as handle:
            handle.write(b"payload")
            path = handle.name
        try:
            client = FakeClient()
            status = []
            sent = sync.send_paths(client, "!r:hs", [path], on_status=status.append)
            self.assertEqual(sent, [os.path.basename(path)])
            self.assertEqual(len(client.events), 1)
            room, event_type, content = client.events[0]
            self.assertEqual(room, "!r:hs")
            self.assertEqual(event_type, sync.FILE_EVENT)
            self.assertEqual(content["mxc"], "mxc://hs/media1")
            self.assertEqual(content["device_id"], "MYDEVICE")
            self.assertTrue(any("Uploading" in s for s in status))
        finally:
            os.unlink(path)

    def test_service_skips_own_uploads(self):
        client = FakeClient()
        received = []
        service = sync.MatrixSyncService(
            client,
            "!r:hs",
            on_event=received.append,
            on_file=lambda path, content: received.append(path),
            auto_download=True,
        )
        own = {
            "type": sync.FILE_EVENT,
            "content": {
                "filename": "mine.txt",
                "mxc": "mxc://hs/mine",
                "device_id": "MYDEVICE",
                "size": 1,
            },
        }
        service._handle(own)
        self.assertEqual(client.downloaded, [])
        other = {
            "type": sync.FILE_EVENT,
            "content": {
                "filename": "theirs.txt",
                "mxc": "mxc://hs/theirs",
                "device_id": "OTHER",
                "size": 1,
            },
        }
        with tempfile.TemporaryDirectory() as directory:
            service.download_dir = directory
            service._handle(other)
            self.assertEqual(len(client.downloaded), 1)


if __name__ == "__main__":
    unittest.main(verbosity=2)

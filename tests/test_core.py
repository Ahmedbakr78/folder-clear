#!/usr/bin/env python3
"""Head-less tests for folder_clear_core (no GTK required)."""

import os
import stat
import sys
import tempfile
import threading
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import folder_clear_core as core


class TempTree(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory(prefix="folder-clear-test-")
        self.root = self._tmp.name

    def tearDown(self):
        self._tmp.cleanup()

    def make(self, rel, content=b"", mode=None):
        path = os.path.join(self.root, rel)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "wb") as fh:
            fh.write(content)
        if mode is not None:
            os.chmod(path, mode)
        return path


class HumanSizeTests(unittest.TestCase):
    def test_units(self):
        self.assertEqual(core.human_size(0), "0 B")
        self.assertEqual(core.human_size(1023), "1023 B")
        self.assertEqual(core.human_size(1024), "1 KB")
        self.assertEqual(core.human_size(1536), "1.5 KB")
        self.assertEqual(core.human_size(10 * 1024 * 1024), "10 MB")
        self.assertEqual(core.human_size(150 * 1024**3), "150 GB")
        self.assertEqual(core.human_size(3 * 1024**4), "3 TB")

    def test_invalid(self):
        self.assertEqual(core.human_size(-5), "-")
        self.assertEqual(core.human_size(None), "-")


class PathSafetyTests(TempTree):
    def test_protected_roots(self):
        for path in ("/", "/usr", "/etc", "/home", "/boot", "/proc", "/var"):
            self.assertTrue(core.is_protected(path), path)
        self.assertTrue(core.is_protected(core.user_home()))
        self.assertTrue(core.is_protected(os.path.join(core.user_home(), ".ssh")))
        self.assertTrue(core.is_protected(os.path.join(core.user_home(), "Documents")))

    def test_allowed_paths(self):
        self.assertFalse(core.is_protected("/usr/share/doc"))
        self.assertFalse(core.is_protected(os.path.join(core.user_home(), "Downloads", "x")))
        self.assertFalse(core.is_protected(self.root))

    def test_inside_home(self):
        self.assertTrue(core.is_inside_home(core.user_home()))
        self.assertTrue(core.is_inside_home(os.path.join(core.user_home(), "a", "b")))
        self.assertFalse(core.is_inside_home("/etc"))
        # prefix must be a real path boundary
        self.assertFalse(core.is_inside_home(core.user_home() + "-other"))


class ListingTests(TempTree):
    def test_list_and_info(self):
        self.make("b.txt", b"hello")
        os.makedirs(os.path.join(self.root, "adir"))
        os.symlink("/etc/hostname", os.path.join(self.root, "link"))
        entries = {e.name: e for e in core.list_dir(self.root)}
        self.assertEqual(entries["b.txt"].kind, "file")
        self.assertEqual(entries["b.txt"].size, 5)
        self.assertEqual(entries["adir"].kind, "dir")
        self.assertEqual(entries["link"].kind, "link")
        self.assertEqual(entries["link"].target, "/etc/hostname")
        self.assertTrue(entries["adir"].mode_str.startswith("d"))

    def test_hidden_filter(self):
        self.make(".hidden", b"x")
        self.make("visible", b"y")
        names = [e.name for e in core.list_dir(self.root, show_hidden=False)]
        self.assertEqual(names, ["visible"])

    def test_sort_folders_first(self):
        self.make("z.txt")
        os.makedirs(os.path.join(self.root, "a_dir"))
        entries = core.sort_entries(core.list_dir(self.root))
        self.assertEqual(entries[0].name, "a_dir")


class ScanTests(TempTree):
    def test_scan_sizes_and_children(self):
        self.make("a/f1.bin", b"x" * 100)
        self.make("a/sub/f2.bin", b"y" * 200)
        self.make("b.bin", b"z" * 50)
        result = core.scan_path(self.root)
        self.assertIn(os.path.join(self.root, "a"), result.children)
        # includes directory inode sizes, like du
        self.assertGreaterEqual(result.children[os.path.join(self.root, "a")], 300)
        self.assertEqual(result.children[os.path.join(self.root, "b.bin")], 50)
        self.assertGreaterEqual(result.size, 350)
        self.assertEqual(result.files, 3)

    def test_scan_file(self):
        p = self.make("one.bin", b"12345")
        result = core.scan_path(p)
        self.assertEqual(result.size, 5)
        self.assertEqual(result.files, 1)

    def test_symlink_not_followed(self):
        outside = tempfile.mkdtemp(prefix="folder-clear-outside-")
        try:
            with open(os.path.join(outside, "big"), "wb") as fh:
                fh.write(b"q" * 4096)
            os.symlink(outside, os.path.join(self.root, "linkdir"))
            result = core.scan_path(self.root)
            # only the symlink inode itself is counted, not the 4 KiB target
            self.assertLess(result.size, 4096)
        finally:
            import shutil

            shutil.rmtree(outside, ignore_errors=True)

    def test_scan_streams_children(self):
        self.make("a/f", b"x" * 10)
        self.make("b/f", b"y" * 20)
        seen = []
        result = core.scan_path(self.root, on_child=lambda p, s: seen.append((p, s)))
        self.assertEqual(len(seen), 2)
        self.assertEqual(dict(seen)[os.path.join(self.root, "a")], result.children[os.path.join(self.root, "a")])

    def test_pseudo_paths_skipped(self):
        self.make("real/file", b"x" * 10)
        os.makedirs(os.path.join(self.root, "fake"))
        self.make("fake/file", b"y" * 99)
        pseudo = (os.path.join(self.root, "fake"),)
        result = core.scan_path(self.root, pseudo=pseudo)
        self.assertNotIn(os.path.join(self.root, "fake"), result.children)

    def test_cancel(self):
        self.make("many/f", b"x")
        event = threading.Event()
        event.set()
        with self.assertRaises(core.ScanCancelled):
            core.scan_path(self.root, stop_event=event)

    def test_count_tree(self):
        self.make("d/1", b"x" * 8)
        self.make("d/2", b"y" * 8)
        files, dirs, size = core.count_tree(self.root)
        self.assertEqual(files, 2)
        self.assertEqual(dirs, 1)
        self.assertGreaterEqual(size, 16)


class SearchTests(TempTree):
    def test_search(self):
        self.make("alpha/readme.md", b"a")
        self.make("beta/notes.txt", b"b")
        self.make("gamma/README-old.md", b"c")
        results = core.search_tree(self.root, "readme")
        names = sorted(os.path.basename(p) for p in results)
        self.assertEqual(names, ["README-old.md", "readme.md"])

    def test_search_limit_and_empty(self):
        for i in range(10):
            self.make(f"match-{i}.txt")
        self.assertEqual(len(core.search_tree(self.root, "match", limit=4)), 4)
        self.assertEqual(core.search_tree(self.root, "   "), [])


class ScannerTests(TempTree):
    def test_threaded_scanner_cache(self):
        self.make("x/y", b"z" * 64)
        scanner = core.SizeScanner(workers=2)
        event = threading.Event()
        got = []
        done = threading.Event()

        def cb(result):
            got.append(result)
            done.set()

        scanner.submit(self.root, event, cb)
        self.assertTrue(done.wait(10))
        self.assertEqual(len(got), 1)
        self.assertEqual(len(got[0].children), 1)
        # second submit hits the cache and calls back immediately
        got2 = []
        scanner.submit(self.root, event, got2.append)
        self.assertEqual(len(got2), 1)
        self.assertGreaterEqual(scanner.known_size(os.path.join(self.root, "x")), 64)
        scanner.shutdown()


class MountTests(unittest.TestCase):
    def test_read_mounts_fake(self):
        content = (
            "/dev/sda1 / ext4 rw 0 0\n"
            "proc /proc proc rw 0 0\n"
            "/dev/sdb1 /media/My\\040Disk ext4 rw 0 0\n"
            "tmpfs /run tmpfs rw 0 0\n"
        )
        with tempfile.NamedTemporaryFile("w", suffix=".mounts", delete=False) as fh:
            fh.write(content)
            name = fh.name
        try:
            mounts = core.read_mounts(name)
        finally:
            os.unlink(name)
        self.assertEqual(len(mounts), 4)
        self.assertEqual(mounts[2].mountpoint, "/media/My Disk")
        pseudo = core.pseudo_mountpoints(mounts)
        self.assertIn("/proc", pseudo)
        self.assertNotIn("/run", pseudo)
        self.assertTrue(core.is_pseudo_path("/proc/1/fd", pseudo))
        self.assertFalse(core.is_pseudo_path("/process", pseudo))
        self.assertEqual(core.real_mountpoints(mounts)[0], "/")

    def test_system_mounts_do_not_crash(self):
        mounts = core.read_mounts()
        core.pseudo_mountpoints(mounts)

    def test_noise_mountpoints(self):
        self.assertTrue(
            core.is_noise_mountpoint(
                "/var/lib/docker/rootfs/overlayfs/3b7038eb3e44ef85aefe935fce69253afcbbc2c3f6886905fbb5a341f9fd29507"
            )
        )
        self.assertTrue(core.is_noise_mountpoint("/run/user/1000/gvfs"))
        self.assertTrue(core.is_noise_mountpoint("/snap/firefox/1234"))
        self.assertTrue(core.is_noise_mountpoint("/var/lib/containerd/io.containerd.snapshotter"))
        # an exact mount at a container data root is a real drive
        self.assertFalse(core.is_noise_mountpoint("/var/lib/docker"))
        self.assertFalse(core.is_noise_mountpoint("/boot/efi"))
        self.assertFalse(core.is_noise_mountpoint("/media/ahmed/USB"))

    def test_pseudo_path_ancestor_lookup(self):
        pseudo = frozenset({"/mnt/usb", "/proc"})
        self.assertTrue(core.is_pseudo_path("/mnt/usb/photos/a.jpg", pseudo))
        self.assertTrue(core.is_pseudo_path("/proc/1/fd", pseudo))
        self.assertFalse(core.is_pseudo_path("/mnt/usb2/photos", pseudo))
        self.assertFalse(core.is_pseudo_path("/", pseudo))
        self.assertFalse(core.is_pseudo_path("/tmp", frozenset()))

    def test_network_filesystems(self):
        self.assertTrue(core.is_network_fs("nfs4"))
        self.assertTrue(core.is_network_fs("fuse.sshfs"))
        self.assertFalse(core.is_network_fs("ext4"))
        self.assertFalse(core.is_network_fs("tmpfs"))


class ReportTests(TempTree):
    def test_reports(self):
        self.make("one/two.txt", b"abc")
        rows = core.report_rows(core.list_dir(os.path.join(self.root, "one")))
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["name"], "two.txt")
        self.assertEqual(rows[0]["size_bytes"], 3)
        as_json = core.rows_to_json(rows, {"root": self.root})
        self.assertIn('"entries"', as_json)
        self.assertIn("two.txt", as_json)
        as_csv = core.rows_to_csv(rows)
        self.assertTrue(as_csv.startswith("path,name,type"))
        as_md = core.rows_to_markdown(rows)
        self.assertIn("| two.txt |", as_md)


class SettingsTests(TempTree):
    def test_roundtrip(self):
        path = os.path.join(self.root, "cfg", "settings.json")
        self.assertEqual(core.load_settings(path)["theme"], "dark")
        data = core.load_settings(path)
        data["theme"] = "light"
        data["last_path"] = "/var"
        self.assertTrue(core.save_settings(data, path))
        loaded = core.load_settings(path)
        self.assertEqual(loaded["theme"], "light")
        self.assertEqual(loaded["last_path"], "/var")
        # unknown keys are ignored, corrupt files fall back to defaults
        with open(path, "w") as fh:
            fh.write("{not json")
        self.assertEqual(core.load_settings(path)["theme"], "dark")


class V2ToolboxTests(TempTree):
    def test_hash_file(self):
        import hashlib as hl
        path = self.make("data.bin", b"folder clear" * 1000)
        self.assertEqual(core.hash_file(path), hl.sha256(b"folder clear" * 1000).hexdigest())
        self.assertEqual(core.hash_file(path, "md5"), hl.md5(b"folder clear" * 1000).hexdigest())

    def test_find_duplicates(self):
        a = self.make("a/one.txt", b"same content")
        b = self.make("b/two.txt", b"same content")
        self.make("c/other.txt", b"different!")
        groups = core.find_duplicates(self.root)
        self.assertEqual(len(groups), 1)
        self.assertEqual(groups[0].paths, sorted([a, b]))
        self.assertEqual(groups[0].wasted, groups[0].size)
        # hard links are not reported as duplicates
        os.link(b, os.path.join(self.root, "b", "hard.txt"))
        self.assertEqual(len(core.find_duplicates(self.root)), 1)
        # min size filter
        self.assertEqual(core.find_duplicates(self.root, min_size=10**9), [])

    def test_find_duplicates_cancel(self):
        self.make("x/1", b"abc")
        self.make("x/2", b"abc")
        event = threading.Event()
        event.set()
        with self.assertRaises(core.ScanCancelled):
            core.find_duplicates(self.root, stop_event=event)

    def test_empty_dirs(self):
        os.makedirs(os.path.join(self.root, "a", "b", "c"))
        os.makedirs(os.path.join(self.root, "keep"))
        self.make("keep/file.txt")
        empties = core.find_empty_dirs(self.root)
        self.assertEqual(
            empties,
            [
                os.path.join(self.root, "a", "b", "c"),
                os.path.join(self.root, "a", "b"),
                os.path.join(self.root, "a"),
            ],
        )
        self.assertNotIn(self.root, empties)

    def test_large_files(self):
        self.make("small", b"x")
        self.make("big", b"y" * 5000)
        self.make("bigger", b"z" * 9000)
        found = core.find_large_files(self.root, min_bytes=1000, limit=1)
        self.assertEqual(len(found), 1)
        self.assertEqual(os.path.basename(found[0][0]), "bigger")

    def test_archive_roundtrip(self):
        self.make("src/a.txt", b"hello")
        self.make("src/nested/b.txt", b"world")
        for fmt, suffix in (("tar.gz", ".tar.gz"), ("zip", ".zip")):
            destination = os.path.join(self.root, "out" + suffix)
            core.create_archive([os.path.join(self.root, "src")], destination, fmt=fmt)
            self.assertTrue(os.path.isfile(destination))
            extracted = os.path.join(self.root, "extracted-" + fmt.replace(".", "-"))
            count = core.extract_archive(destination, extracted)
            self.assertEqual(count, 2)
            self.assertTrue(
                os.path.isfile(os.path.join(extracted, "src", "nested", "b.txt"))
            )

    def test_archive_traversal_blocked(self):
        import zipfile
        evil = os.path.join(self.root, "evil.zip")
        with zipfile.ZipFile(evil, "w") as archive:
            archive.writestr("../escape.txt", b"nope")
        with self.assertRaises(ValueError):
            core.extract_archive(evil, os.path.join(self.root, "safe"))

    def test_archive_inside_source_refused(self):
        source = os.path.join(self.root, "folder")
        os.makedirs(source)
        with self.assertRaises(ValueError):
            core.create_archive([source], os.path.join(source, "x.tar.gz"))

    def _fake_trash(self):
        base = os.path.join(self.root, "Trash")
        os.makedirs(os.path.join(base, "files"))
        os.makedirs(os.path.join(base, "info"))
        item = os.path.join(base, "files", "old.txt")
        with open(item, "w") as fh:
            fh.write("content")
        with open(os.path.join(base, "info", "old.txt.trashinfo"), "w") as fh:
            fh.write(
                "[Trash Info]\nPath="
                + urllib_quote(os.path.join(self.root, "original", "old.txt"))
                + "\nDeletionDate=2026-01-02T03:04:05\n"
            )
        return base

    def test_trash_list_restore(self):
        base = self._fake_trash()
        items = core.list_trash_items(base)
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0].name, "old.txt")
        self.assertTrue(items[0].original.endswith("original/old.txt"))
        restored = core.restore_trash_item(items[0])
        self.assertTrue(os.path.isfile(restored))
        self.assertEqual(core.list_trash_items(base), [])
        # restoring twice fails cleanly
        with self.assertRaises(FileNotFoundError):
            core.restore_trash_item(items[0])

    def test_trash_restore_conflict_renames(self):
        base = self._fake_trash()
        item = core.list_trash_items(base)[0]
        os.makedirs(os.path.dirname(item.original))
        with open(item.original, "w") as fh:
            fh.write("existing")
        restored = core.restore_trash_item(item)
        self.assertNotEqual(restored, item.original)
        self.assertIn("restored", restored)

    def test_empty_trash(self):
        base = self._fake_trash()
        self.assertEqual(core.empty_trash(base), 1)
        self.assertEqual(core.list_trash_items(base), [])
        self.assertEqual(os.listdir(os.path.join(base, "files")), [])

    def test_empty_trash_keeps_info_when_payload_survives(self):
        base = self._fake_trash()
        files_dir = os.path.join(base, "files")
        os.chmod(files_dir, 0o500)
        try:
            removed = core.empty_trash(base)
            self.assertEqual(removed, 0)
            self.assertTrue(
                os.path.exists(os.path.join(base, "info", "old.txt.trashinfo"))
            )
        finally:
            os.chmod(files_dir, 0o700)

    def test_zip_keeps_empty_dirs(self):
        os.makedirs(os.path.join(self.root, "src", "empty"))
        self.make("src/full.txt", b"x")
        destination = os.path.join(self.root, "out.zip")
        core.create_archive([os.path.join(self.root, "src")], destination, "zip")
        extracted = os.path.join(self.root, "extracted")
        core.extract_archive(destination, extracted)
        self.assertTrue(os.path.isdir(os.path.join(extracted, "src", "empty")))
        self.assertTrue(os.path.isfile(os.path.join(extracted, "src", "full.txt")))

    def test_preview(self):
        text = self.make("t.txt", b"hello world")
        content, truncated, binary = core.read_text_preview(text)
        self.assertEqual(content, "hello world")
        self.assertFalse(truncated)
        self.assertFalse(binary)
        blob = self.make("b.bin", b"\x00\x01\x02")
        self.assertTrue(core.read_text_preview(blob)[2])
        big = self.make("big.txt", b"x" * 500)
        _content, truncated, _binary = core.read_text_preview(big, max_bytes=100)
        self.assertTrue(truncated)

    def test_search_modes(self):
        self.make("one/photo.png")
        self.make("two/notes.txt")
        self.assertEqual(len(core.search_tree(self.root, "*.png", mode="glob")), 1)
        self.assertEqual(len(core.search_tree(self.root, r"^photo\.", mode="regex")), 1)
        with self.assertRaises(Exception):
            core.search_tree(self.root, "([", mode="regex")

    def test_inotify_watcher(self):
        received = threading.Event()
        watcher = core.InotifyWatcher(self.root, received.set, debounce=0.1)
        watcher.start()
        try:
            self.assertTrue(watcher.ready.wait(5), "inotify watch was not installed")
            self.make("new-file.txt", b"x")
            self.assertTrue(received.wait(5), "inotify callback was not fired")
        finally:
            watcher.stop()
            watcher.join(2)

    def test_system_info(self):
        info = core.system_info()
        for key in ("user", "host", "kernel", "home", "mounts"):
            self.assertIn(key, info)
        self.assertIsInstance(info["mounts"], list)


class V2ReportSettingsTests(TempTree):
    def test_markdown_escapes_pipes(self):
        path = self.make("a|b.txt")
        rows = core.report_rows([core.path_info(path)])
        markdown = core.rows_to_markdown(rows)
        self.assertIn("\\|", markdown)

    def test_default_settings_keys(self):
        for key in ("theme", "dry_run", "show_inspector", "show_hidden", "last_path"):
            self.assertIn(key, core.DEFAULT_SETTINGS)


# small helper used by the Trash tests
def urllib_quote(path: str) -> str:
    import urllib.parse as up
    return up.quote(path)


if __name__ == "__main__":
    unittest.main(verbosity=2)

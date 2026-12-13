#!/usr/bin/env python3
"""Folder Clear - entry point.

Launches the GTK interface, or the lightweight Zenity fallback when GTK is
not available, after parsing the command line options.
"""

from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys

import folder_clear_core as core


def parse_args(argv=None):
    parser = argparse.ArgumentParser(
        prog="folder-clear",
        description=(
            "Scan, inspect and control folders across the whole Linux system: "
            "parallel size scanning, multi-select, trash/permanent delete, move, "
            "copy, rename, permissions, pkexec elevation, dry-run and reports."
        ),
        epilog="Run without arguments to open the graphical interface.",
    )
    parser.add_argument(
        "path",
        nargs="?",
        default=None,
        help="Folder to open (default: last used folder, or /)",
    )
    theme = parser.add_mutually_exclusive_group()
    theme.add_argument("--light", action="store_true", help="Force the light theme")
    theme.add_argument("--dark", action="store_true", help="Force the dark theme")
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Simulate every action without changing anything on disk",
    )
    parser.add_argument(
        "--zenity",
        action="store_true",
        help="Use the lightweight Zenity fallback instead of the GTK window",
    )
    parser.add_argument(
        "--version",
        action="version",
        version=f"{core.APP_NAME} {core.APP_VERSION}",
    )
    return parser.parse_args(argv)


# ---------------------------------------------------------------------------
# Zenity fallback
# ---------------------------------------------------------------------------


def _zenity(*args: str, input_text: str | None = None):
    try:
        return subprocess.run(
            ["zenity", *args], input=input_text, capture_output=True, text=True
        )
    except OSError:
        return None


def _zenity_info(text: str):
    _zenity("--info", "--title=Folder Clear", f"--text={_escape_markup(text)}", "--width=520")


def _zenity_error(text: str):
    _zenity("--error", "--title=Folder Clear", f"--text={_escape_markup(text)}", "--width=520")


def _escape_markup(text: str) -> str:
    """Zenity --text is Pango markup; keep arbitrary paths safe."""
    return text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def _delete_zenity(path: str, use_trash: bool, dry_run: bool) -> str:
    if core.is_protected(path):
        return f"BLOCKED (protected): {path}"
    needs_root = core.path_needs_root(path)
    if use_trash and needs_root:
        return f"Trash is not available for system paths, skipped: {path}"
    if dry_run:
        if use_trash:
            return f"[dry-run] gio trash -- {path}"
        return f"[dry-run] {'(admin) ' if needs_root else ''}rm -rf -- {path}"
    if use_trash and not needs_root:
        result = subprocess.run(["gio", "trash", "--", path], capture_output=True, text=True)
        if result.returncode == 0:
            return f"Trashed: {path}"
        return f"FAILED trash: {path}: {result.stderr.strip()}"
    if needs_root:
        if shutil.which("pkexec") is None:
            return f"Needs administrator, skipped: {path}"
        result = subprocess.run(["pkexec", "rm", "-rf", "--", path])
        return f"{'Deleted' if result.returncode == 0 else 'FAILED'}: {path}"
    try:
        if os.path.isdir(path) and not os.path.islink(path):
            shutil.rmtree(path)
        else:
            os.unlink(path)
        return f"Deleted: {path}"
    except OSError as exc:
        return f"FAILED: {path}: {exc}"


def run_zenity_mode(options) -> int:
    if shutil.which("zenity") is None:
        print("zenity is not installed; install it or use the GTK interface.", file=sys.stderr)
        return 1

    settings = core.load_settings()
    folder = core.normalize_path(
        os.path.expanduser(options.path or settings.get("last_path") or "/")
    )
    while True:
        if not os.path.isdir(folder):
            folder = core.user_home()
        try:
            entries = core.sort_entries(core.list_dir(folder))
        except OSError as exc:
            entries = []
            _zenity_error(f"Cannot open folder: {exc}")

        rows: list[str] = [
            "FALSE",
            "Open another folder...",
            "",
            "FOLDER",
            "FALSE",
            ".. (parent folder)",
            "",
            "PARENT",
        ]
        for info in entries:
            size = "" if info.is_dir else core.human_size(info.size)
            rows += ["FALSE", info.name, size, info.path]

        result = _zenity(
            "--list",
            "--checklist",
            "--title=Folder Clear",
            f"--text={_escape_markup(folder)}"
            + ("\nSelect items to manage:" if entries else "\nThis folder is empty."),
            "--column=Select",
            "--column=Name",
            "--column=Size",
            "--column=Path",
            "--hide-column=4",
            "--separator=\n",
            "--width=900",
            "--height=560",
            *rows,
        )
        if result is None or result.returncode != 0:
            settings["last_path"] = folder
            core.save_settings(settings)
            return 0
        selected = []
        open_parent = False
        open_other = False
        for line in result.stdout.splitlines():
            parts = line.split("|")
            if len(parts) < 4 or parts[0] != "TRUE":
                continue
            if parts[3] == "PARENT":
                open_parent = True
            elif parts[3] == "FOLDER":
                open_other = True
            elif parts[3]:
                selected.append(parts[3])
        if open_parent:
            folder = os.path.dirname(folder) or "/"
        if open_other:
            next_folder = _zenity(
                "--file-selection",
                "--directory",
                "--title=Open a folder",
            )
            if next_folder is not None and next_folder.returncode == 0:
                folder = next_folder.stdout.strip()
            continue
        if not selected:
            continue

        action = _zenity(
            "--list",
            "--radiolist",
            "--title=Folder Clear",
            f"--text={_escape_markup(f'{len(selected)} item(s) selected:')}",
            "--column=Select",
            "--column=Action",
            "--print-column=2",
            "TRUE",
            "Move to Trash",
            "FALSE",
            "Delete Permanently",
        )
        if action is None or action.returncode != 0:
            continue
        action_name = action.stdout.strip() or "Delete Permanently"
        use_trash = action_name == "Move to Trash"

        question = _zenity(
            "--question",
            "--title=Folder Clear",
            f"--text={_escape_markup(action_name + f': {len(selected)} item(s)?')}"
            + ("\n\nDry run is active - nothing will change." if options.dry_run else ""),
            "--ok-label=Continue",
            "--cancel-label=Cancel",
        )
        if question is None or question.returncode != 0:
            continue

        lines = [_delete_zenity(path, use_trash, options.dry_run) for path in selected]
        message = "\n".join(lines)
        core.append_action_log(
            f"Zenity {action_name}: " + ", ".join(selected)
        )
        if options.dry_run:
            _zenity(
                "--text-info",
                "--title=Folder Clear - dry run",
                "--width=760",
                "--height=420",
                input_text=message,
            )
        else:
            _zenity_info(message[:4000])


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------


def main(argv=None) -> int:
    options = parse_args(argv)
    if options.zenity:
        return run_zenity_mode(options)
    try:
        import gi

        gi.require_version("Gtk", "3.0")
    except (ImportError, ValueError):
        print(
            "Folder Clear needs GTK 3 and PyGObject for the graphical interface.\n"
            "Ubuntu/Debian:  sudo apt install python3-gi gir1.2-gtk-3.0\n"
            "Or run with --zenity for the lightweight fallback.",
            file=sys.stderr,
        )
        return 1
    from folder_clear_gui import run_gui

    return run_gui(options)


if __name__ == "__main__":
    sys.exit(main())

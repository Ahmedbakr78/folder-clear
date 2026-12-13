#!/usr/bin/env python3
"""Folder Clear - GTK 3 interface.

A full-system folder browser, scanner and file controller in the spirit of
linux-app-deleter, but built for exploring and managing the whole Linux
filesystem instead of uninstalling apps.

Runs on plain PyGObject + GTK 3 (no pip dependencies).
"""

from __future__ import annotations

import errno
import os
import shlex
import shutil
import stat
import subprocess
import sys
import threading
import time

import gi

gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
gi.require_version("GdkPixbuf", "2.0")

from gi.repository import (  # noqa: E402
    Gdk,
    GdkPixbuf,
    Gio,
    GLib,
    GObject,
    Gtk,
    Pango,
)

import folder_clear_core as core  # noqa: E402
import folder_clear_docker as docker_tools  # noqa: E402
import folder_clear_sync as matrix_sync  # noqa: E402

# ---------------------------------------------------------------------------
# Model columns
# ---------------------------------------------------------------------------

(
    COL_CHECKED,
    COL_NAME,
    COL_PATH,
    COL_KIND,
    COL_SIZE,
    COL_PERMS,
    COL_OWNER,
    COL_GROUP,
    COL_MTIME,
    COL_ICON,
) = range(10)

MODEL_TYPES = (
    GObject.TYPE_BOOLEAN,
    GObject.TYPE_STRING,
    GObject.TYPE_STRING,
    GObject.TYPE_STRING,
    GObject.TYPE_INT64,
    GObject.TYPE_STRING,
    GObject.TYPE_STRING,
    GObject.TYPE_STRING,
    GObject.TYPE_STRING,
    GObject.TYPE_STRING,
)

DUMMY_ROW = (False, "", "", "", 0, "", "", "", "", "")

(SC_ICON, SC_NAME, SC_PATH, SC_TYPE, SC_SIZE, SC_MTIME) = range(6)
SEARCH_TYPES = (
    GObject.TYPE_STRING,
    GObject.TYPE_STRING,
    GObject.TYPE_STRING,
    GObject.TYPE_STRING,
    GObject.TYPE_INT64,
    GObject.TYPE_STRING,
)

SEARCH_LIMIT = 5000

TERMINALS = (
    ("ptyxis", ("ptyxis", "--new-window", "--working-directory")),
    ("kgx", ("kgx", "--working-directory")),
    ("gnome-terminal", ("gnome-terminal", "--working-directory")),
    ("konsole", ("konsole", "--workdir")),
    ("xfce4-terminal", ("xfce4-terminal", "--working-directory")),
    ("alacritty", ("alacritty", "--working-directory")),
    ("kitty", ("kitty", "--directory")),
    ("x-terminal-emulator", ("x-terminal-emulator",)),
)

# ---------------------------------------------------------------------------
# Themes
# ---------------------------------------------------------------------------

LIGHT_CSS = """
decoration {
    border-radius: 14px;
    box-shadow: 0 18px 48px rgba(0, 0, 0, 0.28), 0 0 0 1px rgba(0, 0, 0, 0.08);
}
window, .background {
    background-color: #f6f5f3;
    color: #1d1d20;
}
headerbar {
    background-image: none;
    background-color: #ffffff;
    color: #1d1d20;
    box-shadow: none;
    border-bottom: 1px solid rgba(0, 0, 0, 0.07);
    min-height: 48px;
    border-radius: 14px 14px 0 0;
}
headerbar:backdrop { color: #8a8681; }
headerbar button { border-radius: 10px; }
.toolbar {
    background-color: #ffffff;
    border-bottom: 1px solid rgba(0, 0, 0, 0.06);
    padding: 6px 10px;
}
.toolbar button { padding: 4px 9px; border-radius: 9px; }
.sidebar { background-color: #efedeb; }
.sidebar row {
    border-radius: 10px;
    padding: 6px 8px;
    margin: 1px 8px;
}
.sidebar row:hover { background-color: rgba(0, 0, 0, 0.05); }
.sidebar row:selected {
    background-color: #d7e6ff;
    color: #12356b;
}
.section-title {
    font-size: 10px;
    font-weight: bold;
    color: #8b8680;
    margin: 12px 14px 3px 14px;
}
.statbar {
    background-color: #ffffff;
    border-top: 1px solid rgba(0, 0, 0, 0.07);
    padding: 4px 10px;
    font-size: 11px;
}
.dim { color: #77736e; }
.small { font-size: 11px; }
.mono { font-family: monospace; }
treeview.view {
    background-color: #ffffff;
    color: #1d1d20;
}
treeview.view:hover { background-color: #f4f7fd; }
treeview.view:selected { background-color: #d7e6ff; color: #12356b; }
treeview.view:selected:focus { background-color: #c8dbff; }
treeview header button {
    background-image: none;
    background-color: #fbfaf9;
    border-radius: 0;
    border-bottom: 1px solid rgba(0, 0, 0, 0.07);
    padding: 5px 6px;
    font-size: 11px;
    font-weight: bold;
    color: #6f6b66;
}
.inspector {
    background-color: #ffffff;
    border-left: 1px solid rgba(0, 0, 0, 0.07);
}
.inspector .name { font-size: 15px; font-weight: bold; }
.inspector .path { font-size: 11px; color: #6f6b66; }
.inspector .key { color: #8b8680; font-size: 11px; }
.inspector .value { font-size: 11px; }
.pill {
    border-radius: 999px;
    padding: 2px 9px;
    background-color: #e9e6e3;
    font-size: 10px;
}
.danger {
    background-image: none;
    background-color: #d64541;
    color: #ffffff;
    border-color: transparent;
}
.danger:hover { background-color: #bf3a36; }
.warning-label { color: #b03a2e; }
entry { border-radius: 9px; }
button { border-radius: 9px; }
menu {
    border-radius: 10px;
    padding: 4px;
}
menuitem {
    border-radius: 7px;
    padding: 4px 8px;
}
tooltip { border-radius: 8px; }
scrollbar {
    background-color: transparent;
    border: none;
}
scrollbar slider {
    background-color: rgba(0, 0, 0, 0.18);
    border-radius: 999px;
    min-width: 4px;
    min-height: 32px;
    margin: 2px;
}
scrollbar slider:hover { background-color: rgba(0, 0, 0, 0.36); }
scrollbar button {
    min-width: 0;
    min-height: 0;
    padding: 0;
    border: none;
    background-image: none;
}
progressbar trough { min-height: 6px; border-radius: 3px; }
progressbar progress { min-height: 6px; border-radius: 3px; background-color: #2f6fed; }
textview { font-family: monospace; }
paned > separator {
    background-color: rgba(0, 0, 0, 0.05);
    min-width: 1px;
    min-height: 1px;
}
.empty-title { font-size: 16px; font-weight: bold; }
.empty-state { background-color: #ffffff; }
"""

DARK_CSS = """
decoration {
    border-radius: 14px;
    box-shadow: 0 18px 48px rgba(0, 0, 0, 0.55), 0 0 0 1px rgba(255, 255, 255, 0.06);
}
window, .background {
    background-color: #151518;
    color: #f0efed;
}
headerbar {
    background-image: none;
    background-color: #1e1e22;
    color: #f0efed;
    box-shadow: none;
    border-bottom: 1px solid rgba(255, 255, 255, 0.08);
    min-height: 48px;
    border-radius: 14px 14px 0 0;
}
headerbar:backdrop { color: #9d9994; }
headerbar button { border-radius: 10px; }
.toolbar {
    background-color: #1e1e22;
    border-bottom: 1px solid rgba(255, 255, 255, 0.07);
    padding: 6px 10px;
}
.toolbar button { padding: 4px 9px; border-radius: 9px; }
.sidebar { background-color: #1a1a1e; }
.sidebar row {
    border-radius: 10px;
    padding: 6px 8px;
    margin: 1px 8px;
}
.sidebar row:hover { background-color: rgba(255, 255, 255, 0.06); }
.sidebar row:selected {
    background-color: #2a4a7a;
    color: #ffffff;
}
.section-title {
    font-size: 10px;
    font-weight: bold;
    color: #9d9994;
    margin: 12px 14px 3px 14px;
}
.statbar {
    background-color: #1e1e22;
    border-top: 1px solid rgba(255, 255, 255, 0.07);
    padding: 4px 10px;
    font-size: 11px;
}
.dim { color: #9d9994; }
.small { font-size: 11px; }
.mono { font-family: monospace; }
treeview.view {
    background-color: #1c1c20;
    color: #f0efed;
}
treeview.view:hover { background-color: #24242a; }
treeview.view:selected { background-color: #2a4a7a; color: #ffffff; }
treeview.view:selected:focus { background-color: #33588e; }
treeview header button {
    background-image: none;
    background-color: #202024;
    border-radius: 0;
    border-bottom: 1px solid rgba(255, 255, 255, 0.08);
    padding: 5px 6px;
    font-size: 11px;
    font-weight: bold;
    color: #a9a5a0;
}
.inspector {
    background-color: #1e1e22;
    border-left: 1px solid rgba(255, 255, 255, 0.08);
}
.inspector .name { font-size: 15px; font-weight: bold; }
.inspector .path { font-size: 11px; color: #a9a5a0; }
.inspector .key { color: #9d9994; font-size: 11px; }
.inspector .value { font-size: 11px; }
.pill {
    border-radius: 999px;
    padding: 2px 9px;
    background-color: #34343a;
    font-size: 10px;
}
.danger {
    background-image: none;
    background-color: #c04742;
    color: #ffffff;
    border-color: transparent;
}
.danger:hover { background-color: #a83b37; }
.warning-label { color: #ff8a80; }
entry { border-radius: 9px; }
button { border-radius: 9px; }
menu {
    border-radius: 10px;
    padding: 4px;
}
menuitem {
    border-radius: 7px;
    padding: 4px 8px;
}
tooltip { border-radius: 8px; }
scrollbar {
    background-color: transparent;
    border: none;
}
scrollbar slider {
    background-color: rgba(255, 255, 255, 0.18);
    border-radius: 999px;
    min-width: 4px;
    min-height: 32px;
    margin: 2px;
}
scrollbar slider:hover { background-color: rgba(255, 255, 255, 0.36); }
scrollbar button {
    min-width: 0;
    min-height: 0;
    padding: 0;
    border: none;
    background-image: none;
}
progressbar trough { min-height: 6px; border-radius: 3px; }
progressbar progress { min-height: 6px; border-radius: 3px; background-color: #6ea2ff; }
textview { font-family: monospace; }
paned > separator {
    background-color: rgba(255, 255, 255, 0.05);
    min-width: 1px;
    min-height: 1px;
}
.empty-title { font-size: 16px; font-weight: bold; }
.empty-state { background-color: #1c1c20; }
"""

# ---------------------------------------------------------------------------
# Small widget helpers
# ---------------------------------------------------------------------------


def make_label(
    text: str = "",
    xalign: float = 0.0,
    dim: bool = False,
    wrap: bool = False,
    selectable: bool = False,
    ellipsize=None,
) -> Gtk.Label:
    label = Gtk.Label(label=text)
    label.set_xalign(xalign)
    if dim:
        label.get_style_context().add_class("dim")
    if wrap:
        label.set_line_wrap(True)
    if selectable:
        label.set_selectable(True)
    if ellipsize is not None:
        label.set_ellipsize(ellipsize)
    return label


def make_button(
    label: str | None = None,
    icon: str | None = None,
    tooltip: str | None = None,
    style: str | None = None,
) -> Gtk.Button:
    button = Gtk.Button()
    if icon is not None:
        button.set_image(Gtk.Image.new_from_icon_name(icon, Gtk.IconSize.BUTTON))
        button.set_always_show_image(True)
    if label is not None:
        button.set_label(label)
    if tooltip:
        button.set_tooltip_text(tooltip)
    if style:
        button.get_style_context().add_class(style)
    return button


def make_menu_item(label: str, icon: str | None = None) -> Gtk.MenuItem:
    if icon:
        item = Gtk.ImageMenuItem.new_with_label(label)
        item.set_image(
            Gtk.Image.new_from_icon_name(
                _icon_or(icon, "folder-symbolic"), Gtk.IconSize.MENU
            )
        )
        item.set_always_show_image(True)
        return item
    return Gtk.MenuItem(label=label)


# ---------------------------------------------------------------------------
# Dialogs
# ---------------------------------------------------------------------------


class PromptDialog(Gtk.Dialog):
    """Simple modal text prompt."""

    def __init__(self, parent, title: str, message: str, initial: str = ""):
        super().__init__()
        self.set_title(title)
        self.set_transient_for(parent)
        self.set_modal(True)
        self.add_button("Cancel", Gtk.ResponseType.CANCEL)
        self.add_button("OK", Gtk.ResponseType.OK)
        self.set_default_response(Gtk.ResponseType.OK)
        box = self.get_content_area()
        box.set_spacing(8)
        box.set_border_width(14)
        label = make_label(message, wrap=True)
        box.pack_start(label, False, False, 0)
        self.entry = Gtk.Entry()
        self.entry.set_text(initial)
        self.entry.set_activates_default(True)
        self.entry.select_region(0, -1)
        box.pack_start(self.entry, False, False, 0)
        self.show_all()

    def get_text(self) -> str | None:
        try:
            if self.run() == Gtk.ResponseType.OK:
                return self.entry.get_text().strip()
            return None
        finally:
            self.destroy()


class ConfirmDeleteDialog(Gtk.Dialog):
    """Mandatory confirmation with per-item checkboxes and trash choice."""

    def __init__(self, parent, targets, sizes, dry_run: bool, prefer_trash: bool = True):
        super().__init__()
        self.set_title("Confirm Delete")
        self.set_transient_for(parent)
        self.set_modal(True)
        self.set_default_size(700, 500)
        self.add_button("Cancel", Gtk.ResponseType.CANCEL)
        self.add_button("Delete", Gtk.ResponseType.OK)
        self.set_default_response(Gtk.ResponseType.CANCEL)
        self._checks: list[tuple[Gtk.CheckButton, str]] = []

        content = self.get_content_area()
        content.set_spacing(10)
        content.set_border_width(14)

        total = sum(sizes.get(t, 0) for t in targets)
        heading = Gtk.Label()
        heading.set_xalign(0)
        heading.set_markup(f"<b>Do you want to delete {len(targets)} item(s)?</b>")
        content.pack_start(heading, False, False, 0)
        content.pack_start(
            make_label(f"Total known size: {core.human_size(total)}", dim=True),
            False,
            False,
            0,
        )
        if dry_run:
            note = Gtk.Label()
            note.set_xalign(0)
            note.set_markup("<i>Dry run is active - nothing will be changed.</i>")
            content.pack_start(note, False, False, 0)

        frame = Gtk.Frame()
        frame.set_label("Items to delete")
        scroll = Gtk.ScrolledWindow()
        scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        scroll.set_min_content_height(190)
        inner = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        inner.set_margin_start(8)
        inner.set_margin_end(8)
        inner.set_margin_top(6)
        inner.set_margin_bottom(6)
        for target in targets:
            row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
            check = Gtk.CheckButton()
            check.set_active(True)
            label = make_label(target, ellipsize=Pango.EllipsizeMode.MIDDLE)
            label.set_tooltip_text(target)
            size_label = make_label(core.human_size(sizes.get(target, 0)), xalign=1.0, dim=True)
            row.pack_start(check, False, False, 0)
            row.pack_start(label, True, True, 0)
            row.pack_end(size_label, False, False, 0)
            inner.pack_start(row, False, False, 0)
            self._checks.append((check, target))
        scroll.add(inner)
        frame.add(scroll)
        content.pack_start(frame, True, True, 0)

        choice_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        self._trash_radio = Gtk.RadioButton(label="Move to Trash (recoverable)")
        self._perm_radio = Gtk.RadioButton.new_with_label_from_widget(
            self._trash_radio, "Delete permanently"
        )
        can_trash = core.trash_available() and all(core.is_inside_home(t) for t in targets)
        if can_trash and prefer_trash:
            self._trash_radio.set_active(True)
        else:
            self._perm_radio.set_active(True)
            self._trash_radio.set_sensitive(False)
            self._trash_radio.set_tooltip_text(
                "Trash is only available for items inside your home folder"
                if core.trash_available()
                else "gio is not available on this system"
            )
        choice_box.pack_start(self._trash_radio, False, False, 0)
        choice_box.pack_start(self._perm_radio, False, False, 0)
        content.pack_start(choice_box, False, False, 0)

        dangerous = [t for t in targets if not core.is_inside_home(t)]
        if dangerous:
            warning = make_label(
                "Warning: you selected items outside your home folder or belonging to the system.",
                wrap=True,
            )
            warning.get_style_context().add_class("warning-label")
            content.pack_start(warning, False, False, 0)
            row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
            row.pack_start(
                make_label('Type "DELETE" to enable the Delete button:'), False, False, 0
            )
            self._danger_entry = Gtk.Entry()
            self._danger_entry.set_hexpand(True)
            row.pack_start(self._danger_entry, True, True, 0)
            content.pack_start(row, False, False, 0)
            ok_button = self.get_widget_for_response(Gtk.ResponseType.OK)
            ok_button.set_sensitive(False)

            def on_changed(entry):
                ok_button.set_sensitive(entry.get_text().strip() == "DELETE")

            self._danger_entry.connect("changed", on_changed)
        self.show_all()

    def get_plan(self) -> tuple[list[str], bool]:
        paths = [target for check, target in self._checks if check.get_active()]
        return paths, bool(self._trash_radio.get_active())


class ProgressDialog(Gtk.Dialog):
    """Modal log window for long running operations."""

    def __init__(self, parent, title: str):
        super().__init__()
        self.set_title(title)
        self.set_transient_for(parent)
        self.set_modal(True)
        self.set_default_size(680, 430)
        self.add_button("Close", Gtk.ResponseType.CLOSE)
        self._close = self.get_widget_for_response(Gtk.ResponseType.CLOSE)
        self._close.set_sensitive(False)
        box = self.get_content_area()
        box.set_spacing(8)
        box.set_border_width(12)
        self._bar = Gtk.ProgressBar()
        self._bar.set_pulse_step(0.06)
        box.pack_start(self._bar, False, False, 0)
        scroll = Gtk.ScrolledWindow()
        scroll.set_policy(Gtk.PolicyType.AUTOMATIC, Gtk.PolicyType.AUTOMATIC)
        self._view = Gtk.TextView()
        self._view.set_editable(False)
        self._view.set_cursor_visible(False)
        self._view.set_monospace(True)
        self._view.set_wrap_mode(Gtk.WrapMode.WORD_CHAR)
        scroll.add(self._view)
        box.pack_start(scroll, True, True, 0)
        self._buffer = self._view.get_buffer()
        self._finished = False
        self._pulse_id = GLib.timeout_add(120, self._pulse)
        self.connect("response", self._on_response)
        self.connect("delete-event", self._on_delete_event)
        self.show_all()

    def _on_delete_event(self, *_args):
        # Refuse to close the window while the worker is still running.
        return not self._finished

    def _pulse(self):
        if self._finished:
            self._pulse_id = 0
            return False
        self._bar.pulse()
        return True

    def log(self, message: str) -> None:
        self._buffer.insert(self._buffer.get_end_iter(), message + "\n")
        mark = self._buffer.create_mark(None, self._buffer.get_end_iter(), False)
        self._view.scroll_mark_onscreen(mark)

    def finish(self) -> None:
        if self._finished:
            return
        self._finished = True
        if self._pulse_id:
            GLib.source_remove(self._pulse_id)
            self._pulse_id = 0
        self._bar.set_fraction(1.0)
        self._close.set_sensitive(True)
        self.set_response_sensitive(Gtk.ResponseType.CLOSE, True)

    def _on_response(self, _dialog, _response):
        self.destroy()


class PermissionsDialog(Gtk.Dialog):
    """Edit mode bits plus owner/group of a single path."""

    def __init__(self, parent, info: core.EntryInfo):
        super().__init__()
        self.set_title("Permissions")
        self.set_transient_for(parent)
        self.set_modal(True)
        self.add_button("Cancel", Gtk.ResponseType.CANCEL)
        self.add_button("Apply", Gtk.ResponseType.OK)
        self.set_default_response(Gtk.ResponseType.OK)
        self._info = info
        self._mode = stat.S_IMODE(info.mode)
        self._updating = False

        box = self.get_content_area()
        box.set_spacing(10)
        box.set_border_width(14)

        title = make_label(info.path, ellipsize=Pango.EllipsizeMode.MIDDLE)
        title.set_tooltip_text(info.path)
        box.pack_start(title, False, False, 0)

        grid = Gtk.Grid(column_spacing=10, row_spacing=6)
        box.pack_start(grid, False, False, 0)
        grid.attach(Gtk.Label(label=""), 0, 0, 1, 1)
        for column, text in enumerate(("Read", "Write", "Execute"), start=1):
            header = Gtk.Label()
            header.set_markup(f"<b>{text}</b>")
            grid.attach(header, column, 0, 1, 1)
        self._bits: dict[tuple[int, int], Gtk.CheckButton] = {}
        for row, (name, shift) in enumerate(
            (("Owner", 6), ("Group", 3), ("Other", 0)), start=1
        ):
            label = make_label(name)
            grid.attach(label, 0, row, 1, 1)
            for column, bit in enumerate((4, 2, 1), start=1):
                check = Gtk.CheckButton()
                check.set_active(bool(self._mode & (bit << shift)))
                check.connect("toggled", self._on_bit_toggled)
                grid.attach(check, column, row, 1, 1)
                self._bits[(shift, bit)] = check

        octal_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        octal_row.pack_start(make_label("Octal mode:"), False, False, 0)
        self._octal = Gtk.Entry()
        self._octal.set_width_chars(6)
        self._octal.set_text(f"{self._mode:03o}")
        self._octal.connect("changed", self._on_octal_changed)
        octal_row.pack_start(self._octal, False, False, 0)
        box.pack_start(octal_row, False, False, 0)

        owner_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        owner_row.pack_start(make_label("Owner:"), False, False, 0)
        self._owner = Gtk.Entry()
        self._owner.set_text(info.owner)
        owner_row.pack_start(self._owner, True, True, 0)
        owner_row.pack_start(make_label("Group:"), False, False, 0)
        self._group = Gtk.Entry()
        self._group.set_text(info.group)
        owner_row.pack_start(self._group, True, True, 0)
        box.pack_start(owner_row, False, False, 0)

        self._recursive = None
        if info.is_dir:
            self._recursive = Gtk.CheckButton(
                label="Apply to everything inside this folder (recursive)"
            )
            box.pack_start(self._recursive, False, False, 0)

        note = Gtk.Label()
        note.set_xalign(0)
        note.set_markup("<i>Changing owner or group requires administrator rights.</i>")
        note.set_line_wrap(True)
        box.pack_start(note, False, False, 0)
        self.show_all()

    def is_recursive(self) -> bool:
        return self._recursive is not None and self._recursive.get_active()

    def _on_bit_toggled(self, _widget):
        if self._updating:
            return
        mode = 0
        for (shift, bit), check in self._bits.items():
            if check.get_active():
                mode |= bit << shift
        self._updating = True
        self._octal.set_text(f"{mode:03o}")
        self._updating = False

    def _on_octal_changed(self, entry):
        if self._updating:
            return
        try:
            mode = int(entry.get_text().strip(), 8)
        except ValueError:
            return
        if mode < 0 or mode > 0o7777:
            return
        self._updating = True
        for (shift, bit), check in self._bits.items():
            check.set_active(bool(mode & (bit << shift)))
        self._updating = False

    def get_values(self):
        try:
            mode = int(self._octal.get_text().strip(), 8)
        except ValueError:
            mode = None
        if mode is not None and (mode < 0 or mode > 0o7777):
            mode = None
        owner = self._owner.get_text().strip() or None
        group = self._group.get_text().strip() or None
        return mode, owner, group


class PropertiesDialog(Gtk.Dialog):
    """Read-only details for one path."""

    def __init__(self, parent, path: str, mountpoint: str):
        super().__init__()
        self.set_title("Properties")
        self.set_transient_for(parent)
        self.set_modal(True)
        self.set_default_size(640, 480)
        self.add_button("Close", Gtk.ResponseType.CLOSE)
        box = self.get_content_area()
        box.set_spacing(8)
        box.set_border_width(14)

        info = core.path_info(path)
        st = os.lstat(path)
        rows = [
            ("Path", path),
            ("Type", info.type_label),
            ("Size", f"{core.human_size(st.st_size)} ({st.st_size} bytes)"),
            ("Permissions", f"{info.mode_str}  ({stat.S_IMODE(st.st_mode):04o})"),
            ("Owner", f"{info.owner} ({st.st_uid})"),
            ("Group", f"{info.group} ({st.st_gid})"),
            ("Modified", core.format_time(st.st_mtime)),
            ("Accessed", core.format_time(st.st_atime)),
            ("Changed", core.format_time(st.st_ctime)),
            ("Inode", str(st.st_ino)),
            ("Hard links", str(st.st_nlink)),
            ("Device", str(st.st_dev)),
            ("Mount point", mountpoint),
            ("Symlink target", info.target or "-"),
        ]
        grid = Gtk.Grid(column_spacing=14, row_spacing=5)
        for row_index, (key, value) in enumerate(rows):
            key_label = make_label(key, dim=True)
            value_label = make_label(value, selectable=True, wrap=True)
            grid.attach(key_label, 0, row_index, 1, 1)
            grid.attach(value_label, 1, row_index, 1, 1)
        scroll = Gtk.ScrolledWindow()
        scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        scroll.add(grid)
        box.pack_start(scroll, True, True, 0)
        self.show_all()


# ---------------------------------------------------------------------------
# Feature catalog & shortcuts
# ---------------------------------------------------------------------------

FEATURE_CATALOG = (
    (
        "Browse & navigate",
        "folder-symbolic",
        (
            "Lazy full-filesystem tree: expand any folder, load only what you open",
            "Editable path bar, Places sidebar, real drives and mount points",
            "Back / forward history plus persistent bookmarks",
            "Recursive search: contains, glob (*.png) or regular expression",
            "Show/hide hidden files, sort by name, size or date",
            "Collapsible and resizable rounded sidebar with a responsive small-screen layout",
        ),
    ),
    (
        "Scan & inspect",
        "system-search-symbolic",
        (
            "4-worker parallel size scanner with progressive per-folder updates",
            "64-bit sizes, session cache and a Stop button for long scans",
            "Live folder watching (inotify) with silent reload",
            "Details inspector: type, size, items, permissions, owner, mount, target",
            "Properties dialog with inode, links, device and timestamps",
            "Disk usage for every filesystem in the sidebar",
        ),
    ),
    (
        "Full file control",
        "document-edit-symbolic",
        (
            "Multi-select with checkboxes or row selection",
            "Trash (recoverable) or permanent delete with mandatory confirmation",
            "Move, copy, rename and bulk rename with a live preview",
            "Create folders and files, edit permissions and ownership (recursively too)",
            "Compress to tar.gz / tar.xz / zip and extract safely",
            "SHA-256 / MD5 checksums for any file",
            "Preview and edit text files, view images",
            "Open in the default app, open a terminal, copy paths",
        ),
    ),
    (
        "Power tools",
        "applications-utilities-symbolic",
        (
            "Content search inside files (case, extension and size filters)",
            "Duplicate finder (size + content hash, hard-link aware)",
            "Empty-folder finder with one-click cleanup",
            "Big-file finder with adjustable minimum size",
            "Biggest-folders ranking from a single weighing pass",
            "File-type breakdown with per-extension size totals",
            "Old-file finder with age and minimum-size filters",
            "Junk finder: broken symlinks, sockets, pipes, device nodes, empty files",
            "Folder comparison: size, size + date, or content hash",
            "Mount manager with a safe unmount action",
            "Freedesktop Trash manager: restore or empty deleted files",
            "Docker manager: images, containers, volumes, build cache, prune",
            "Matrix device sync: share files and activity in real time (optional, experimental)",
            "System information: account, groups, kernel, distro, mounts",
            "Bookmark manager and JSON / CSV / Markdown report export",
            "CSV export from every tool result",
            "Zenity fallback for minimal systems without GTK",
        ),
    ),
    (
        "Safety",
        "security-high-symbolic",
        (
            "Critical roots are protected and can never be deleted as a whole",
            "Every destructive action asks for confirmation, Cancel is the default",
            'Typing "DELETE" is required outside your home folder',
            "Trash is the default whenever it is possible",
            "Dry-run mode and an audit log of every real action",
            "System paths only change through one pkexec prompt",
            "Symlinks are never followed while sizing or deleting",
        ),
    ),
    (
        "Interface",
        "preferences-desktop-theme-symbolic",
        (
            "Polished light and dark themes, switched instantly",
            "Rounded windows, cards and pill-shaped highlights",
            "Icons on every toolbar and menu action",
            "Ultra-thin overlay scrollbars that stay out of the way",
            "Silent reloads - no flicker or transition animations",
            "High-DPI friendly and keyboard driven",
        ),
    ),
)

SHORTCUTS = (
    ("Ctrl+F", "Focus search"),
    ("Ctrl+L", "Focus the path bar"),
    ("Ctrl+A", "Select every loaded item"),
    ("Space", "Toggle checkboxes on the selected rows"),
    ("Delete", "Trash the checked / selected items"),
    ("F2", "Rename one item"),
    ("F3", "Preview or edit the selected file"),
    ("F4", "Open a terminal in this folder"),
    ("F5", "Rescan (clears the size cache)"),
    ("F9", "Show / hide the sidebar"),
    ("Ctrl+D", "Bookmark this folder"),
    ("Ctrl+H", "Show / hide hidden files"),
    ("Alt+Left / Alt+Right", "Back / forward"),
    ("Alt+Up", "Parent folder"),
    ("Esc", "Stop the search / clear it"),
)


def _icon_or(*names: str) -> str:
    theme = Gtk.IconTheme.get_default()
    if theme is not None:
        for name in names:
            if theme.has_icon(name):
                return name
    return names[-1]


def _new_dialog(parent, title: str, width: int = 780, height: int = 580) -> Gtk.Dialog:
    dialog = Gtk.Dialog()
    dialog.set_title(title)
    dialog.set_transient_for(parent)
    dialog.set_modal(True)
    dialog.set_default_size(width, height)
    return dialog


def _dialog_box(dialog: Gtk.Dialog) -> Gtk.Box:
    box = dialog.get_content_area()
    box.set_spacing(10)
    box.set_border_width(14)
    return box


def _action_row(*widgets) -> Gtk.Box:
    row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
    for widget in widgets:
        row.pack_start(widget, False, False, 0)
    return row


def _info_grid(rows) -> Gtk.Grid:
    grid = Gtk.Grid(column_spacing=14, row_spacing=5)
    for index, (key, value) in enumerate(rows):
        key_label = make_label(key, dim=True)
        value_label = make_label(value, selectable=True, wrap=True)
        grid.attach(key_label, 0, index, 1, 1)
        grid.attach(value_label, 1, index, 1, 1)
    return grid


def _format_uptime(seconds: float) -> str:
    seconds = int(seconds)
    days, rest = divmod(seconds, 86400)
    hours, rest = divmod(rest, 3600)
    minutes = rest // 60
    parts = []
    if days:
        parts.append(f"{days} d")
    if hours:
        parts.append(f"{hours} h")
    parts.append(f"{minutes} min")
    return " ".join(parts)


# ---------------------------------------------------------------------------
# Extra tool dialogs
# ---------------------------------------------------------------------------


class FeaturesDialog(Gtk.Dialog):
    """The complete in-app feature list and keyboard shortcuts."""

    def __init__(self, parent):
        super().__init__()
        self.set_title("Features & Shortcuts")
        self.set_transient_for(parent)
        self.set_modal(True)
        self.set_default_size(860, 700)
        self.add_button("Close", Gtk.ResponseType.CLOSE)
        box = _dialog_box(self)

        scroll = Gtk.ScrolledWindow()
        scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        content = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        content.set_margin_end(8)

        for category, icon, items in FEATURE_CATALOG:
            header = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
            header.pack_start(
                Gtk.Image.new_from_icon_name(
                    _icon_or(icon, "folder-symbolic"), Gtk.IconSize.BUTTON
                ),
                False,
                False,
                0,
            )
            title = Gtk.Label()
            title.set_markup(f"<b>{GLib.markup_escape_text(category)}</b>")
            title.set_xalign(0)
            header.pack_start(title, False, False, 0)
            content.pack_start(header, False, False, 0)
            for item_text in items:
                row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
                dot = Gtk.Image.new_from_icon_name(
                    _icon_or("object-select-symbolic", "emblem-ok-symbolic"),
                    Gtk.IconSize.MENU,
                )
                row.pack_start(dot, False, False, 2)
                label = make_label(item_text, wrap=True)
                row.pack_start(label, True, True, 0)
                content.pack_start(row, False, False, 0)

        content.pack_start(Gtk.Separator(), False, False, 6)
        shortcuts_title = Gtk.Label()
        shortcuts_title.set_markup("<b>Keyboard shortcuts</b>")
        shortcuts_title.set_xalign(0)
        content.pack_start(shortcuts_title, False, False, 0)
        grid = Gtk.Grid(column_spacing=10, row_spacing=5)
        for row_index, (keys, action) in enumerate(SHORTCUTS):
            key_label = Gtk.Label(label=keys)
            key_label.get_style_context().add_class("pill")
            key_label.set_xalign(0)
            grid.attach(key_label, 0, row_index, 1, 1)
            grid.attach(make_label(action), 1, row_index, 1, 1)
        content.pack_start(grid, False, False, 0)
        content.pack_start(Gtk.Label(label=""), False, False, 0)

        scroll.add(content)
        box.pack_start(scroll, True, True, 0)
        self.show_all()


class SystemInfoDialog(Gtk.Dialog):
    """Account, machine and mount information - all real data."""

    def __init__(self, parent):
        super().__init__()
        self.set_title("System Information")
        self.set_transient_for(parent)
        self.set_modal(True)
        self.set_default_size(760, 620)
        self.add_button("Close", Gtk.ResponseType.CLOSE)
        box = _dialog_box(self)

        info = core.system_info()
        rows = (
            ("Account", f"{info['user']} (uid {info['uid']})"),
            ("Groups", ", ".join(info["groups"]) or "-"),
            ("Home", info["home"]),
            ("Shell", info["shell"] or "-"),
            ("Host name", info["host"]),
            ("Distribution", info["distro"]),
            ("Kernel", info["kernel"]),
            ("Architecture", info["arch"]),
            ("Python", info["python"]),
            ("Uptime", _format_uptime(info["uptime_seconds"])),
        )
        box.pack_start(_info_grid(rows), False, False, 0)
        box.pack_start(Gtk.Separator(), False, False, 6)

        mounts_title = Gtk.Label()
        mounts_title.set_markup("<b>Mounted filesystems</b>")
        mounts_title.set_xalign(0)
        box.pack_start(mounts_title, False, False, 0)

        store = Gtk.ListStore(str, str, str, str, str)
        tree = Gtk.TreeView(model=store)
        for index, title in enumerate(("Mount", "Type", "Size", "Used", "Free")):
            renderer = Gtk.CellRendererText()
            if index >= 2:
                renderer.set_property("xalign", 1.0)
            column = Gtk.TreeViewColumn(title, renderer, text=index)
            column.set_resizable(True)
            if index >= 2:
                column.set_alignment(1.0)
            tree.append_column(column)
        for mount in info["mounts"]:
            store.append(
                (
                    mount["mountpoint"],
                    mount["fstype"],
                    core.human_size(mount["total"]),
                    core.human_size(mount["used"]),
                    core.human_size(mount["free"]),
                )
            )
        scroll = Gtk.ScrolledWindow()
        scroll.set_policy(Gtk.PolicyType.AUTOMATIC, Gtk.PolicyType.AUTOMATIC)
        scroll.add(tree)
        box.pack_start(scroll, True, True, 0)

        copy_button = make_button(label="Copy Information", icon="edit-copy-symbolic")
        copy_button.connect("clicked", lambda _b: self._copy(info))
        box.pack_start(_action_row(copy_button), False, False, 0)
        self.show_all()

    def _copy(self, info):
        text = "\n".join(f"{key}: {value}" for key, value in info.items() if key != "mounts")
        clipboard = Gtk.Clipboard.get(Gdk.SELECTION_CLIPBOARD)
        clipboard.set_text(text, -1)
        clipboard.store()


class PreviewDialog(Gtk.Dialog):
    """Preview images or read/edit small text files."""

    def __init__(self, parent, path: str):
        super().__init__()
        self.path = path
        self.set_title(f"Preview - {os.path.basename(path)}")
        self.set_transient_for(parent)
        self.set_modal(True)
        self.set_default_size(920, 660)
        self.add_button("Close", Gtk.ResponseType.CLOSE)
        box = _dialog_box(self)

        info = core.path_info(path)
        mime = core.guess_mime_type(path)
        header = make_label(
            f"{info.type_label}   •   {core.human_size(info.size)}   •   {mime}   •   {info.mode_str}",
            dim=True,
            ellipsize=Pango.EllipsizeMode.MIDDLE,
        )
        box.pack_start(header, False, False, 0)

        self._save_button = None
        self._view = None
        is_image = info.kind == "file" and mime.startswith("image/") and info.size < 30 * 1024 * 1024
        if is_image:
            try:
                pixbuf = GdkPixbuf.Pixbuf.new_from_file_at_scale(path, 880, 520, True)
                image = Gtk.Image.new_from_pixbuf(pixbuf)
                box.pack_start(image, True, True, 0)
            except Exception:
                is_image = False
        if not is_image:
            try:
                text, truncated, binary = core.read_text_preview(path)
            except OSError as exc:
                box.pack_start(make_label(str(exc)), False, False, 0)
                text, truncated, binary = "", False, True
            if binary:
                box.pack_start(
                    make_label(
                        "Binary file - no text preview. Use Open Externally or Checksum.",
                        wrap=True,
                    ),
                    False,
                    False,
                    0,
                )
            else:
                scroll = Gtk.ScrolledWindow()
                scroll.set_policy(Gtk.PolicyType.AUTOMATIC, Gtk.PolicyType.AUTOMATIC)
                view = Gtk.TextView()
                view.set_monospace(True)
                view.get_buffer().set_text(text)
                editable = (
                    not truncated
                    and os.access(path, os.W_OK)
                    and not os.path.islink(path)
                    and info.kind == "file"
                    and self._valid_utf8(path)
                )
                view.set_editable(editable)
                scroll.add(view)
                box.pack_start(scroll, True, True, 0)
                self._view = view
                if truncated:
                    box.pack_start(
                        make_label(
                            "Large file - only the beginning is shown and editing is disabled.",
                            dim=True,
                        ),
                        False,
                        False,
                        0,
                    )
                if editable:
                    self._save_button = make_button(
                        label="Save Changes", icon="document-save-symbolic"
                    )
                    self._save_button.connect("clicked", lambda _b: self._save())

        actions = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        open_button = make_button(label="Open Externally", icon="document-open-symbolic")
        open_button.connect(
            "clicked",
            lambda _b: subprocess.Popen(
                ["xdg-open", path],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                start_new_session=True,
            ),
        )
        actions.pack_start(open_button, False, False, 0)
        if self._save_button is not None:
            actions.pack_start(self._save_button, False, False, 0)
        box.pack_start(actions, False, False, 0)
        self.show_all()

    @staticmethod
    def _valid_utf8(path: str) -> bool:
        try:
            with open(path, "rb") as handle:
                sample = handle.read(256 * 1024)
            sample.decode("utf-8")
            return True
        except (OSError, UnicodeDecodeError):
            return False

    def _save(self):
        if self._view is None:
            return
        buffer = self._view.get_buffer()
        text = buffer.get_text(
            buffer.get_start_iter(), buffer.get_end_iter(), True
        )
        try:
            with open(self.path, "w", encoding="utf-8") as handle:
                handle.write(text)
        except OSError as exc:
            dialog = Gtk.MessageDialog(
                self, 0, Gtk.MessageType.ERROR, Gtk.ButtonsType.OK, "Cannot save"
            )
            dialog.format_secondary_text(str(exc))
            dialog.run()
            dialog.destroy()
            return
        self._save_button.set_sensitive(False)
        self._save_button.set_label("Saved")


class ChecksumDialog(Gtk.Dialog):
    """Compute SHA-256 and MD5 for the selected files in the background."""

    def __init__(self, parent, paths):
        super().__init__()
        self.set_title("Checksums")
        self.set_transient_for(parent)
        self.set_modal(True)
        self.set_default_size(820, 520)
        self.add_button("Close", Gtk.ResponseType.CLOSE)
        box = _dialog_box(self)

        self._files = [p for p in paths if os.path.isfile(p)]
        self._stop = threading.Event()
        self._alive = True
        self.connect("destroy", self._on_destroy)

        buttons = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        copy_button = make_button(label="Copy All", icon="edit-copy-symbolic")
        copy_button.connect("clicked", lambda _b: self._copy_all())
        stop_button = make_button(label="Stop", icon="process-stop-symbolic")
        stop_button.connect("clicked", lambda _b: self._stop.set())
        buttons.pack_start(copy_button, False, False, 0)
        buttons.pack_start(stop_button, False, False, 0)
        self._status = make_label("", dim=True)
        buttons.pack_end(self._status, False, False, 0)
        box.pack_start(buttons, False, False, 0)

        scroll = Gtk.ScrolledWindow()
        scroll.set_policy(Gtk.PolicyType.AUTOMATIC, Gtk.PolicyType.AUTOMATIC)
        self._view = Gtk.TextView()
        self._view.set_editable(False)
        self._view.set_monospace(True)
        self._buffer = self._view.get_buffer()
        scroll.add(self._view)
        box.pack_start(scroll, True, True, 0)

        if not self._files:
            self._buffer.set_text("No regular files selected.")
        else:
            self._buffer.set_text(
                f"Hashing {len(self._files)} file(s) with SHA-256 and MD5...\n\n"
            )
            threading.Thread(target=self._work, daemon=True).start()
        self.show_all()

    def _on_destroy(self, *_args):
        self._alive = False
        self._stop.set()

    def _append(self, text: str) -> bool:
        if not self._alive:
            return False
        self._buffer.insert(self._buffer.get_end_iter(), text + "\n")
        self._view.scroll_to_mark(
            self._buffer.get_insert(), 0.0, False, 0.0, 0.0
        )
        return False

    def _set_status(self, text: str) -> bool:
        if self._alive:
            self._status.set_text(text)
        return False

    def _work(self):
        total = len(self._files)
        for index, path in enumerate(self._files, start=1):
            if self._stop.is_set():
                GLib.idle_add(self._append, "\n-- stopped --")
                return
            try:
                sha = core.hash_file(path, "sha256", self._stop)
                md5 = core.hash_file(path, "md5", self._stop)
                st = os.lstat(path)
                GLib.idle_add(
                    self._append,
                    f"{path}\n  size     {core.human_size(st.st_size)} ({st.st_size} bytes)"
                    f"\n  sha256   {sha}\n  md5      {md5}\n",
                )
            except core.ScanCancelled:
                GLib.idle_add(self._append, "\n-- stopped --")
                return
            except OSError as exc:
                GLib.idle_add(self._append, f"{path}\n  ERROR    {exc}\n")
            GLib.idle_add(self._set_status, f"{index}/{total}")

    def _copy_all(self):
        text = self._buffer.get_text(
            self._buffer.get_start_iter(), self._buffer.get_end_iter(), True
        )
        clipboard = Gtk.Clipboard.get(Gdk.SELECTION_CLIPBOARD)
        clipboard.set_text(text, -1)
        clipboard.store()


class TrashDialog(Gtk.Dialog):
    """Browse, restore or empty the freedesktop Trash."""

    def __init__(self, parent):
        super().__init__()
        self.set_title("Trash")
        self.set_transient_for(parent)
        self.set_modal(True)
        self.set_default_size(860, 560)
        self.add_button("Close", Gtk.ResponseType.CLOSE)
        box = _dialog_box(self)
        self._items: list[core.TrashItem] = []

        restore = make_button(label="Restore", icon="edit-undo-symbolic")
        restore.connect("clicked", lambda _b: self._restore())
        empty = make_button(label="Empty Trash", icon="user-trash-full-symbolic")
        empty.connect("clicked", lambda _b: self._empty())
        refresh = make_button(label="Refresh", icon="view-refresh-symbolic")
        refresh.connect("clicked", lambda _b: self._reload())
        open_trash = make_button(label="Open Folder", icon="document-open-symbolic")
        open_trash.connect("clicked", lambda _b: self._open_trash())
        box.pack_start(
            _action_row(restore, empty, refresh, open_trash), False, False, 0
        )

        self._store = Gtk.ListStore(str, str, str)
        tree = Gtk.TreeView(model=self._store)
        for index, title in enumerate(("Name", "Original location", "Deleted")):
            renderer = Gtk.CellRendererText()
            renderer.set_property("ellipsize", Pango.EllipsizeMode.MIDDLE)
            column = Gtk.TreeViewColumn(title, renderer, text=index)
            column.set_resizable(True)
            if index == 2:
                column.set_min_width(150)
            tree.append_column(column)
        tree.get_selection().set_mode(Gtk.SelectionMode.MULTIPLE)
        self._tree = tree
        scroll = Gtk.ScrolledWindow()
        scroll.set_policy(Gtk.PolicyType.AUTOMATIC, Gtk.PolicyType.AUTOMATIC)
        scroll.add(tree)
        box.pack_start(scroll, True, True, 0)

        self._info = make_label("", dim=True)
        box.pack_start(self._info, False, False, 0)
        self._reload()
        self.show_all()

    def _reload(self):
        self._items = core.list_trash_items()
        self._store.clear()
        for item in self._items:
            self._store.append(
                (item.name, item.original or "(unknown)", item.deletion_date or "-")
            )
        self._info.set_text(f"{len(self._items)} item(s) in {core.trash_dir()}")

    def _selected(self) -> list[core.TrashItem]:
        model, rows = self._tree.get_selection().get_selected_rows()
        items = []
        for tree_path in rows:
            index = tree_path.get_indices()[0]
            if 0 <= index < len(self._items):
                items.append(self._items[index])
        return items

    def _restore(self):
        items = self._selected()
        if not items:
            self._message(Gtk.MessageType.INFO, "Restore", "Select one or more items first.")
            return
        restored = []
        errors = []
        for item in items:
            try:
                restored.append(core.restore_trash_item(item))
            except OSError as exc:
                errors.append(f"{item.name}: {exc}")
        self._reload()
        text = "\n".join(restored[:12])
        if errors:
            text += "\n\nErrors:\n" + "\n".join(errors[:8])
        self._message(
            Gtk.MessageType.INFO if not errors else Gtk.MessageType.WARNING,
            "Restore finished",
            text or "Nothing was restored.",
        )

    def _empty(self):
        if not self._items:
            return
        question = Gtk.MessageDialog(
            self,
            0,
            Gtk.MessageType.QUESTION,
            Gtk.ButtonsType.YES_NO,
            "Permanently delete everything in the Trash?",
        )
        question.format_secondary_text("This cannot be undone.")
        answer = question.run()
        question.destroy()
        if answer != Gtk.ResponseType.YES:
            return
        removed = core.empty_trash()
        self._reload()
        self._message(Gtk.MessageType.INFO, "Trash emptied", f"{removed} item(s) deleted.")

    def _open_trash(self):
        path = core.trash_dir()
        if not os.path.isdir(path):
            self._message(Gtk.MessageType.INFO, "Trash", "The Trash folder does not exist yet.")
            return
        subprocess.Popen(
            ["xdg-open", path],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            start_new_session=True,
        )

    def _message(self, message_type, title, text):
        dialog = Gtk.MessageDialog(self, 0, message_type, Gtk.ButtonsType.OK, title)
        dialog.format_secondary_text(text)
        dialog.run()
        dialog.destroy()


class EmptyDirsDialog(Gtk.Dialog):
    """Find and remove empty folder trees below the current folder."""

    def __init__(self, parent, root: str):
        super().__init__()
        self.set_title(f"Empty Folders - {root}")
        self.set_transient_for(parent)
        self.set_modal(True)
        self.set_default_size(820, 560)
        self.add_button("Close", Gtk.ResponseType.CLOSE)
        box = _dialog_box(self)
        self._root = root
        self._paths: list[str] = []
        self._stop = threading.Event()
        self._alive = True
        self.connect("destroy", lambda *_: (setattr(self, "_alive", False), self._stop.set()))

        scan = make_button(label="Scan", icon="view-refresh-symbolic")
        scan.connect("clicked", lambda _b: self._start_scan())
        self._delete_button = make_button(
            label="Delete All Empty", icon="edit-delete-symbolic", style="danger"
        )
        self._delete_button.set_sensitive(False)
        self._delete_button.connect("clicked", lambda _b: self._delete_all())
        stop = make_button(label="Stop", icon="process-stop-symbolic")
        stop.connect("clicked", lambda _b: self._stop.set())
        box.pack_start(_action_row(scan, self._delete_button, stop), False, False, 0)

        self._status = make_label("Scanning...", dim=True)
        box.pack_start(self._status, False, False, 0)

        self._store = Gtk.ListStore(str)
        tree = Gtk.TreeView(model=self._store)
        renderer = Gtk.CellRendererText()
        renderer.set_property("ellipsize", Pango.EllipsizeMode.MIDDLE)
        column = Gtk.TreeViewColumn("Empty folder", renderer, text=0)
        column.set_resizable(True)
        tree.append_column(column)
        tree.get_selection().set_mode(Gtk.SelectionMode.MULTIPLE)
        scroll = Gtk.ScrolledWindow()
        scroll.set_policy(Gtk.PolicyType.AUTOMATIC, Gtk.PolicyType.AUTOMATIC)
        scroll.add(tree)
        box.pack_start(scroll, True, True, 0)
        self.show_all()
        self._start_scan()

    def _start_scan(self):
        if not self._alive:
            return
        self._stop.set()
        self._stop = threading.Event()
        self._store.clear()
        self._paths = []
        self._delete_button.set_sensitive(False)
        self._status.set_text(f"Scanning {self._root} ...")
        event = self._stop

        def work():
            try:
                paths = core.find_empty_dirs(self._root, event)
            except core.ScanCancelled:
                paths = []
            GLib.idle_add(self._fill, paths, event)

        threading.Thread(target=work, daemon=True).start()

    def _fill(self, paths, event) -> bool:
        if not self._alive or event.is_set():
            return False
        self._paths = paths
        for path in paths:
            self._store.append((path,))
        self._delete_button.set_sensitive(bool(paths))
        self._status.set_text(
            f"{len(paths)} empty folder(s) - delete them deepest first"
            if paths
            else "No empty folders found."
        )
        return False

    def _delete_all(self):
        if not self._paths:
            return
        question = Gtk.MessageDialog(
            self,
            0,
            Gtk.MessageType.QUESTION,
            Gtk.ButtonsType.YES_NO,
            f"Remove {len(self._paths)} empty folder(s)?",
        )
        question.format_secondary_text("Only empty folders are removed; rmdir never deletes files.")
        answer = question.run()
        question.destroy()
        if answer != Gtk.ResponseType.YES:
            return
        removed = 0
        failed = 0
        for path in self._paths:
            try:
                os.rmdir(path)
                removed += 1
            except OSError:
                failed += 1
        message = Gtk.MessageDialog(
            self, 0, Gtk.MessageType.INFO, Gtk.ButtonsType.OK, "Empty folders"
        )
        message.format_secondary_text(f"Removed: {removed}   Failed: {failed}")
        message.run()
        message.destroy()
        self._start_scan()


class LargeFilesDialog(Gtk.Dialog):
    """The biggest files below the current folder, with quick actions."""

    def __init__(self, parent, root: str):
        super().__init__()
        self.set_title(f"Big Files - {root}")
        self.set_transient_for(parent)
        self.set_modal(True)
        self.set_default_size(880, 580)
        self.add_button("Close", Gtk.ResponseType.CLOSE)
        box = _dialog_box(self)
        self._root = root
        self._window = parent
        self._stop = threading.Event()
        self._alive = True
        self._paths: list[str] = []
        self.connect("destroy", lambda *_: (setattr(self, "_alive", False), self._stop.set()))

        scan = make_button(label="Scan", icon="view-refresh-symbolic")
        scan.connect("clicked", lambda _b: self._start_scan())
        stop = make_button(label="Stop", icon="process-stop-symbolic")
        stop.connect("clicked", lambda _b: self._stop.set())
        reveal = make_button(label="Reveal", icon="edit-find-symbolic")
        reveal.connect("clicked", lambda _b: self._reveal())
        delete = make_button(
            label="Trash Selected", icon="user-trash-symbolic"
        )
        delete.connect("clicked", lambda _b: self._trash())
        box.pack_start(_action_row(scan, stop, reveal, delete), False, False, 0)

        size_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        size_row.pack_start(make_label("Minimum size:"), False, False, 0)
        self._spin = Gtk.SpinButton.new_with_range(1, 1024 * 1024, 1)
        self._spin.set_value(100)
        size_row.pack_start(self._spin, False, False, 0)
        size_row.pack_start(make_label("MB"), False, False, 0)
        self._status = make_label("", dim=True)
        size_row.pack_start(self._status, True, True, 0)
        box.pack_start(size_row, False, False, 0)

        self._store = Gtk.ListStore(GObject.TYPE_INT64, str, str)
        tree = Gtk.TreeView(model=self._store)
        size_renderer = Gtk.CellRendererText()
        size_renderer.set_property("xalign", 1.0)
        size_column = Gtk.TreeViewColumn("Size", size_renderer)
        size_column.set_cell_data_func(
            size_renderer,
            lambda _c, cell, model, it, _d: cell.set_property(
                "text", core.human_size(model.get_value(it, 0))
            ),
        )
        tree.append_column(size_column)
        renderer = Gtk.CellRendererText()
        renderer.set_property("ellipsize", Pango.EllipsizeMode.MIDDLE)
        column = Gtk.TreeViewColumn("Path", renderer, text=2)
        column.set_resizable(True)
        column.set_expand(True)
        tree.append_column(column)
        tree.get_selection().set_mode(Gtk.SelectionMode.MULTIPLE)
        self._tree = tree
        scroll = Gtk.ScrolledWindow()
        scroll.set_policy(Gtk.PolicyType.AUTOMATIC, Gtk.PolicyType.AUTOMATIC)
        scroll.add(tree)
        box.pack_start(scroll, True, True, 0)
        self.show_all()
        self._start_scan()

    def _start_scan(self):
        if not self._alive:
            return
        self._stop.set()
        self._stop = threading.Event()
        event = self._stop
        minimum = int(self._spin.get_value()) * 1024 * 1024
        self._store.clear()
        self._paths = []
        self._status.set_text(f"Scanning {self._root} for files over {core.human_size(minimum)} ...")

        def work():
            try:
                found = core.find_large_files(self._root, minimum, 300, event)
            except core.ScanCancelled:
                found = []
            GLib.idle_add(self._fill, found, event)

        threading.Thread(target=work, daemon=True).start()

    def _fill(self, found, event) -> bool:
        if not self._alive or event.is_set():
            return False
        for path, size in found:
            self._store.append((size, os.path.basename(path), path))
            self._paths.append(path)
        self._status.set_text(f"{len(found)} file(s) found.")
        return False

    def _selected(self) -> list[str]:
        model, rows = self._tree.get_selection().get_selected_rows()
        paths = []
        for tree_path in rows:
            tree_iter = model.get_iter(tree_path)
            if tree_iter is not None:
                paths.append(model.get_value(tree_iter, 2))
        return paths

    def _reveal(self):
        paths = self._selected()
        if paths:
            self._window._reveal_path(paths[0])

    def _trash(self):
        paths = self._selected()
        if not paths:
            return
        self._stop.set()
        self.destroy()
        self._window._delete_targets(True, paths=paths)


class ToolDialog(Gtk.Dialog):
    """Shared skeleton for the background-scan tool dialogs.

    Subclasses declare their columns, build optional filter widgets and
    implement :meth:`scan` (worker thread), :meth:`add_rows` and
    :meth:`summary` (main thread).  The base class supplies Scan/Stop,
    Reveal, Trash/Delete and CSV export.
    """

    TITLE = "Tool"
    COLUMNS: tuple[tuple[str, str], ...] = (("Path", "text"),)
    PATH_COLUMN = 0
    WIDTH = 940
    HEIGHT = 600
    AUTO_SCAN = True
    SHOW_REVEAL = True
    SHOW_DELETE = True
    DELETE_LABEL = "Trash Selected"
    DELETE_TRASH = True

    def __init__(self, parent, root: str):
        super().__init__()
        self._window = parent
        self._root = root
        self._stop = threading.Event()
        self._alive = True
        self.set_title(f"{self.TITLE} - {root}")
        self.set_transient_for(parent)
        self.set_modal(True)
        self.set_default_size(self.WIDTH, self.HEIGHT)
        self.add_button("Close", Gtk.ResponseType.CLOSE)
        self.connect("destroy", self._on_destroyed)
        box = _dialog_box(self)

        filters = self.build_filters()
        if filters is not None:
            box.pack_start(filters, False, False, 0)

        actions = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        self._scan_button = make_button(label="Scan", icon="view-refresh-symbolic")
        self._scan_button.connect("clicked", lambda _b: self.start_scan())
        actions.pack_start(self._scan_button, False, False, 0)
        stop = make_button(label="Stop", icon="process-stop-symbolic")
        stop.connect("clicked", lambda _b: self._stop.set())
        actions.pack_start(stop, False, False, 0)
        for widget in self.build_actions():
            actions.pack_start(widget, False, False, 0)
        if self.SHOW_REVEAL:
            reveal = make_button(label="Reveal", icon="edit-find-symbolic")
            reveal.connect("clicked", lambda _b: self._reveal())
            actions.pack_start(reveal, False, False, 0)
        if self.SHOW_DELETE:
            delete = make_button(
                label=self.DELETE_LABEL,
                icon="user-trash-symbolic" if self.DELETE_TRASH else "edit-delete-symbolic",
                style="danger",
            )
            delete.connect("clicked", lambda _b: self._delete())
            actions.pack_start(delete, False, False, 0)
        export = make_button(label="Export...", icon="document-save-symbolic")
        export.connect("clicked", lambda _b: self._export())
        actions.pack_end(export, False, False, 0)
        box.pack_start(actions, False, False, 0)

        self._status = make_label("", dim=True)
        box.pack_start(self._status, False, False, 0)

        types = tuple(
            GObject.TYPE_INT64
            if kind in ("size", "count")
            else (GObject.TYPE_DOUBLE if kind in ("date", "age") else GObject.TYPE_STRING)
            for _header, kind in self.COLUMNS
        )
        self._store = Gtk.ListStore(*types)
        self._tree = Gtk.TreeView(model=self._store)
        for index, (header, kind) in enumerate(self.COLUMNS):
            renderer = Gtk.CellRendererText()
            if kind in ("size", "count"):
                renderer.set_property("xalign", 1.0)
            if kind == "text":
                renderer.set_property("ellipsize", Pango.EllipsizeMode.MIDDLE)
            column = Gtk.TreeViewColumn(header, renderer)
            column.set_cell_data_func(renderer, self._render_cell, (index, kind))
            column.set_sort_column_id(index)
            column.set_resizable(True)
            column.set_expand(kind == "text")
            self._tree.append_column(column)
        self._tree.get_selection().set_mode(Gtk.SelectionMode.MULTIPLE)
        self._tree.connect("row-activated", self._on_row_activated)
        scroll = Gtk.ScrolledWindow()
        scroll.set_policy(Gtk.PolicyType.AUTOMATIC, Gtk.PolicyType.AUTOMATIC)
        scroll.add(self._tree)
        box.pack_start(scroll, True, True, 0)

        self.show_all()
        if self.AUTO_SCAN:
            self.start_scan()

    # -- hooks ------------------------------------------------------------

    def build_filters(self):
        return None

    def build_actions(self):
        return []

    def scan(self, stop_event):
        raise NotImplementedError

    def add_rows(self, data):
        raise NotImplementedError

    def summary(self, data) -> str:
        return "Scan finished."

    def can_scan(self) -> bool:
        return True

    def scanning_text(self) -> str:
        return f"Scanning {self._root} ..."

    def path_for_iter(self, model, tree_iter) -> str:
        return model.get_value(tree_iter, self.PATH_COLUMN)

    # -- generic behaviour ------------------------------------------------

    def _on_destroyed(self, *_args):
        self._alive = False
        self._stop.set()

    @staticmethod
    def _render_cell(_column, cell, model, tree_iter, data):
        index, kind = data
        value = model.get_value(tree_iter, index)
        if kind == "size":
            cell.set_property("text", core.human_size(value))
        elif kind == "date":
            cell.set_property("text", core.format_time(value))
        elif kind == "age":
            days = max(0, int((time.time() - value) / 86400))
            cell.set_property("text", f"{days} d")
        elif kind == "count":
            cell.set_property("text", f"{int(value):,}")
        else:
            cell.set_property("text", value or "")

    def start_scan(self):
        if not self._alive or not self.can_scan():
            return
        self._stop.set()
        self._stop = threading.Event()
        event = self._stop
        self._store.clear()
        self._scan_button.set_sensitive(False)
        self._status.set_text(self.scanning_text())

        def work():
            error = None
            try:
                data = self.scan(event)
            except core.ScanCancelled:
                data = None
            except Exception as exc:  # reported in the dialog, never crashes the app
                data = None
                error = str(exc)
            GLib.idle_add(self._finish, data, event, error)

        threading.Thread(target=work, daemon=True).start()

    def _finish(self, data, event, error) -> bool:
        if not self._alive or event is not self._stop:
            return False
        self._scan_button.set_sensitive(True)
        if error:
            self._status.set_text(f"Scan failed: {error}")
            return False
        if data is None:
            self._status.set_text("Scan stopped.")
            return False
        self.add_rows(data)
        self._status.set_text(self.summary(data))
        return False

    def _selected_paths(self) -> list[str]:
        model, rows = self._tree.get_selection().get_selected_rows()
        paths = []
        for tree_path in rows:
            tree_iter = model.get_iter(tree_path)
            if tree_iter is not None:
                value = self.path_for_iter(model, tree_iter)
                if value:
                    paths.append(value)
        return paths

    def _reveal(self):
        paths = self._selected_paths()
        if paths:
            self._window._reveal_path(paths[0])

    def _on_row_activated(self, _tree, tree_path, _column):
        tree_iter = self._store.get_iter(tree_path)
        if tree_iter is not None:
            path = self.path_for_iter(self._store, tree_iter)
            if path:
                self._window._reveal_path(path)

    def _delete(self):
        paths = self._selected_paths()
        if not paths:
            return
        self._stop.set()
        self.destroy()
        self._window._delete_targets(self.DELETE_TRASH, paths=paths)

    @staticmethod
    def _csv_field(value) -> str:
        text = str(value)
        if any(character in text for character in ',"\n'):
            return '"' + text.replace('"', '""') + '"'
        return text

    def _export(self):
        dialog = Gtk.FileChooserDialog(
            "Export results",
            self,
            Gtk.FileChooserAction.SAVE,
            ("Cancel", Gtk.ResponseType.CANCEL, "Save", Gtk.ResponseType.OK),
        )
        dialog.set_do_overwrite_confirmation(True)
        dialog.set_current_name(
            "folder-clear-" + self.TITLE.lower().replace(" ", "-") + ".csv"
        )
        response = dialog.run()
        path = dialog.get_filename() if response == Gtk.ResponseType.OK else None
        dialog.destroy()
        if not path:
            return
        try:
            with open(path, "w", encoding="utf-8", newline="") as handle:
                handle.write(
                    ",".join(self._csv_field(header) for header, _kind in self.COLUMNS)
                    + "\n"
                )
                for row in self._store:
                    fields = []
                    for index, (_header, kind) in enumerate(self.COLUMNS):
                        raw = row[index]
                        if kind == "size":
                            text = core.human_size(raw)
                        elif kind == "date":
                            text = core.format_time(raw)
                        elif kind == "age":
                            text = f"{max(0, int((time.time() - raw) / 86400))} d"
                        else:
                            text = raw
                        fields.append(self._csv_field(text))
                    handle.write(",".join(fields) + "\n")
        except OSError as exc:
            self._window._show_message(Gtk.MessageType.ERROR, "Export failed", str(exc))
            return
        self._status.set_text(f"Exported to {path}")


class ContentSearchDialog(ToolDialog):
    """Search text inside the files below the current folder."""

    TITLE = "Content Search"
    COLUMNS = (("File", "text"), ("Line", "count"), ("Match", "text"))
    PATH_COLUMN = 0
    AUTO_SCAN = False

    def build_filters(self):
        row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        self._query = Gtk.Entry()
        self._query.set_placeholder_text("Text to find inside files...")
        self._query.set_hexpand(True)
        self._query.connect("activate", lambda _e: self.start_scan())
        row.pack_start(self._query, True, True, 0)
        self._case = Gtk.CheckButton(label="Match case")
        row.pack_start(self._case, False, False, 0)
        row.pack_start(make_label("Only types:"), False, False, 0)
        self._extensions = Gtk.Entry()
        self._extensions.set_width_chars(14)
        self._extensions.set_placeholder_text("py, txt ...")
        self._extensions.set_tooltip_text("Comma-separated extensions; empty means every file")
        row.pack_start(self._extensions, False, False, 0)
        row.pack_start(make_label("Max file size:"), False, False, 0)
        self._max_size = Gtk.SpinButton.new_with_range(1, 512, 1)
        self._max_size.set_value(8)
        row.pack_start(self._max_size, False, False, 0)
        row.pack_start(make_label("MB"), False, False, 0)
        return row

    def can_scan(self) -> bool:
        if not self._query.get_text().strip():
            self._status.set_text("Type the text you want to find first.")
            return False
        return True

    def scanning_text(self) -> str:
        return f"Searching inside files below {self._root} ..."

    def scan(self, stop_event):
        extensions = (
            self._extensions.get_text().replace(",", " ").replace(";", " ").split()
        )
        return core.search_file_contents(
            self._root,
            self._query.get_text(),
            case_sensitive=self._case.get_active(),
            extensions=extensions or None,
            max_file_size=int(self._max_size.get_value()) * 1024 * 1024,
            stop_event=stop_event,
        )

    def add_rows(self, matches):
        for match in matches:
            self._store.append((match.path, match.line, match.text))

    def summary(self, matches) -> str:
        if not matches:
            return "No matching text found."
        files = len({match.path for match in matches})
        return f"{len(matches)} matching line(s) in {files} file(s)."


class JunkFinderDialog(ToolDialog):
    """Broken links, sockets, pipes, device nodes and empty files."""

    TITLE = "Junk Finder"
    COLUMNS = (("Type", "text"), ("Path", "text"), ("Details", "text"))
    PATH_COLUMN = 1
    DELETE_LABEL = "Delete Selected"
    DELETE_TRASH = False

    def build_filters(self):
        self._empty = Gtk.CheckButton(label="Include empty (0-byte) files")
        self._empty.set_active(True)
        return _action_row(self._empty)

    def scan(self, stop_event):
        return core.find_junk(
            self._root,
            include_empty_files=self._empty.get_active(),
            stop_event=stop_event,
        )

    def add_rows(self, items):
        for item in items:
            self._store.append((item.kind, item.path, item.detail))

    def summary(self, items) -> str:
        if not items:
            return "Nothing left over - this tree is clean."
        counts: dict[str, int] = {}
        for item in items:
            counts[item.kind] = counts.get(item.kind, 0) + 1
        detail = ", ".join(f"{count} {kind.lower()}" for kind, count in sorted(counts.items()))
        return f"{len(items)} leftover item(s): {detail}."


class OldFilesDialog(ToolDialog):
    """Files untouched for a long time, oldest first."""

    TITLE = "Old Files"
    COLUMNS = (("Last Modified", "age"), ("Size", "size"), ("Path", "text"))
    PATH_COLUMN = 2

    def build_filters(self):
        row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        row.pack_start(make_label("Older than:"), False, False, 0)
        self._days = Gtk.SpinButton.new_with_range(1, 3650, 1)
        self._days.set_value(180)
        row.pack_start(self._days, False, False, 0)
        row.pack_start(make_label("days, at least:"), False, False, 0)
        self._min_size = Gtk.SpinButton.new_with_range(0, 1024 * 1024, 1)
        self._min_size.set_value(1)
        row.pack_start(self._min_size, False, False, 0)
        row.pack_start(make_label("MB"), False, False, 0)
        return row

    def scanning_text(self) -> str:
        return f"Looking for old files below {self._root} ..."

    def scan(self, stop_event):
        return core.find_old_files(
            self._root,
            older_than_days=int(self._days.get_value()),
            min_bytes=int(self._min_size.get_value()) * 1024 * 1024,
            stop_event=stop_event,
        )

    def add_rows(self, files):
        for path, size, mtime in files:
            self._store.append((mtime, size, path))

    def summary(self, files) -> str:
        if not files:
            return "No files match these filters."
        total = sum(size for _path, size, _mtime in files)
        return f"{len(files)} old file(s) - {core.human_size(total)} in total."


class TypeBreakdownDialog(ToolDialog):
    """Disk usage grouped by file extension."""

    TITLE = "Type Breakdown"
    COLUMNS = (("Type", "text"), ("Files", "count"), ("Total Size", "size"))
    SHOW_REVEAL = False
    SHOW_DELETE = False

    def scan(self, stop_event):
        return core.type_breakdown(self._root, stop_event)

    def add_rows(self, rows):
        for extension, count, size in rows:
            self._store.append((extension, count, size))

    def summary(self, rows) -> str:
        if not rows:
            return "No regular files found."
        files = sum(count for _ext, count, _size in rows)
        total = sum(size for _ext, _count, size in rows)
        return f"{files} file(s) in {len(rows)} type(s) - {core.human_size(total)}."


class LargeDirsDialog(ToolDialog):
    """The folders that hold the most data below the current folder."""

    TITLE = "Biggest Folders"
    COLUMNS = (("Size", "size"), ("Folder", "text"))
    PATH_COLUMN = 1

    def build_filters(self):
        row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        row.pack_start(make_label("Minimum size:"), False, False, 0)
        self._min_size = Gtk.SpinButton.new_with_range(0, 1024 * 1024, 1)
        self._min_size.set_value(10)
        row.pack_start(self._min_size, False, False, 0)
        row.pack_start(make_label("MB"), False, False, 0)
        return row

    def scanning_text(self) -> str:
        return f"Weighing every folder below {self._root} ..."

    def scan(self, stop_event):
        return core.find_large_dirs(
            self._root,
            min_bytes=int(self._min_size.get_value()) * 1024 * 1024,
            stop_event=stop_event,
        )

    def add_rows(self, rows):
        for path, size in rows:
            self._store.append((size, path))

    def summary(self, rows) -> str:
        if not rows:
            return "No folder is above the minimum size."
        total = sum(size for _path, size in rows)
        return f"{len(rows)} folder(s) - {core.human_size(total)} shown."


class MountsDialog(ToolDialog):
    """Every real mounted filesystem, with unmount actions."""

    TITLE = "Mounts"
    COLUMNS = (
        ("Mount Point", "text"),
        ("Type", "text"),
        ("Size", "size"),
        ("Used", "size"),
        ("Free", "size"),
    )
    PATH_COLUMN = 0
    SHOW_DELETE = False

    def build_actions(self):
        unmount = make_button(label="Unmount...", icon="media-eject-symbolic")
        unmount.connect("clicked", lambda _b: self._unmount())
        return [unmount]

    def scan(self, stop_event):
        rows = []
        for mount in core.read_mounts():
            if mount.fstype in core.PSEUDO_FS_TYPES:
                continue
            if core.is_noise_mountpoint(mount.mountpoint):
                continue
            if core.is_network_fs(mount.fstype):
                rows.append((mount.mountpoint, mount.fstype, -1, -1, -1))
                continue
            usage = core.disk_usage(mount.mountpoint)
            if usage is None:
                rows.append((mount.mountpoint, mount.fstype, -1, -1, -1))
            else:
                rows.append(
                    (
                        mount.mountpoint,
                        mount.fstype,
                        usage.total,
                        usage.used,
                        usage.free,
                    )
                )
        rows.sort(key=lambda row: row[0])
        return rows

    def add_rows(self, rows):
        for row in rows:
            self._store.append(row)

    def summary(self, rows) -> str:
        return f"{len(rows)} mounted filesystem(s). Double-click one to open it."

    def _unmount(self):
        paths = self._selected_paths()
        if not paths:
            return
        mountpoint = paths[0]
        home = core.user_home()
        if mountpoint == "/" or home == mountpoint or home.startswith(
            mountpoint.rstrip("/") + "/"
        ):
            self._window._show_message(
                Gtk.MessageType.ERROR,
                "Cannot unmount",
                f"{mountpoint} contains your home folder or is the system root.",
            )
            return
        fstype = next(
            (row[1] for row in core.read_mounts() if row.mountpoint == mountpoint), ""
        )
        fuse = fstype.startswith("fuse")
        if fuse:
            command = ["fusermount", "-u", "--", mountpoint]
            if shutil.which("fusermount") is None:
                command = ["fusermount3", "-u", "--", mountpoint]
            if shutil.which("fusermount3") is None and shutil.which("fusermount") is None:
                command = ["umount", "--", mountpoint]
        else:
            command = ["umount", "--", mountpoint]
        dialog = Gtk.MessageDialog(
            self,
            0,
            Gtk.MessageType.QUESTION,
            Gtk.ButtonsType.NONE,
            "Unmount this filesystem?",
        )
        dialog.format_secondary_text(
            f"{mountpoint}\n\n" + " ".join(shlex.quote(part) for part in command)
        )
        dialog.add_button("Cancel", Gtk.ResponseType.CANCEL)
        dialog.add_button("Unmount", Gtk.ResponseType.OK)
        dialog.set_default_response(Gtk.ResponseType.CANCEL)
        answer = dialog.run()
        dialog.destroy()
        if answer != Gtk.ResponseType.OK:
            return
        try:
            if fuse:
                result = subprocess.run(command, capture_output=True, text=True)
            elif core.can_elevate():
                result = subprocess.run(["pkexec"] + command)
            else:
                self._window._show_message(
                    Gtk.MessageType.ERROR,
                    "Administrator required",
                    "pkexec is not available to unmount this filesystem.",
                )
                return
        except OSError as exc:
            self._window._show_message(Gtk.MessageType.ERROR, "Unmount failed", str(exc))
            return
        if result.returncode != 0:
            detail = getattr(result, "stderr", "") or ""
            self._window._show_message(
                Gtk.MessageType.ERROR,
                "Unmount failed",
                (detail.strip() or f"Exit code {result.returncode}.")
                + "\n\nA busy filesystem must be closed first.",
            )
            return
        self._window._mounts = core.read_mounts()
        self._window._rebuild_sidebar()
        self.start_scan()


class CompareDialog(ToolDialog):
    """Compare the current folder with another one."""

    TITLE = "Compare Folders"
    COLUMNS = (("Status", "text"), ("Path", "text"))
    AUTO_SCAN = False
    SHOW_DELETE = False

    def build_filters(self):
        row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        row.pack_start(make_label("Compare with:"), False, False, 0)
        self._right = Gtk.Entry()
        self._right.set_hexpand(True)
        self._right.set_placeholder_text("Choose a second folder...")
        row.pack_start(self._right, True, True, 0)
        browse = make_button(label="Browse...", icon="folder-open-symbolic")
        browse.connect("clicked", lambda _b: self._browse_right())
        row.pack_start(browse, False, False, 0)
        row.pack_start(make_label("Mode:"), False, False, 0)
        self._mode = Gtk.ComboBoxText()
        for mode, label in (
            ("size", "Size (fast)"),
            ("date", "Size + date"),
            ("content", "Content hash (deep)"),
        ):
            self._mode.append(mode, label)
        self._mode.set_active_id("size")
        row.pack_start(self._mode, False, False, 0)
        return row

    def _browse_right(self):
        dialog = Gtk.FileChooserDialog(
            "Compare with folder",
            self,
            Gtk.FileChooserAction.SELECT_FOLDER,
            ("Cancel", Gtk.ResponseType.CANCEL, "Select", Gtk.ResponseType.OK),
        )
        try:
            dialog.set_current_folder(self._root)
        except OSError:
            pass
        response = dialog.run()
        path = dialog.get_filename() if response == Gtk.ResponseType.OK else None
        dialog.destroy()
        if path:
            self._right.set_text(path)

    def can_scan(self) -> bool:
        right = self._right.get_text().strip()
        if not right or not os.path.isdir(right):
            self._status.set_text("Choose an existing second folder first.")
            return False
        return True

    def scanning_text(self) -> str:
        return f"Comparing {self._root} with {self._right.get_text().strip()} ..."

    def scan(self, stop_event):
        return core.compare_trees(
            self._root,
            self._right.get_text().strip(),
            mode=self._mode.get_active_id() or "size",
            stop_event=stop_event,
        )

    def add_rows(self, result):
        left = self._root.rstrip("/")
        right = self._right.get_text().strip().rstrip("/")
        for relative in result.only_left:
            self._store.append(("Only here", os.path.join(left, relative)))
        for relative in result.only_right:
            self._store.append(("Only there", os.path.join(right, relative)))
        for relative in result.different:
            self._store.append(("Different", os.path.join(left, relative)))

    def summary(self, result) -> str:
        return (
            f"{len(result.only_left)} only here, {len(result.only_right)} only there, "
            f"{len(result.different)} different, {result.same} identical."
        )


class DuplicatesDialog(Gtk.Dialog):
    """Find identical files below the current folder and reclaim space."""

    def __init__(self, parent, root: str):
        super().__init__()
        self.set_title(f"Duplicate Finder - {root}")
        self.set_transient_for(parent)
        self.set_modal(True)
        self.set_default_size(920, 640)
        self.add_button("Close", Gtk.ResponseType.CLOSE)
        box = _dialog_box(self)
        self._root = root
        self._window = parent
        self._stop = threading.Event()
        self._alive = True
        self.connect("destroy", lambda *_: (setattr(self, "_alive", False), self._stop.set()))

        scan = make_button(label="Scan", icon="view-refresh-symbolic")
        scan.connect("clicked", lambda _b: self._start_scan())
        stop = make_button(label="Stop", icon="process-stop-symbolic")
        stop.connect("clicked", lambda _b: self._stop.set())
        select = make_button(label="Check All But First", icon="object-select-symbolic")
        select.connect("clicked", lambda _b: self._check_all_but_first())
        delete = make_button(
            label="Trash Checked", icon="user-trash-symbolic", style="danger"
        )
        delete.connect("clicked", lambda _b: self._trash_checked())
        box.pack_start(_action_row(scan, stop, select, delete), False, False, 0)

        self._status = make_label("", dim=True)
        box.pack_start(self._status, False, False, 0)

        self._store = Gtk.ListStore(bool, str, str, GObject.TYPE_INT64, bool)
        tree = Gtk.TreeView(model=self._store)
        toggle = Gtk.CellRendererToggle()
        toggle.connect("toggled", self._on_toggle)
        tree.append_column(Gtk.TreeViewColumn("", toggle, active=0))
        name_renderer = Gtk.CellRendererText()
        name_renderer.set_property("ellipsize", Pango.EllipsizeMode.END)
        name_column = Gtk.TreeViewColumn("File", name_renderer, text=1)
        name_column.set_expand(True)
        name_column.set_resizable(True)
        tree.append_column(name_column)
        path_renderer = Gtk.CellRendererText()
        path_renderer.set_property("ellipsize", Pango.EllipsizeMode.MIDDLE)
        path_column = Gtk.TreeViewColumn("Path", path_renderer, text=2)
        path_column.set_expand(True)
        path_column.set_resizable(True)
        tree.append_column(path_column)
        size_renderer = Gtk.CellRendererText()
        size_renderer.set_property("xalign", 1.0)
        size_column = Gtk.TreeViewColumn("Size", size_renderer)
        size_column.set_cell_data_func(
            size_renderer,
            lambda _c, cell, model, it, _d: cell.set_property(
                "text", core.human_size(model.get_value(it, 3))
            ),
        )
        tree.append_column(size_column)
        self._tree = tree
        scroll = Gtk.ScrolledWindow()
        scroll.set_policy(Gtk.PolicyType.AUTOMATIC, Gtk.PolicyType.AUTOMATIC)
        scroll.add(tree)
        box.pack_start(scroll, True, True, 0)
        self._groups = []
        self.show_all()
        self._start_scan()

    def _start_scan(self):
        if not self._alive:
            return
        self._stop.set()
        self._stop = threading.Event()
        event = self._stop
        self._store.clear()
        self._groups = []
        self._status.set_text(f"Scanning {self._root} - grouping by size, then hashing...")

        def progress(message):
            GLib.idle_add(self._set_status, message)

        def work():
            try:
                groups = core.find_duplicates(self._root, stop_event=event, progress=progress)
            except core.ScanCancelled:
                groups = []
            GLib.idle_add(self._fill, groups, event)

        threading.Thread(target=work, daemon=True).start()

    def _set_status(self, message) -> bool:
        if self._alive:
            self._status.set_text(message)
        return False

    def _fill(self, groups, event) -> bool:
        if not self._alive or event.is_set():
            return False
        self._groups = groups
        wasted = sum(group.wasted for group in groups)
        for group in groups:
            self._store.append(
                (
                    False,
                    f"{len(group.paths)} identical files",
                    "",
                    group.size * (len(group.paths) - 1),
                    True,
                )
            )
            for index, path in enumerate(group.paths):
                self._store.append(
                    (index > 0, os.path.basename(path), path, group.size, False)
                )
        self._status.set_text(
            f"{len(groups)} duplicate group(s) - {core.human_size(wasted)} can be reclaimed."
            if groups
            else "No duplicates found."
        )
        return False

    def _on_toggle(self, _renderer, path_str):
        tree_iter = self._store.get_iter(path_str)
        if tree_iter is None:
            return
        if self._store.get_value(tree_iter, 4):  # group row
            return
        self._store.set_value(tree_iter, 0, not self._store.get_value(tree_iter, 0))

    def _check_all_but_first(self):
        tree_iter = self._store.iter_first()
        in_group = False
        first = True
        while tree_iter is not None:
            if self._store.get_value(tree_iter, 4):
                in_group = True
                first = True
            elif in_group:
                self._store.set_value(tree_iter, 0, not first)
                first = False
            tree_iter = self._store.iter_next(tree_iter)

    def _trash_checked(self):
        paths = []
        tree_iter = self._store.iter_first()
        while tree_iter is not None:
            if self._store.get_value(tree_iter, 0) and self._store.get_value(tree_iter, 2):
                paths.append(self._store.get_value(tree_iter, 2))
            tree_iter = self._store.iter_next(tree_iter)
        if not paths:
            return
        self._stop.set()
        self.destroy()
        self._window._delete_targets(True, paths=paths)


class BulkRenameDialog(Gtk.Dialog):
    """Rename many items with {name}, {ext} and {n} tokens and a live preview."""

    TOKENS = "{name}  {ext}  {n}"

    def __init__(self, parent, paths):
        super().__init__()
        self.set_title("Bulk Rename")
        self.set_transient_for(parent)
        self.set_modal(True)
        self.set_default_size(860, 600)
        self.add_button("Close", Gtk.ResponseType.CANCEL)
        box = _dialog_box(self)
        self._paths = list(paths)
        self.applied = False

        row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        row.pack_start(make_label("Pattern:"), False, False, 0)
        self._pattern = Gtk.Entry()
        self._pattern.set_text("{name}{ext}")
        self._pattern.set_hexpand(True)
        self._pattern.connect("changed", lambda _e: self._preview())
        row.pack_start(self._pattern, True, True, 0)
        box.pack_start(row, False, False, 0)

        actions = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        self._apply_button = make_button(label="Apply", icon="document-save-symbolic")
        self._apply_button.connect("clicked", lambda _b: self.apply())
        actions.pack_start(self._apply_button, False, False, 0)
        box.pack_start(actions, False, False, 0)
        box.pack_start(
            make_label(
                f"Tokens: {self.TOKENS}   -   {{n}} is padded automatically   -   extension is kept only if you use {{ext}}",
                dim=True,
                wrap=True,
            ),
            False,
            False,
            0,
        )

        self._store = Gtk.ListStore(str, str)
        tree = Gtk.TreeView(model=self._store)
        old_renderer = Gtk.CellRendererText()
        old_renderer.set_property("ellipsize", Pango.EllipsizeMode.MIDDLE)
        old_column = Gtk.TreeViewColumn("Current name", old_renderer, text=0)
        old_column.set_expand(True)
        tree.append_column(old_column)
        new_renderer = Gtk.CellRendererText()
        new_renderer.set_property("ellipsize", Pango.EllipsizeMode.MIDDLE)
        new_column = Gtk.TreeViewColumn("New name", new_renderer, text=1)
        new_column.set_expand(True)
        tree.append_column(new_column)
        scroll = Gtk.ScrolledWindow()
        scroll.set_policy(Gtk.PolicyType.AUTOMATIC, Gtk.PolicyType.AUTOMATIC)
        scroll.add(tree)
        box.pack_start(scroll, True, True, 0)

        self._status = make_label("", dim=True, wrap=True)
        box.pack_start(self._status, False, False, 0)
        self._plan = []
        self._preview()
        self.show_all()

    def _build_names(self):
        width = max(2, len(str(len(self._paths))))
        pattern = self._pattern.get_text()
        plan = []
        for index, path in enumerate(self._paths, start=1):
            base = os.path.basename(path.rstrip("/"))
            stem, extension = os.path.splitext(base)
            name = (
                pattern.replace("{name}", stem)
                .replace("{ext}", extension.lstrip("."))
                .replace("{n}", str(index).zfill(width))
            )
            plan.append((path, name))
        return plan

    def _preview(self):
        plan = self._build_names()
        self._store.clear()
        problems = []
        seen = set()
        for source, name in plan:
            target = os.path.join(os.path.dirname(source), name)
            problem = ""
            if not name or name in (".", ".."):
                problem = "empty name"
            elif "/" in name:
                problem = "contains /"
            elif target in seen:
                problem = "duplicate target"
            elif os.path.lexists(target) and target != source:
                problem = "target exists"
            if problem:
                problems.append(f"{name}: {problem}")
            seen.add(target)
            self._store.append((os.path.basename(source.rstrip("/")), f"{name}   [{problem}]" if problem else name))
        self._plan = plan
        self._apply_button.set_sensitive(bool(plan) and not problems)
        self._status.set_text(
            f"{len(plan)} item(s) ready." if not problems else "Fix these first:\n" + "\n".join(problems[:6])
        )

    def apply(self):
        renamed = 0
        errors = []
        for source, name in self._plan:
            target = os.path.join(os.path.dirname(source), name)
            if target == source:
                continue
            try:
                os.rename(source, target)
                renamed += 1
            except OSError as exc:
                errors.append(f"{source}: {exc}")
        self.applied = renamed > 0
        message = Gtk.MessageDialog(
            self, 0, Gtk.MessageType.INFO, Gtk.ButtonsType.OK, "Bulk rename"
        )
        message.format_secondary_text(
            f"Renamed: {renamed}" + (f"\nFailed: {len(errors)}" if errors else "")
        )
        message.run()
        message.destroy()
        self.response(Gtk.ResponseType.OK)


class BookmarksDialog(Gtk.Dialog):
    """Add, remove and inspect bookmarked folders."""

    def __init__(self, parent, bookmarks, current_path):
        super().__init__()
        self.set_title("Bookmarks")
        self.set_transient_for(parent)
        self.set_modal(True)
        self.set_default_size(680, 480)
        self.add_button("Close", Gtk.ResponseType.CLOSE)
        box = _dialog_box(self)
        self._current = current_path
        self._bookmarks = list(dict.fromkeys(bookmarks))

        add = make_button(
            label="Add Current Folder",
            icon=_icon_or("bookmark-new-symbolic", "list-add-symbolic"),
        )
        add.connect("clicked", lambda _b: self._add_current())
        box.pack_start(_action_row(add), False, False, 0)

        self._list = Gtk.ListBox()
        self._list.set_selection_mode(Gtk.SelectionMode.NONE)
        scroll = Gtk.ScrolledWindow()
        scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        scroll.add(self._list)
        box.pack_start(scroll, True, True, 0)
        self._refresh_rows()
        self.show_all()

    def _refresh_rows(self):
        for child in self._list.get_children():
            self._list.remove(child)
        if not self._bookmarks:
            row = Gtk.ListBoxRow()
            row.set_activatable(False)
            row.add(make_label("No bookmarks yet - add the current folder.", dim=True))
            self._list.add(row)
        for path in self._bookmarks:
            row = Gtk.ListBoxRow()
            row.set_activatable(False)
            content = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
            content.set_border_width(6)
            content.pack_start(
                Gtk.Image.new_from_icon_name(
                    _icon_or("user-bookmarks-symbolic", "folder-symbolic"),
                    Gtk.IconSize.BUTTON,
                ),
                False,
                False,
                0,
            )
            label = make_label(os.path.basename(path.rstrip("/")) or path, ellipsize=Pango.EllipsizeMode.END)
            label.set_tooltip_text(path)
            content.pack_start(label, True, True, 0)
            remove = make_button(icon="edit-delete-symbolic", tooltip="Remove bookmark")
            remove.connect("clicked", lambda _b, p=path: self._remove(p))
            content.pack_end(remove, False, False, 0)
            row.add(content)
            self._list.add(row)
        self._list.show_all()

    def _add_current(self):
        if self._current not in self._bookmarks:
            self._bookmarks.append(self._current)
            self._refresh_rows()

    def _remove(self, path):
        if path in self._bookmarks:
            self._bookmarks.remove(path)
            self._refresh_rows()

    def get_bookmarks(self) -> list[str]:
        return self._bookmarks


class SyncDialog(Gtk.Dialog):
    """Configure and run real-time Matrix device sync."""

    def __init__(self, parent):
        super().__init__()
        self.set_title("Device Sync (Matrix)")
        self.set_transient_for(parent)
        self.set_modal(True)
        self.set_default_size(880, 700)
        self.add_button("Close", Gtk.ResponseType.CLOSE)
        self._parent = parent
        self._config = matrix_sync.load_config()
        self._client = None
        self._service = None
        self._alive = True
        self._send_stop = threading.Event()
        self.connect("destroy", self._on_destroy)

        box = _dialog_box(self)
        note = make_label(
            "Real Matrix transport over the client-server API - no simulated peers. "
            "Use an unencrypted private room (E2EE is not supported). The access token "
            "is stored in ~/.config/folder-clear/matrix.json with mode 600. "
            "Delivery speed is limited by your homeserver and network; the interface "
            "updates the moment an event arrives.",
            wrap=True,
            dim=True,
        )
        box.pack_start(note, False, False, 0)

        grid = Gtk.Grid(column_spacing=10, row_spacing=6)
        box.pack_start(grid, False, False, 0)
        row = 0

        def field(label, widget, row_index):
            grid.attach(make_label(label), 0, row_index, 1, 1)
            grid.attach(widget, 1, row_index, 1, 1)

        self._homeserver = Gtk.Entry()
        self._homeserver.set_placeholder_text("https://matrix.org")
        self._homeserver.set_text(self._config.homeserver)
        field("Homeserver", self._homeserver, row)
        row += 1

        self._token = Gtk.Entry()
        self._token.set_visibility(False)
        self._token.set_placeholder_text("Access token (syt_...)")
        self._token.set_text(self._config.access_token)
        self._token.set_icon_from_icon_name(
            Gtk.EntryIconPosition.SECONDARY, "view-reveal-symbolic"
        )
        self._token.set_icon_tooltip_text(
            Gtk.EntryIconPosition.SECONDARY, "Show / hide the token"
        )
        self._token.connect("icon-press", self._on_token_icon)
        field("Access token", self._token, row)
        row += 1

        self._room = Gtk.Entry()
        self._room.set_placeholder_text("!room:server or #alias:server")
        self._room.set_text(self._config.room_id)
        field("Room", self._room, row)
        row += 1

        download_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        self._download_dir = Gtk.Entry()
        self._download_dir.set_hexpand(True)
        self._download_dir.set_text(self._config.download_dir)
        browse = make_button(icon="folder-open-symbolic", tooltip="Choose folder")
        browse.connect("clicked", lambda _b: self._browse_downloads())
        download_row.pack_start(self._download_dir, True, True, 0)
        download_row.pack_start(browse, False, False, 0)
        field("Download to", download_row, row)
        row += 1

        self._auto_download = Gtk.CheckButton(label="Download incoming files automatically")
        self._auto_download.set_active(self._config.auto_download)
        grid.attach(self._auto_download, 1, row, 1, 1)

        buttons = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        self._connect_button = make_button(label="Connect", icon="network-transmit-receive-symbolic")
        self._connect_button.connect("clicked", lambda _b: self._connect())
        self._disconnect_button = make_button(label="Disconnect", icon="process-stop-symbolic")
        self._disconnect_button.set_sensitive(False)
        self._disconnect_button.connect("clicked", lambda _b: self._disconnect())
        self._send_button = make_button(label="Send Selected Files", icon="document-send-symbolic")
        self._send_button.set_sensitive(False)
        self._send_button.connect("clicked", lambda _b: self._send_files())
        self._activity_button = make_button(label="Share This Folder", icon="emblem-synchronizing-symbolic")
        self._activity_button.set_sensitive(False)
        self._activity_button.connect("clicked", lambda _b: self._send_activity())
        open_downloads = make_button(label="Open Downloads", icon="folder-download-symbolic")
        open_downloads.connect("clicked", lambda _b: self._open_downloads())
        for button in (
            self._connect_button,
            self._disconnect_button,
            self._send_button,
            self._activity_button,
            open_downloads,
        ):
            buttons.pack_start(button, False, False, 0)
        box.pack_start(buttons, False, False, 0)

        self._status = make_label("Not connected", dim=True, wrap=True)
        box.pack_start(self._status, False, False, 0)

        scroll = Gtk.ScrolledWindow()
        scroll.set_policy(Gtk.PolicyType.AUTOMATIC, Gtk.PolicyType.AUTOMATIC)
        self._view = Gtk.TextView()
        self._view.set_editable(False)
        self._view.set_monospace(True)
        self._view.set_wrap_mode(Gtk.WrapMode.WORD_CHAR)
        self._buffer = self._view.get_buffer()
        scroll.add(self._view)
        box.pack_start(scroll, True, True, 0)
        self.show_all()

    def _on_destroy(self, *_args):
        self._alive = False
        self._send_stop.set()
        self._disconnect(silent=True)

    def _on_token_icon(self, entry, position, _event):
        if position != Gtk.EntryIconPosition.SECONDARY:
            return
        visible = not entry.get_visibility()
        entry.set_visibility(visible)
        entry.set_icon_from_icon_name(
            Gtk.EntryIconPosition.SECONDARY,
            "view-conceal-symbolic" if visible else "view-reveal-symbolic",
        )

    def _browse_downloads(self):
        chooser = Gtk.FileChooserDialog(
            "Download folder",
            self,
            Gtk.FileChooserAction.SELECT_FOLDER,
            ("Cancel", Gtk.ResponseType.CANCEL, "Select", Gtk.ResponseType.OK),
        )
        if chooser.run() == Gtk.ResponseType.OK:
            self._download_dir.set_text(chooser.get_filename() or "")
        chooser.destroy()

    def _feed(self, text: str) -> bool:
        if not self._alive:
            return False
        stamp = time.strftime("%H:%M:%S")
        self._buffer.insert(self._buffer.get_end_iter(), f"[{stamp}] {text}\n")
        mark = self._buffer.create_mark(None, self._buffer.get_end_iter(), False)
        self._view.scroll_mark_onscreen(mark)
        return False

    def _set_status(self, text: str) -> bool:
        if self._alive:
            self._status.set_text(text)
        return False

    def _read_form(self) -> matrix_sync.MatrixConfig:
        config = self._config
        config.homeserver = self._homeserver.get_text().strip()
        config.access_token = self._token.get_text().strip()
        config.room_id = self._room.get_text().strip()
        config.download_dir = self._download_dir.get_text().strip() or os.path.join(
            core.user_home(), "Downloads", "FolderClearSync"
        )
        config.auto_download = self._auto_download.get_active()
        matrix_sync.save_config(config)
        return config

    def _connect(self):
        config = self._read_form()
        if not config.homeserver or not config.access_token or not config.room_id:
            self._feed("Homeserver, access token and room are required.")
            return
        self._disconnect(silent=True)
        self._set_status("Connecting...")
        self._connect_button.set_sensitive(False)
        threading.Thread(
            target=self._connect_worker, args=(config,), daemon=True
        ).start()

    def _connect_worker(self, config):
        try:
            client = matrix_sync.MatrixClient(config.homeserver, config.access_token)
            who = client.whoami()
            room_id = client.resolve_room_id(config.room_id)
        except Exception as exc:  # noqa: BLE001 - shown in the UI
            GLib.idle_add(self._connect_failed, str(exc))
            return
        GLib.idle_add(self._connected, client, room_id, who, config)

    def _connect_failed(self, message: str) -> bool:
        if not self._alive:
            return False
        self._set_status(f"Connection failed: {message}")
        self._connect_button.set_sensitive(True)
        return False

    def _connected(self, client, room_id, who, config) -> bool:
        if not self._alive:
            return False
        self._client = client
        config.room_id = room_id
        config.user_id = who.get("user_id", "")
        self._config = config
        matrix_sync.save_config(config)
        self._room.set_text(room_id)

        def save_since(token):
            self._config.since = token
            matrix_sync.save_config(self._config)

        self._service = matrix_sync.MatrixSyncService(
            client,
            room_id,
            since=config.since,
            on_event=self._on_sync_event,
            on_status=self._on_sync_status,
            on_file=self._on_sync_file,
            auto_download=config.auto_download,
            download_dir=config.download_dir,
            save_since=save_since,
        )
        self._service.start()
        self._connect_button.set_sensitive(False)
        self._disconnect_button.set_sensitive(True)
        self._send_button.set_sensitive(True)
        self._activity_button.set_sensitive(True)
        self._set_status(
            f"Connected as {who.get('user_id', '?')} ({who.get('device_id', '?')})"
        )
        self._feed(f"Connected to {config.homeserver} - room {room_id}")
        return False

    def _on_sync_event(self, text: str):
        GLib.idle_add(self._feed, text)

    def _on_sync_status(self, text: str):
        GLib.idle_add(self._set_status, text)

    def _on_sync_file(self, path: str, content: dict):
        GLib.idle_add(self._feed, f"Saved incoming file: {path}")

    def _disconnect(self, silent: bool = False):
        self._send_stop.set()
        if self._service is not None:
            self._service.stop()
            self._service = None
        self._client = None
        if hasattr(self, "_connect_button"):
            self._connect_button.set_sensitive(True)
            self._disconnect_button.set_sensitive(False)
            self._send_button.set_sensitive(False)
            self._activity_button.set_sensitive(False)
        if not silent:
            self._set_status("Disconnected")
            self._feed("Disconnected")

    def _send_files(self):
        if self._client is None or self._service is None:
            return
        targets = self._parent._collect_targets()
        if not targets:
            self._feed("Nothing is selected in the main window.")
            return
        client = self._client
        room_id = self._service.room_id
        self._send_stop = threading.Event()
        stop = self._send_stop

        def work():
            sent = matrix_sync.send_paths(
                client,
                room_id,
                targets,
                on_status=self._on_sync_status,
                stop_event=stop,
            )
            GLib.idle_add(self._feed, f"Finished sending {len(sent)} file(s).")

        threading.Thread(target=work, daemon=True).start()

    def _send_activity(self):
        if self._client is None or self._service is None:
            return
        client = self._client
        room_id = self._service.room_id
        path = self._parent.current_path

        def work():
            try:
                matrix_sync.send_activity(client, room_id, "Shared folder", path)
                GLib.idle_add(self._feed, f"Shared folder activity: {path}")
            except Exception as exc:  # noqa: BLE001
                GLib.idle_add(self._set_status, f"Could not share: {exc}")

        threading.Thread(target=work, daemon=True).start()

    def _open_downloads(self):
        directory = self._download_dir.get_text().strip() or os.path.join(
            core.user_home(), "Downloads", "FolderClearSync"
        )
        try:
            os.makedirs(directory, exist_ok=True)
            subprocess.Popen(
                ["xdg-open", directory],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                start_new_session=True,
            )
        except OSError as exc:
            self._set_status(f"Cannot open: {exc}")


class DockerDialog(Gtk.Dialog):
    """Inspect and clean Docker images, containers, volumes and caches."""

    def __init__(self, parent):
        super().__init__()
        self.set_title("Docker Images & Caches")
        self.set_transient_for(parent)
        self.set_modal(True)
        self.set_default_size(1020, 760)
        self.add_button("Close", Gtk.ResponseType.CLOSE)
        self._parent = parent
        self._alive = True
        self._busy = False
        self._runner = docker_tools.DockerRunner(False)
        self._images: list[docker_tools.DockerImage] = []
        self._containers: list[docker_tools.DockerContainer] = []
        self._volumes: list[docker_tools.DockerVolume] = []
        self._image_checked: set[str] = set()
        self._container_checked: set[str] = set()
        self._volume_checked: set[str] = set()
        self.connect("destroy", self._on_destroy)

        box = _dialog_box(self)
        if not docker_tools.docker_available():
            message = make_label(
                "Docker was not found on this system.\n\n"
                "Install Docker Engine first (Ubuntu: sudo apt install docker.io "
                "or follow docs.docker.com), start the daemon, and reopen this window.",
                wrap=True,
            )
            box.pack_start(message, False, False, 0)
            self.show_all()
            return

        top = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        refresh = make_button(label="Refresh", icon="view-refresh-symbolic")
        refresh.connect("clicked", lambda _b: self._reload())
        top.pack_start(refresh, False, False, 0)
        self._admin = Gtk.CheckButton(
            label="Run Docker commands with administrator rights (pkexec)"
        )
        self._admin.set_tooltip_text(
            "Use this when the Docker daemon socket is only readable by root. "
            "Each command group asks for your password."
        )
        if not docker_tools.pkexec_available():
            self._admin.set_sensitive(False)
            self._admin.set_tooltip_text("pkexec is not installed")
        self._admin.connect("toggled", self._on_admin_toggled)
        top.pack_start(self._admin, False, False, 0)
        self._status = make_label("", dim=True, ellipsize=Pango.EllipsizeMode.END)
        self._status.set_hexpand(True)
        top.pack_end(self._status, True, True, 0)
        box.pack_start(top, False, False, 0)

        self._notebook = Gtk.Notebook()
        self._notebook.append_page(self._build_images_page(), Gtk.Label(label="Images"))
        self._notebook.append_page(
            self._build_containers_page(), Gtk.Label(label="Containers")
        )
        self._notebook.append_page(self._build_volumes_page(), Gtk.Label(label="Volumes"))
        self._notebook.append_page(self._build_cache_page(), Gtk.Label(label="Cache & Summary"))
        box.pack_start(self._notebook, True, True, 0)

        log_frame = Gtk.Frame()
        log_frame.set_label("Command log")
        log_scroll = Gtk.ScrolledWindow()
        log_scroll.set_policy(Gtk.PolicyType.AUTOMATIC, Gtk.PolicyType.AUTOMATIC)
        log_scroll.set_min_content_height(130)
        self._log_view = Gtk.TextView()
        self._log_view.set_editable(False)
        self._log_view.set_monospace(True)
        self._log_view.set_cursor_visible(False)
        self._log_view.set_wrap_mode(Gtk.WrapMode.WORD_CHAR)
        self._log_buffer = self._log_view.get_buffer()
        log_scroll.add(self._log_view)
        log_frame.add(log_scroll)
        log_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        clear = make_button(label="Clear Log")
        clear.connect("clicked", lambda _b: self._log_buffer.set_text(""))
        log_row.pack_end(clear, False, False, 0)
        log_frame_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        log_frame_box.pack_start(log_frame, True, True, 0)
        log_frame_box.pack_start(log_row, False, False, 0)
        box.pack_start(log_frame_box, False, False, 0)
        self.show_all()
        self._reload()

    # -- infrastructure ----------------------------------------------------

    def _on_destroy(self, *_args):
        self._alive = False

    def _log(self, text: str) -> bool:
        if not self._alive:
            return False
        self._log_buffer.insert(self._log_buffer.get_end_iter(), text + "\n")
        mark = self._log_buffer.create_mark(
            None, self._log_buffer.get_end_iter(), False
        )
        self._log_view.scroll_mark_onscreen(mark)
        return False

    def _log_async(self, text: str):
        GLib.idle_add(self._log, text)

    def _set_status(self, text: str) -> bool:
        if self._alive:
            self._status.set_text(text)
        return False

    def _reload(self):
        if self._busy or not self._alive:
            return
        self._busy = True
        self._set_status("Loading Docker information...")
        runner = self._runner
        self._image_checked.clear()
        self._container_checked.clear()
        self._volume_checked.clear()

        def work():
            data = {}
            errors = []
            jobs = (
                ("images", ["image", "ls", "--no-trunc", "--format", "{{json .}}"]),
                ("containers", ["ps", "-a", "--no-trunc", "--format", "{{json .}}"]),
                ("volumes", ["volume", "ls", "--format", "{{json .}}"]),
                ("summary", ["system", "df", "--format", "{{json .}}"]),
            )
            for key, args in jobs:
                result = runner.run(args, timeout=120)
                if result.ok:
                    data[key] = result.stdout
                else:
                    errors.append(f"{key}: {result.stderr.strip() or 'command failed'}")
            volume_details = {}
            if data.get("volumes"):
                names = [v.name for v in docker_tools.parse_volumes(data["volumes"])]
                for start in range(0, len(names), 50):
                    chunk = names[start : start + 50]
                    result = runner.run(
                        [
                            "volume",
                            "inspect",
                            "--format",
                            "{{.Name}}\t{{.Driver}}\t{{.Mountpoint}}",
                        ]
                        + chunk,
                        timeout=120,
                    )
                    if result.ok:
                        volume_details.update(
                            docker_tools.parse_volume_inspect(result.stdout)
                        )
            GLib.idle_add(self._apply_reload, data, errors, volume_details)

        threading.Thread(target=work, daemon=True).start()

    def _apply_reload(self, data, errors, volume_details) -> bool:
        if not self._alive:
            return False
        self._images = docker_tools.parse_images(data.get("images", ""))
        self._containers = docker_tools.parse_containers(data.get("containers", ""))
        self._volumes = docker_tools.parse_volumes(data.get("volumes", ""))
        for volume in self._volumes:
            if volume.name in volume_details:
                volume.driver, volume.mountpoint = volume_details[volume.name]
        self._populate_images()
        self._populate_containers()
        self._populate_volumes()
        self._populate_summary(docker_tools.parse_summary(data.get("summary", "")))
        for error in errors:
            self._log("ERROR: " + error)
        if any(docker_tools.permission_problem(error) for error in errors):
            self._log(
                "Permission denied: enable the administrator toggle above, or add "
                "your user to the docker group (sudo usermod -aG docker $USER) and log in again."
            )
        self._set_status(
            f"{len(self._images)} images, {len(self._containers)} containers, "
            f"{len(self._volumes)} volumes"
        )
        self._busy = False
        return False

    # -- pages -------------------------------------------------------------

    def _build_images_page(self):
        page = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        bar = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        self._image_filter = Gtk.SearchEntry()
        self._image_filter.set_placeholder_text("Filter images...")
        self._image_filter.connect("search-changed", lambda _e: self._populate_images())
        bar.pack_start(self._image_filter, True, True, 0)
        self._only_dangling = Gtk.CheckButton(label="Dangling only")
        self._only_dangling.connect("toggled", lambda _c: self._populate_images())
        bar.pack_start(self._only_dangling, False, False, 0)
        delete = make_button(
            label="Delete Selected", icon="user-trash-symbolic", style="danger"
        )
        delete.connect("clicked", lambda _b: self._delete_images())
        bar.pack_start(delete, False, False, 0)
        prune_dangling = make_button(label="Prune Dangling")
        prune_dangling.set_tooltip_text("docker image prune -f")
        prune_dangling.connect("clicked", lambda _b: self._prune_images(False))
        bar.pack_start(prune_dangling, False, False, 0)
        prune_unused = make_button(label="Prune Unused Images")
        prune_unused.set_tooltip_text("docker image prune -a -f")
        prune_unused.connect("clicked", lambda _b: self._prune_images(True))
        bar.pack_start(prune_unused, False, False, 0)
        page.pack_start(bar, False, False, 0)

        self._image_store = Gtk.ListStore(
            bool, str, str, str, GObject.TYPE_INT64, str, str
        )
        tree = Gtk.TreeView(model=self._image_store)
        toggle = Gtk.CellRendererToggle()
        toggle.connect("toggled", self._on_image_toggled)
        tree.append_column(Gtk.TreeViewColumn("", toggle, active=0))
        for index, title, expand in (
            (1, "Repository", True),
            (2, "Tag", False),
            (4, "Size", False),
            (5, "Created", False),
            (6, "Image ID", False),
        ):
            renderer = Gtk.CellRendererText()
            renderer.set_property("ellipsize", Pango.EllipsizeMode.MIDDLE)
            if index == 4:
                renderer.set_property("xalign", 1.0)
                column = Gtk.TreeViewColumn(title, renderer)
                column.set_cell_data_func(
                    renderer,
                    lambda _c, cell, model, it, _d: cell.set_property(
                        "text", core.human_size(model.get_value(it, 4))
                    ),
                )
            elif index == 6:
                column = Gtk.TreeViewColumn(title, renderer)
                column.set_cell_data_func(
                    renderer,
                    lambda _c, cell, model, it, _d: cell.set_property(
                        "text", model.get_value(it, 6).replace("sha256:", "")[:12]
                    ),
                )
            else:
                column = Gtk.TreeViewColumn(title, renderer, text=index)
            column.set_resizable(True)
            column.set_expand(expand)
            tree.append_column(column)
        tree.get_selection().set_mode(Gtk.SelectionMode.MULTIPLE)
        self._image_tree = tree
        scroll = Gtk.ScrolledWindow()
        scroll.set_policy(Gtk.PolicyType.AUTOMATIC, Gtk.PolicyType.AUTOMATIC)
        scroll.add(tree)
        page.pack_start(scroll, True, True, 0)
        self._image_summary = make_label("", dim=True)
        page.pack_start(self._image_summary, False, False, 0)
        return page

    def _build_containers_page(self):
        page = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        bar = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        self._container_filter = Gtk.SearchEntry()
        self._container_filter.set_placeholder_text("Filter containers...")
        self._container_filter.connect(
            "search-changed", lambda _e: self._populate_containers()
        )
        bar.pack_start(self._container_filter, True, True, 0)
        self._only_stopped = Gtk.CheckButton(label="Stopped only")
        self._only_stopped.connect("toggled", lambda _c: self._populate_containers())
        bar.pack_start(self._only_stopped, False, False, 0)
        stop = make_button(label="Stop Selected", icon="process-stop-symbolic")
        stop.connect("clicked", lambda _b: self._stop_containers())
        bar.pack_start(stop, False, False, 0)
        remove = make_button(
            label="Remove Selected", icon="user-trash-symbolic", style="danger"
        )
        remove.connect("clicked", lambda _b: self._delete_containers())
        bar.pack_start(remove, False, False, 0)
        prune = make_button(label="Prune Stopped")
        prune.set_tooltip_text("docker container prune -f")
        prune.connect("clicked", lambda _b: self._prune_containers())
        bar.pack_start(prune, False, False, 0)
        page.pack_start(bar, False, False, 0)

        self._container_store = Gtk.ListStore(bool, str, str, str, str, str)
        tree = Gtk.TreeView(model=self._container_store)
        toggle = Gtk.CellRendererToggle()
        toggle.connect("toggled", self._on_container_toggled)
        tree.append_column(Gtk.TreeViewColumn("", toggle, active=0))
        for index, title, expand in (
            (1, "Name", True),
            (2, "Image", True),
            (3, "State", False),
            (4, "Status", True),
            (5, "Container ID", False),
        ):
            renderer = Gtk.CellRendererText()
            renderer.set_property("ellipsize", Pango.EllipsizeMode.END)
            if index == 5:
                column = Gtk.TreeViewColumn(title, renderer)
                column.set_cell_data_func(
                    renderer,
                    lambda _c, cell, model, it, _d: cell.set_property(
                        "text", model.get_value(it, 5)[:12]
                    ),
                )
            else:
                column = Gtk.TreeViewColumn(title, renderer, text=index)
            column.set_resizable(True)
            column.set_expand(expand)
            tree.append_column(column)
        tree.get_selection().set_mode(Gtk.SelectionMode.MULTIPLE)
        self._container_tree = tree
        scroll = Gtk.ScrolledWindow()
        scroll.set_policy(Gtk.PolicyType.AUTOMATIC, Gtk.PolicyType.AUTOMATIC)
        scroll.add(tree)
        page.pack_start(scroll, True, True, 0)
        self._container_summary = make_label("", dim=True)
        page.pack_start(self._container_summary, False, False, 0)
        return page

    def _build_volumes_page(self):
        page = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        warning = make_label(
            "Volumes hold persistent data (databases, uploads, configs). Removing them is permanent.",
            wrap=True,
        )
        warning.get_style_context().add_class("warning-label")
        page.pack_start(warning, False, False, 0)
        bar = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        self._volume_filter = Gtk.SearchEntry()
        self._volume_filter.set_placeholder_text("Filter volumes...")
        self._volume_filter.connect("search-changed", lambda _e: self._populate_volumes())
        bar.pack_start(self._volume_filter, True, True, 0)
        remove = make_button(
            label="Delete Selected", icon="user-trash-symbolic", style="danger"
        )
        remove.connect("clicked", lambda _b: self._delete_volumes())
        bar.pack_start(remove, False, False, 0)
        prune = make_button(label="Prune Unused Volumes")
        prune.set_tooltip_text("docker volume prune -f")
        prune.connect("clicked", lambda _b: self._prune_volumes())
        bar.pack_start(prune, False, False, 0)
        page.pack_start(bar, False, False, 0)

        self._volume_store = Gtk.ListStore(bool, str, str, str)
        tree = Gtk.TreeView(model=self._volume_store)
        toggle = Gtk.CellRendererToggle()
        toggle.connect("toggled", self._on_volume_toggled)
        tree.append_column(Gtk.TreeViewColumn("", toggle, active=0))
        for index, title, expand in ((1, "Name", True), (2, "Driver", False), (3, "Mountpoint", True)):
            renderer = Gtk.CellRendererText()
            renderer.set_property("ellipsize", Pango.EllipsizeMode.MIDDLE)
            column = Gtk.TreeViewColumn(title, renderer, text=index)
            column.set_resizable(True)
            column.set_expand(expand)
            tree.append_column(column)
        tree.get_selection().set_mode(Gtk.SelectionMode.MULTIPLE)
        self._volume_tree = tree
        scroll = Gtk.ScrolledWindow()
        scroll.set_policy(Gtk.PolicyType.AUTOMATIC, Gtk.PolicyType.AUTOMATIC)
        scroll.add(tree)
        page.pack_start(scroll, True, True, 0)
        self._volume_summary = make_label("", dim=True)
        page.pack_start(self._volume_summary, False, False, 0)
        return page

    def _build_cache_page(self):
        page = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        self._summary_store = Gtk.ListStore(str, str, str, str, str)
        tree = Gtk.TreeView(model=self._summary_store)
        for index, title in enumerate(("Type", "Total", "Active", "Size", "Reclaimable")):
            renderer = Gtk.CellRendererText()
            if index >= 3:
                renderer.set_property("xalign", 1.0)
            column = Gtk.TreeViewColumn(title, renderer, text=index)
            column.set_resizable(True)
            tree.append_column(column)
        scroll = Gtk.ScrolledWindow()
        scroll.set_policy(Gtk.PolicyType.AUTOMATIC, Gtk.PolicyType.NEVER)
        scroll.set_min_content_height(150)
        scroll.add(tree)
        page.pack_start(scroll, False, False, 0)

        note = make_label(
            "Pruning is irreversible. Docker removes only what the chosen command "
            "considers unused; in-use resources are kept.",
            wrap=True,
            dim=True,
        )
        page.pack_start(note, False, False, 0)
        grid = Gtk.Grid(column_spacing=8, row_spacing=8)
        actions = (
            ("Prune Build Cache", "docker builder prune -f", lambda: self._prune_build_cache(), False),
            ("Prune Stopped Containers", "docker container prune -f", lambda: self._prune_containers(), False),
            ("Prune Dangling Images", "docker image prune -f", lambda: self._prune_images(False), False),
            ("Prune Unused Networks", "docker network prune -f", lambda: self._prune_networks(), False),
            ("System Prune", "docker system prune -f", lambda: self._system_prune(), True),
        )
        for index, (label, hint, callback, dangerous) in enumerate(actions):
            button = make_button(label=label, tooltip=hint, style="danger" if dangerous else None)
            button.connect("clicked", lambda _b, cb=callback: cb())
            grid.attach(button, index % 3, index // 3, 1, 1)
        page.pack_start(grid, False, False, 0)
        return page

    # -- population --------------------------------------------------------

    def _populate_images(self):
        query = (self._image_filter.get_text() or "").lower()
        only_dangling = self._only_dangling.get_active()
        self._image_store.clear()
        total = 0
        shown = 0
        for image in self._images:
            total += image.size
            if only_dangling and not image.dangling:
                continue
            haystack = f"{image.repository}:{image.tag} {image.id}".lower()
            if query and query not in haystack:
                continue
            self._image_store.append(
                (
                    image.id in self._image_checked,
                    image.repository,
                    image.tag,
                    core.human_size(image.size),
                    image.size,
                    image.created,
                    image.id,
                )
            )
            shown += 1
        dangling = sum(1 for image in self._images if image.dangling)
        self._image_summary.set_text(
            f"{len(self._images)} image(s), {core.human_size(total)} total, "
            f"{dangling} dangling - showing {shown}"
        )

    def _populate_containers(self):
        query = (self._container_filter.get_text() or "").lower()
        only_stopped = self._only_stopped.get_active()
        self._container_store.clear()
        shown = 0
        for container in self._containers:
            if only_stopped and container.running:
                continue
            haystack = f"{container.name} {container.image} {container.id}".lower()
            if query and query not in haystack:
                continue
            self._container_store.append(
                (
                    container.id in self._container_checked,
                    container.name,
                    container.image,
                    container.state,
                    container.status,
                    container.id,
                )
            )
            shown += 1
        running = sum(1 for c in self._containers if c.running)
        self._container_summary.set_text(
            f"{len(self._containers)} container(s), {running} running, "
            f"{len(self._containers) - running} stopped - showing {shown}"
        )

    def _populate_volumes(self):
        query = (self._volume_filter.get_text() or "").lower()
        self._volume_store.clear()
        for volume in self._volumes:
            if query and query not in f"{volume.name} {volume.driver}".lower():
                continue
            self._volume_store.append(
                (
                    volume.name in self._volume_checked,
                    volume.name,
                    volume.driver,
                    volume.mountpoint or "-",
                )
            )
        self._volume_summary.set_text(f"{len(self._volumes)} volume(s)")

    def _populate_summary(self, rows):
        self._summary_store.clear()
        for row in rows:
            self._summary_store.append(
                (row.kind, row.total, row.active, row.size, row.reclaimable)
            )

    # -- checkboxes --------------------------------------------------------

    def _toggle_row(self, store, tree_path, id_column, checked_set):
        tree_iter = store.get_iter(tree_path)
        if tree_iter is None:
            return
        new_value = not store.get_value(tree_iter, 0)
        store.set_value(tree_iter, 0, new_value)
        item_id = store.get_value(tree_iter, id_column)
        if new_value:
            checked_set.add(item_id)
        else:
            checked_set.discard(item_id)

    def _on_image_toggled(self, _renderer, path):
        self._toggle_row(self._image_store, path, 6, self._image_checked)

    def _on_container_toggled(self, _renderer, path):
        self._toggle_row(self._container_store, path, 5, self._container_checked)

    def _on_volume_toggled(self, _renderer, path):
        self._toggle_row(self._volume_store, path, 1, self._volume_checked)

    def _targets(self, store, tree, id_column):
        """Checked rows that are currently visible, else selected rows."""
        chosen = []
        tree_iter = store.iter_first()
        while tree_iter is not None:
            if store.get_value(tree_iter, 0):
                value = store.get_value(tree_iter, id_column)
                if value:
                    chosen.append(value)
            tree_iter = store.iter_next(tree_iter)
        if chosen:
            return list(dict.fromkeys(chosen))
        model, rows = tree.get_selection().get_selected_rows()
        for tree_path in rows:
            tree_iter = model.get_iter(tree_path)
            if tree_iter is not None:
                value = model.get_value(tree_iter, id_column)
                if value:
                    chosen.append(value)
        return list(dict.fromkeys(chosen))

    # -- confirmations -----------------------------------------------------

    def _confirm(self, title: str, message: str, danger: bool = False) -> bool:
        dialog = Gtk.MessageDialog(
            self,
            0,
            Gtk.MessageType.WARNING if danger else Gtk.MessageType.QUESTION,
            Gtk.ButtonsType.NONE,
            title,
        )
        dialog.format_secondary_text(message)
        dialog.add_button("Cancel", Gtk.ResponseType.CANCEL)
        ok_button = dialog.add_button("Delete", Gtk.ResponseType.YES)
        dialog.set_default_response(Gtk.ResponseType.CANCEL)
        if danger:
            ok_button.set_sensitive(False)
            check = Gtk.CheckButton(
                label="I understand this permanently deletes data"
            )
            check.connect(
                "toggled", lambda c: ok_button.set_sensitive(c.get_active())
            )
            dialog.get_content_area().pack_start(check, False, False, 6)
        dialog.show_all()
        response = dialog.run()
        confirmed = response == Gtk.ResponseType.YES
        dialog.destroy()
        return confirmed

    def _info(self, title: str, text: str):
        dialog = Gtk.MessageDialog(
            self, 0, Gtk.MessageType.INFO, Gtk.ButtonsType.OK, title
        )
        dialog.format_secondary_text(text)
        dialog.run()
        dialog.destroy()

    # -- actions -----------------------------------------------------------

    def _delete_images(self):
        ids = self._targets(self._image_store, self._image_tree, 6)
        if not ids:
            self._info("Delete images", "Tick an image or select a row first.")
            return
        if not self._confirm(
            f"Delete {len(ids)} image(s)?",
            "docker image rm " + " ".join(i.replace("sha256:", "")[:12] for i in ids[:10])
            + "\n\nImages used by containers cannot be removed until those containers are gone.",
        ):
            return
        self._run_commands("Delete images", [["image", "rm"] + ids])

    def _prune_images(self, all_images: bool):
        if all_images:
            title = "Remove ALL unused images?"
            message = (
                "docker image prune -a -f\n\n"
                "Every image not used by a container is deleted - tagged or not. "
                "You will have to pull them again."
            )
        else:
            title = "Remove dangling images?"
            message = "docker image prune -f\n\nUntagged layers without a name are deleted."
        if not self._confirm(title, message, danger=all_images):
            return
        args = ["image", "prune"] + (["-a"] if all_images else []) + ["-f"]
        self._run_commands(title, [args])

    def _stop_containers(self):
        ids = self._targets(self._container_store, self._container_tree, 5)
        if not ids:
            self._info("Stop containers", "Tick a container or select a row first.")
            return
        if not self._confirm(f"Stop {len(ids)} container(s)?", "docker stop ..."):
            return
        self._run_commands("Stop containers", [["stop"] + ids])

    def _delete_containers(self):
        ids = self._targets(self._container_store, self._container_tree, 5)
        if not ids:
            self._info("Remove containers", "Tick a container or select a row first.")
            return
        if not self._confirm(
            f"Remove {len(ids)} container(s)?",
            "docker rm ...\n\nRunning containers are not removed - stop them first. "
            "Their writable layer is lost forever.",
        ):
            return
        self._run_commands("Remove containers", [["rm"] + ids])

    def _prune_containers(self):
        if not self._confirm(
            "Remove all stopped containers?",
            "docker container prune -f\n\nEvery stopped container and its writable layer is deleted.",
        ):
            return
        self._run_commands("Prune containers", [["container", "prune", "-f"]])

    def _delete_volumes(self):
        names = self._targets(self._volume_store, self._volume_tree, 1)
        if not names:
            self._info("Delete volumes", "Tick a volume or select a row first.")
            return
        if not self._confirm(
            f"Delete {len(names)} volume(s)?",
            "docker volume rm " + " ".join(names[:8]) + "\n\n"
            "Volume data cannot be recovered. Containers using them must be removed first.",
            danger=True,
        ):
            return
        self._run_commands("Delete volumes", [["volume", "rm"] + names])

    def _prune_volumes(self):
        if not self._confirm(
            "Remove all unused volumes?",
            "docker volume prune -f\n\nEvery volume not used by a container is destroyed. "
            "Anonymous volumes from removed containers are often included.",
            danger=True,
        ):
            return
        self._run_commands("Prune volumes", [["volume", "prune", "-f"]])

    def _prune_build_cache(self):
        if not self._confirm(
            "Remove unused build cache?",
            "docker builder prune -f\n\nBuild layers not used by images are deleted.",
        ):
            return
        self._run_commands("Prune build cache", [["builder", "prune", "-f"]])

    def _prune_networks(self):
        if not self._confirm(
            "Remove unused networks?",
            "docker network prune -f",
        ):
            return
        self._run_commands("Prune networks", [["network", "prune", "-f"]])

    def _system_prune(self):
        if not self._confirm(
            "Prune everything unused?",
            "docker system prune -f\n\nRemoves stopped containers, unused networks, "
            "dangling images and unused build cache. Named volumes are kept.",
            danger=True,
        ):
            return
        self._run_commands("System prune", [["system", "prune", "-f"]])

    # -- command execution -------------------------------------------------

    def _run_commands(self, title: str, commands):
        if self._busy:
            return
        self._busy = True
        runner = self._runner
        self._log(f"== {title} ==")
        self._set_status(f"Running: {title} ...")

        def work():
            ok = True
            for command in commands:
                self._log_async(
                    "$ " + " ".join(runner.base_command() + command)
                )
                result = runner.run(command, timeout=900)
                if result.stdout.strip():
                    self._log_async(result.stdout.rstrip())
                if result.stderr.strip():
                    self._log_async(result.stderr.rstrip())
                if not result.ok:
                    ok = False
            GLib.idle_add(self._commands_done, title, ok)

        threading.Thread(target=work, daemon=True).start()

    def _commands_done(self, title: str, ok: bool) -> bool:
        if not self._alive:
            return False
        self._busy = False
        self._log(f"-- {title}: {'done' if ok else 'finished with errors'}")
        self._set_status(f"{title}: {'done' if ok else 'finished with errors'}")
        self._reload()
        return False

    def _on_admin_toggled(self, check):
        self._runner = docker_tools.DockerRunner(check.get_active())
        self._log(
            "Administrator mode enabled - Docker commands run through pkexec."
            if check.get_active()
            else "Administrator mode disabled - Docker commands run as your user."
        )
        self._reload()


# ---------------------------------------------------------------------------
# Main window
# ---------------------------------------------------------------------------


class FolderClearWindow(Gtk.ApplicationWindow):
    def __init__(self, application, options):
        super().__init__(application=application)
        self.options = options
        self.settings_data = core.load_settings()
        self.dark = (
            True
            if getattr(options, "dark", False)
            else False
            if getattr(options, "light", False)
            else self.settings_data.get("theme", "dark") == "dark"
        )
        self.dry_run = bool(
            getattr(options, "dry_run", False) or self.settings_data.get("dry_run", False)
        )
        self.show_hidden = bool(self.settings_data.get("show_hidden", True))
        self.show_inspector = bool(self.settings_data.get("show_inspector", True))
        self.sidebar_visible = bool(self.settings_data.get("sidebar_visible", True))
        self.live_watch = bool(self.settings_data.get("live_watch", False))
        self.bookmarks = [
            p for p in (self.settings_data.get("bookmarks") or []) if isinstance(p, str)
        ]
        self.search_mode = str(self.settings_data.get("search_mode", "contains") or "contains")
        if self.search_mode not in ("contains", "glob", "regex"):
            self.search_mode = "contains"
        self.sort_key = "name"

        self.current_path = "/"
        self._root_total = 0
        self._root_scanned = False
        self._closing = False
        self.sidebar_width = int(self.settings_data.get("sidebar_width", 235) or 235)
        self._resizing_sidebar = False
        self._resizing_inspector = False
        self._checked: set[str] = set()
        self._size_by_path: dict[str, int] = {}
        self._row_refs: dict[str, Gtk.TreeRowReference] = {}
        self._sidebar_rows: dict[str, Gtk.ListBoxRow] = {}
        self._inspector_path: str | None = None
        self._inspector_token = 0
        self._inspector_timeout = 0
        self._inspector_stop: threading.Event | None = None
        self._search_event: threading.Event | None = None
        self._search_timeout = 0
        self._icon_cache: dict[tuple, str] = {}
        self._theme_guard = False
        self._css_provider = None
        self._history: list[str] = []
        self._history_index = -1
        self._watcher = None
        self._watch_timeout = 0
        self._background_active = False
        self._compact = None
        self._phone = None
        self._toolbar_secondary: list[Gtk.Button] = []
        self._toolbar_labels: list[tuple[Gtk.Button, str]] = []
        self._header_secondary: list[Gtk.Button] = []
        self._sidebar_menu_item = None
        self._dry_run_menu_item = None
        self._hidden_menu_item = None
        self._dry_run_guard = False
        self._sidebar_guard = False
        self._hidden_guard = False

        self._scan_event = threading.Event()
        self.size_scanner = core.SizeScanner(4)
        self._mounts = core.read_mounts()

        self.set_title(core.APP_NAME)
        icon_file = os.path.join(
            os.path.dirname(os.path.abspath(__file__)),
            "data",
            "icons",
            "io.github.ahmedbakr78.FolderClear-128.png",
        )
        if os.path.isfile(icon_file):
            try:
                self.set_icon_from_file(icon_file)
            except GLib.Error:
                pass
        else:
            self.set_icon_name(core.APP_ID)
        self.set_default_size(
            int(self.settings_data.get("window_width", 1280) or 1280),
            int(self.settings_data.get("window_height", 820) or 820),
        )
        self.set_size_request(380, 420)

        self._build_header()
        self._build_toolbar()
        self._build_body()
        self._build_statusbar()
        self._build_shortcuts()
        self._apply_theme(self.dark, save=False)
        self._apply_inspector_visibility(self.show_inspector, save=False)

        start_path = (
            getattr(options, "path", None)
            or self.settings_data.get("last_path")
            or "/"
        )
        start_path = core.normalize_path(os.path.expanduser(str(start_path)))
        if not os.path.isdir(start_path):
            start_path = "/"
        self.navigate(start_path, remember=False)
        self.connect("destroy", self._on_destroy)

    # -- UI construction ---------------------------------------------------

    def _build_header(self):
        header = Gtk.HeaderBar()
        header.set_show_close_button(True)
        header.set_title(core.APP_NAME)
        self.set_titlebar(header)

        self.sidebar_button = make_button(
            icon=self._first_icon("view-sidebar-symbolic", "view-list-symbolic"),
            tooltip="Show / hide the sidebar (F9)",
        )
        self.sidebar_button.connect("clicked", lambda _b: self._toggle_sidebar())
        header.pack_start(self.sidebar_button)

        self.back_button = make_button(icon="go-previous-symbolic", tooltip="Back (Alt+Left)")
        self.back_button.set_sensitive(False)
        self.back_button.connect("clicked", lambda _b: self._go_back())
        header.pack_start(self.back_button)

        self.forward_button = make_button(icon="go-next-symbolic", tooltip="Forward (Alt+Right)")
        self.forward_button.set_sensitive(False)
        self.forward_button.connect("clicked", lambda _b: self._go_forward())
        header.pack_start(self.forward_button)

        self.up_button = make_button(
            icon="go-up-symbolic", tooltip="Parent folder (Alt+Up)"
        )
        self.up_button.connect("clicked", lambda _b: self._go_up())
        header.pack_start(self.up_button)

        self.home_button = make_button(icon="go-home-symbolic", tooltip="Home folder")
        self.home_button.connect("clicked", lambda _b: self.navigate(core.user_home()))
        header.pack_start(self.home_button)

        self.path_entry = Gtk.Entry()
        self.path_entry.set_placeholder_text("/path/to/folder")
        self.path_entry.set_hexpand(True)
        self.path_entry.set_width_chars(40)
        self.path_entry.set_icon_from_icon_name(
            Gtk.EntryIconPosition.PRIMARY, "folder-symbolic"
        )
        self.path_entry.set_icon_from_icon_name(
            Gtk.EntryIconPosition.SECONDARY, "go-next-symbolic"
        )
        self.path_entry.set_icon_tooltip_text(
            Gtk.EntryIconPosition.SECONDARY, "Open this path"
        )
        self.path_entry.connect("activate", self._on_path_entry_activate)
        self.path_entry.connect("icon-press", self._on_path_entry_icon)
        header.set_custom_title(self.path_entry)

        self.menu_button = Gtk.Button()
        self.menu_button.set_tooltip_text("Menu")
        self.menu_button.set_image(
            Gtk.Image.new_from_icon_name("open-menu-symbolic", Gtk.IconSize.BUTTON)
        )
        self._app_menu = self._build_menu()
        self.menu_button.connect("clicked", self._on_menu_button_clicked)
        header.pack_end(self.menu_button)

        self.theme_toggle = Gtk.ToggleButton()
        self.theme_toggle.set_relief(Gtk.ReliefStyle.NONE)
        self.theme_toggle.set_always_show_image(True)
        self.theme_toggle.set_tooltip_text("Toggle light / dark theme")
        self.theme_toggle.connect("toggled", self._on_theme_toggled)
        header.pack_end(self.theme_toggle)

        self.dry_run_toggle = Gtk.ToggleButton(label="Dry Run")
        self.dry_run_toggle.set_relief(Gtk.ReliefStyle.NONE)
        self.dry_run_toggle.set_tooltip_text(
            "Simulate every action without changing anything on disk"
        )
        self.dry_run_toggle.set_active(self.dry_run)
        self.dry_run_toggle.connect("toggled", self._on_dry_run_toggled)
        header.pack_end(self.dry_run_toggle)

        self.refresh_button = make_button(
            icon="view-refresh-symbolic", tooltip="Rescan (F5)"
        )
        self.refresh_button.connect("clicked", lambda _b: self._refresh())
        header.pack_end(self.refresh_button)

        self._header_secondary = [
            self.back_button,
            self.forward_button,
            self.home_button,
            self.refresh_button,
            self.dry_run_toggle,
        ]

    def _on_menu_button_clicked(self, button):
        menu = self._app_menu
        if hasattr(menu, "popup_at_widget"):
            menu.popup_at_widget(
                button, Gdk.Gravity.SOUTH_WEST, Gdk.Gravity.NORTH_WEST, None
            )
        else:
            menu.popup(None, None, None, None, 0, Gtk.get_current_event_time())

    def _build_menu(self) -> Gtk.Menu:
        menu = Gtk.Menu()

        def item(target_menu, label, callback, icon=None):
            menu_item = make_menu_item(label, icon)
            menu_item.connect("activate", lambda _w: callback())
            target_menu.append(menu_item)
            return menu_item

        def check(label, active, callback):
            menu_item = Gtk.CheckMenuItem(label=label)
            menu_item.set_active(active)
            menu_item.connect("toggled", lambda w: callback(w.get_active()))
            menu.append(menu_item)
            return menu_item

        def submenu(label, icon=None):
            child = Gtk.Menu()
            menu_item = make_menu_item(label, icon)
            menu_item.set_submenu(child)
            menu.append(menu_item)
            return child

        navigate_menu = submenu("Navigate", "go-next-symbolic")
        item(navigate_menu, "Back", self._go_back, "go-previous-symbolic")
        item(navigate_menu, "Forward", self._go_forward, "go-next-symbolic")
        item(navigate_menu, "Parent Folder", self._go_up, "go-up-symbolic")
        item(
            navigate_menu,
            "Home",
            lambda: self.navigate(core.user_home()),
            "go-home-symbolic",
        )
        item(
            navigate_menu,
            "Bookmark This Folder",
            self._toggle_bookmark,
            "user-bookmarks-symbolic",
        )

        item(menu, "New Folder...", self._new_folder, "folder-new-symbolic")
        item(menu, "New File...", self._new_file, "document-new-symbolic")
        item(menu, "Rename...", self._rename_selected, "document-edit-symbolic")
        item(menu, "Bulk Rename...", self._bulk_rename, "edit-find-replace-symbolic")
        item(menu, "Move To...", lambda: self._move_or_copy(True), "edit-cut-symbolic")
        item(menu, "Copy To...", lambda: self._move_or_copy(False), "edit-copy-symbolic")
        item(menu, "Permissions...", self._permissions_selected, "dialog-password-symbolic")
        item(menu, "Properties...", self._properties_selected, "document-properties-symbolic")
        item(menu, "Preview / Edit...", self._open_preview, "document-open-symbolic")
        item(menu, "Checksum...", self._open_checksum, "dialog-information-symbolic")
        item(menu, "Compress...", self._compress_selected, "package-x-generic-symbolic")
        item(menu, "Extract Here...", self._extract_selected, "archive-extract-symbolic")
        menu.append(Gtk.SeparatorMenuItem())

        tools = submenu("Tools", "applications-utilities-symbolic")
        item(tools, "Content Search...", self._open_content_search, "edit-find-symbolic")
        item(tools, "Duplicate Finder...", self._open_duplicates, "edit-copy-symbolic")
        item(tools, "Empty Folders...", self._open_empty_dirs, "folder-symbolic")
        item(tools, "Big Files...", self._open_large_files, "drive-harddisk-symbolic")
        item(tools, "Biggest Folders...", self._open_large_dirs, "folder-download-symbolic")
        item(tools, "Type Breakdown...", self._open_type_breakdown, "text-x-generic-symbolic")
        item(tools, "Old Files...", self._open_old_files, "document-open-recent-symbolic")
        item(tools, "Junk Finder...", self._open_junk, "edit-clear-all-symbolic")
        item(tools, "Compare Folders...", self._open_compare, "object-compare-symbolic")
        item(tools, "Mounts...", self._open_mounts, "drive-harddisk-symbolic")
        item(tools, "Trash Manager...", self._open_trash, "user-trash-symbolic")
        item(tools, "Bookmarks...", self._open_bookmarks, "user-bookmarks-symbolic")
        item(tools, "Docker Images & Caches...", self._open_docker, "package-x-generic-symbolic")
        item(tools, "Device Sync...", self._open_sync, "emblem-synchronizing-symbolic")
        item(tools, "System Information...", self._open_system_info, "computer-symbolic")

        menu.append(Gtk.SeparatorMenuItem())
        sort_menu = submenu("Sort by", "view-sort-ascending-symbolic")
        first = None
        for label, key in (("Name", "name"), ("Size", "size"), ("Modified", "modified")):
            if first is None:
                radio = Gtk.RadioMenuItem(label=label)
                first = radio
            else:
                radio = Gtk.RadioMenuItem.new_with_label_from_widget(first, label)
            radio.set_active(self.sort_key == key)
            radio.connect("activate", lambda _w, k=key: self._set_sort(k))
            sort_menu.append(radio)

        self._hidden_menu_item = check(
            "Show Hidden Files", self.show_hidden, self._on_hidden_menu_toggled
        )
        check("Live Reload (watch folder)", self.live_watch, self._on_live_watch_toggled)
        self._sidebar_menu_item = check(
            "Show Sidebar", self.sidebar_visible, self._on_sidebar_menu_toggled
        )
        check("Show Details Panel", self.show_inspector, self._on_inspector_toggled)
        self._dry_run_menu_item = check("Dry Run", self.dry_run, self._on_dry_run_menu_toggled)
        menu.append(Gtk.SeparatorMenuItem())

        export_menu = submenu("Export Report", "document-save-symbolic")
        for label, fmt in (
            ("JSON Report", "json"),
            ("CSV Report", "csv"),
            ("Markdown Report", "md"),
        ):
            item(export_menu, label, lambda f=fmt: self._export_report(f), "text-x-generic-symbolic")

        item(menu, "Rescan (F5)", self._refresh, "view-refresh-symbolic")
        item(menu, "Features & Shortcuts", self._open_features, "help-about-symbolic")
        menu.append(Gtk.SeparatorMenuItem())
        item(menu, "About Folder Clear", self._show_about, "help-about-symbolic")
        menu.show_all()
        return menu

    def _build_toolbar(self):
        self.toolbar = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        self.toolbar.get_style_context().add_class("toolbar")

        self.search_entry = Gtk.SearchEntry()
        self.search_entry.set_placeholder_text("Search this folder tree...")
        self.search_entry.set_width_chars(24)
        self.search_entry.set_hexpand(True)
        self.search_entry.connect("search-changed", self._on_search_changed)
        self.search_entry.connect("activate", lambda _e: self._start_search())
        self.search_entry.connect("stop-search", self._on_stop_search)
        self.toolbar.pack_start(self.search_entry, True, True, 0)

        self.search_mode_combo = Gtk.ComboBoxText()
        for mode in ("contains", "glob", "regex"):
            self.search_mode_combo.append(mode, mode)
        self.search_mode_combo.set_active_id(self.search_mode)
        self.search_mode_combo.set_tooltip_text("Search mode: contains, glob or regex")
        self.search_mode_combo.connect("changed", self._on_search_mode_changed)
        self.toolbar.pack_start(self.search_mode_combo, False, False, 0)

        def tool(icon, tooltip, callback, label=None, style=None):
            button = make_button(
                label=label,
                icon=self._first_icon(icon, "folder-symbolic"),
                tooltip=tooltip,
                style=style,
            )
            button.connect("clicked", lambda _b: callback())
            self.toolbar.pack_start(button, False, False, 0)
            return button

        select_all = tool(
            "edit-select-all-symbolic",
            "Select all loaded items (Ctrl+A)",
            self._select_all,
        )
        clear = tool("edit-clear-symbolic", "Clear ticks and selection", self._clear_checks)
        new_folder = tool(
            "folder-new-symbolic", "New folder (Ctrl+Shift+N)", self._new_folder
        )
        rename = tool("document-edit-symbolic", "Rename (F2)", self._rename_selected)
        move = tool("edit-cut-symbolic", "Move to...", lambda: self._move_or_copy(True))
        copy = tool("edit-copy-symbolic", "Copy to...", lambda: self._move_or_copy(False))
        perms = tool(
            "dialog-information-symbolic", "Permissions...", self._permissions_selected
        )
        export = tool(
            "document-save-symbolic",
            "Export report...",
            lambda: self._export_report("json"),
        )
        self._toolbar_secondary = [
            select_all,
            clear,
            new_folder,
            rename,
            move,
            copy,
            perms,
            export,
        ]

        self.trash_button = tool(
            "user-trash-symbolic",
            "Move items to Trash (Delete)",
            lambda: self._delete_targets(True),
            label="Trash",
        )
        self.delete_button = tool(
            "edit-delete-symbolic",
            "Delete permanently",
            lambda: self._delete_targets(False),
            label="Delete",
            style="danger",
        )
        self._toolbar_labels = [
            (self.trash_button, "Trash"),
            (self.delete_button, "Delete"),
        ]

    def _build_empty_state(self) -> Gtk.Box:
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        box.get_style_context().add_class("empty-state")
        box.set_halign(Gtk.Align.CENTER)
        box.set_valign(Gtk.Align.CENTER)
        icon = Gtk.Image.new_from_icon_name("folder-open-symbolic", Gtk.IconSize.DIALOG)
        icon.set_pixel_size(72)
        title = make_label("This folder is empty", xalign=0.5)
        title.get_style_context().add_class("empty-title")
        subtitle = make_label(
            "Nothing to show here - try another place.", xalign=0.5, dim=True
        )
        refresh = make_button(label="Refresh", icon="view-refresh-symbolic")
        refresh.connect("clicked", lambda _b: self._refresh())
        box.pack_start(icon, False, False, 0)
        box.pack_start(title, False, False, 0)
        box.pack_start(subtitle, False, False, 0)
        box.pack_start(refresh, False, False, 8)
        # Visibility is managed by _update_stats(); never let show_all() show it.
        box.set_no_show_all(True)
        return box

    def _build_body(self):
        self.root_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        self.add(self.root_box)
        self.main_paned = Gtk.Paned(orientation=Gtk.Orientation.HORIZONTAL)
        self.root_box.pack_start(self.main_paned, True, True, 0)

        # sidebar -----------------------------------------------------------
        sidebar_scroll = Gtk.ScrolledWindow()
        sidebar_scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        sidebar_scroll.set_size_request(235, -1)
        sidebar_scroll.set_overlay_scrolling(True)
        sidebar_scroll.get_style_context().add_class("sidebar")
        self.sidebar = Gtk.ListBox()
        self.sidebar.set_selection_mode(Gtk.SelectionMode.SINGLE)
        self.sidebar.connect("row-activated", self._on_sidebar_activated)
        self.sidebar.set_margin_top(4)
        self.sidebar.set_margin_bottom(8)
        sidebar_scroll.add(self.sidebar)
        self.sidebar_revealer = Gtk.Revealer()
        self.sidebar_revealer.set_transition_type(Gtk.RevealerTransitionType.SLIDE_RIGHT)
        self.sidebar_revealer.set_transition_duration(140)
        self.sidebar_revealer.add(sidebar_scroll)
        self.main_paned.pack1(self.sidebar_revealer, False, False)
        self.main_paned.connect("notify::position", self._on_main_paned_position)
        self._build_sidebar()
        self._set_sidebar_revealed(self.sidebar_visible)

        right = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        self.main_paned.pack2(right, True, False)
        right.pack_start(self.toolbar, False, False, 0)

        self.inner_paned = Gtk.Paned(orientation=Gtk.Orientation.HORIZONTAL)
        right.pack_start(self.inner_paned, True, True, 0)

        # main / search stack ----------------------------------------------
        self.stack = Gtk.Stack()
        self.stack.set_transition_type(Gtk.StackTransitionType.NONE)
        self.stack.set_transition_duration(0)

        self.tree = self._build_main_tree()
        main_scroll = Gtk.ScrolledWindow()
        main_scroll.set_policy(Gtk.PolicyType.AUTOMATIC, Gtk.PolicyType.AUTOMATIC)
        main_scroll.set_overlay_scrolling(True)
        main_scroll.add(self.tree)
        main_overlay = Gtk.Overlay()
        main_overlay.add(main_scroll)
        self.empty_state = self._build_empty_state()
        main_overlay.add_overlay(self.empty_state)
        self.stack.add_named(main_overlay, "main")

        search_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        search_header = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        search_header.set_border_width(8)
        self.search_label = make_label("", dim=True, ellipsize=Pango.EllipsizeMode.END)
        self.search_label.set_hexpand(True)
        search_header.pack_start(self.search_label, True, True, 0)
        stop_button = make_button(label="Stop")
        stop_button.connect(
            "clicked", lambda _b: self._on_stop_search(self.search_entry)
        )
        search_header.pack_end(stop_button, False, False, 0)
        search_box.pack_start(search_header, False, False, 0)
        self.search_tree = self._build_search_tree()
        search_scroll = Gtk.ScrolledWindow()
        search_scroll.set_policy(Gtk.PolicyType.AUTOMATIC, Gtk.PolicyType.AUTOMATIC)
        search_scroll.set_overlay_scrolling(True)
        search_scroll.add(self.search_tree)
        search_box.pack_start(search_scroll, True, True, 0)
        self.stack.add_named(search_box, "search")

        self.inner_paned.pack1(self.stack, True, False)

        # inspector ---------------------------------------------------------
        self.inspector_scroll = Gtk.ScrolledWindow()
        self.inspector_scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        self.inspector_scroll.set_overlay_scrolling(True)
        self.inspector_scroll.set_size_request(320, -1)
        self.inspector_scroll.get_style_context().add_class("inspector")
        self._build_inspector()
        self.inner_paned.pack2(self.inspector_scroll, False, False)
        self.inner_paned.connect("notify::position", self._on_inner_paned_position)
        self.inner_paned.set_position(720)
        # honour saved inspector state after the widgets are built
        self._apply_inspector_visibility(self.show_inspector, save=False)

    def _build_sidebar(self):
        def section(title):
            row = Gtk.ListBoxRow()
            row.set_activatable(False)
            row.set_selectable(False)
            label = make_label(title)
            label.get_style_context().add_class("section-title")
            row.add(label)
            self.sidebar.add(row)

        def place(icon, title, path, subtitle=""):
            row = Gtk.ListBoxRow()
            row.set_name(path)
            box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=9)
            box.set_border_width(2)
            image = Gtk.Image.new_from_icon_name(icon, Gtk.IconSize.BUTTON)
            box.pack_start(image, False, False, 0)
            text = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
            text.pack_start(make_label(title), False, False, 0)
            sub = make_label(subtitle or path, dim=True, ellipsize=Pango.EllipsizeMode.MIDDLE)
            sub.get_style_context().add_class("small")
            text.pack_start(sub, False, False, 0)
            box.pack_start(text, True, True, 0)
            row.add(box)
            row.set_tooltip_text(path)
            self.sidebar.add(row)
            self._sidebar_rows.setdefault(path, row)
            return row

        home = core.user_home()
        if self.bookmarks:
            section("BOOKMARKS")
            for bookmark in self.bookmarks:
                label = os.path.basename(bookmark.rstrip("/")) or bookmark
                place(
                    self._first_icon("user-bookmarks-symbolic", "folder-symbolic"),
                    label,
                    bookmark,
                    bookmark,
                )
        section("PLACES")
        place("user-home-symbolic", "Home", home, self._usage_text(home))
        place("drive-harddisk-symbolic", "File System", "/", self._usage_text("/"))
        place(self._first_icon("folder-download-symbolic", "folder-symbolic"), "Downloads", os.path.join(home, "Downloads"))
        place("folder-symbolic", "Temporary", "/tmp")
        for directory in ("/var", "/usr", "/etc", "/opt", "/srv"):
            place("folder-symbolic", os.path.basename(directory) or directory, directory, self._usage_text(directory))

        section("DRIVES")
        for mount in self._mounts:
            mountpoint = mount.mountpoint
            if mountpoint in self._sidebar_rows:
                continue
            if mount.fstype in core.PSEUDO_FS_TYPES or core.is_noise_mountpoint(mountpoint):
                continue
            subtitle = (
                "network drive"
                if core.is_network_fs(mount.fstype)
                else self._usage_text(mountpoint)
            )
            place("drive-harddisk-symbolic", mountpoint, mountpoint, subtitle)

    def _rebuild_sidebar(self):
        for child in self.sidebar.get_children():
            self.sidebar.remove(child)
        self._sidebar_rows.clear()
        self._mounts = core.read_mounts()
        self._build_sidebar()
        self.sidebar.show_all()

    def _usage_text(self, path: str) -> str:
        usage = core.disk_usage(path)
        if usage is None:
            return ""
        return f"{core.human_size(usage.free)} free of {core.human_size(usage.total)}"

    def _build_main_tree(self) -> Gtk.TreeView:
        self.model = Gtk.TreeStore(*MODEL_TYPES)
        tree = Gtk.TreeView(model=self.model)
        tree.set_headers_visible(True)
        tree.set_enable_tree_lines(True)
        tree.set_rubber_banding(True)
        tree.set_activate_on_single_click(False)
        tree.set_enable_search(False)
        tree.set_tooltip_column(COL_PATH)
        selection = tree.get_selection()
        selection.set_mode(Gtk.SelectionMode.MULTIPLE)
        selection.connect("changed", self._on_selection_changed)
        tree.connect("row-expanded", self._on_row_expanded)
        tree.connect("row-activated", self._on_row_activated)
        tree.connect("button-press-event", self._on_tree_button_press)

        check_renderer = Gtk.CellRendererToggle()
        check_renderer.set_property("activatable", True)
        check_renderer.connect("toggled", self._on_check_toggled)
        check_column = Gtk.TreeViewColumn("", check_renderer)
        check_column.set_sizing(Gtk.TreeViewColumnSizing.FIXED)
        check_column.set_fixed_width(34)
        check_column.add_attribute(check_renderer, "active", COL_CHECKED)
        tree.append_column(check_column)

        name_column = Gtk.TreeViewColumn("Name")
        name_column.set_resizable(True)
        name_column.set_expand(True)
        name_column.set_min_width(220)
        icon_renderer = Gtk.CellRendererPixbuf()
        text_renderer = Gtk.CellRendererText()
        text_renderer.set_property("ellipsize", Pango.EllipsizeMode.END)
        name_column.pack_start(icon_renderer, False)
        name_column.pack_start(text_renderer, True)
        name_column.add_attribute(icon_renderer, "icon-name", COL_ICON)
        name_column.add_attribute(text_renderer, "text", COL_NAME)
        tree.append_column(name_column)

        tree.append_column(self._size_column(COL_SIZE))
        tree.append_column(self._text_column("Permissions", COL_PERMS, 105))
        tree.append_column(self._text_column("Owner", COL_OWNER, 90))
        tree.append_column(self._text_column("Modified", COL_MTIME, 140))

        tree.set_search_column(-1)
        return tree

    def _build_search_tree(self) -> Gtk.TreeView:
        self.search_model = Gtk.ListStore(*SEARCH_TYPES)
        tree = Gtk.TreeView(model=self.search_model)
        tree.set_headers_visible(True)
        tree.set_rubber_banding(True)
        tree.set_activate_on_single_click(False)
        tree.set_enable_search(False)
        selection = tree.get_selection()
        selection.set_mode(Gtk.SelectionMode.MULTIPLE)
        selection.connect("changed", self._on_selection_changed)
        tree.connect("row-activated", self._on_search_row_activated)

        name_column = Gtk.TreeViewColumn("Name")
        name_column.set_resizable(True)
        name_column.set_expand(True)
        icon_renderer = Gtk.CellRendererPixbuf()
        text_renderer = Gtk.CellRendererText()
        text_renderer.set_property("ellipsize", Pango.EllipsizeMode.END)
        name_column.pack_start(icon_renderer, False)
        name_column.pack_start(text_renderer, True)
        name_column.add_attribute(icon_renderer, "icon-name", SC_ICON)
        name_column.add_attribute(text_renderer, "text", SC_NAME)
        tree.append_column(name_column)

        tree.append_column(self._text_column("Path", SC_PATH, 340))
        tree.append_column(self._text_column("Type", SC_TYPE, 70))
        tree.append_column(self._size_column(SC_SIZE))
        tree.append_column(self._text_column("Modified", SC_MTIME, 140))
        return tree

    def _text_column(self, title: str, column: int, width: int) -> Gtk.TreeViewColumn:
        renderer = Gtk.CellRendererText()
        renderer.set_property("ellipsize", Pango.EllipsizeMode.END)
        view_column = Gtk.TreeViewColumn(title, renderer)
        view_column.set_resizable(True)
        view_column.set_min_width(width)
        view_column.set_cell_data_func(
            renderer,
            lambda _c, cell, model, it, _d: cell.set_property(
                "text", model.get_value(it, column)
            ),
        )
        return view_column

    def _size_column(self, column: int) -> Gtk.TreeViewColumn:
        renderer = Gtk.CellRendererText()
        renderer.set_property("xalign", 1.0)
        view_column = Gtk.TreeViewColumn("Size", renderer)
        view_column.set_resizable(True)
        view_column.set_alignment(1.0)
        view_column.set_min_width(85)
        view_column.set_cell_data_func(
            renderer,
            lambda _c, cell, model, it, _d: cell.set_property(
                "text",
                "…"
                if model.get_value(it, column) < 0
                else core.human_size(model.get_value(it, column)),
            ),
        )
        return view_column

    def _build_inspector(self):
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        box.set_border_width(12)
        box.set_margin_top(4)

        self.inspector_icon = Gtk.Image.new_from_icon_name(
            "folder-symbolic", Gtk.IconSize.DIALOG
        )
        box.pack_start(self.inspector_icon, False, False, 0)

        self.inspector_name = make_label("Nothing selected", wrap=True)
        self.inspector_name.get_style_context().add_class("name")
        box.pack_start(self.inspector_name, False, False, 0)

        self.inspector_path = make_label("", wrap=True, selectable=True, dim=True)
        self.inspector_path.get_style_context().add_class("path")
        box.pack_start(self.inspector_path, False, False, 0)

        grid = Gtk.Grid(column_spacing=10, row_spacing=4)
        box.pack_start(grid, False, False, 0)
        self._inspector_values: dict[str, Gtk.Label] = {}
        for row_index, key in enumerate(
            ("Type", "Size", "Items", "Permissions", "Owner", "Group", "Modified", "Mount")
        ):
            key_label = make_label(key, dim=True)
            key_label.get_style_context().add_class("key")
            value_label = make_label("-", selectable=True)
            value_label.get_style_context().add_class("value")
            value_label.set_ellipsize(Pango.EllipsizeMode.MIDDLE)
            grid.attach(key_label, 0, row_index, 1, 1)
            grid.attach(value_label, 1, row_index, 1, 1)
            self._inspector_values[key] = value_label
        self._inspector_target_row = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        target_key = make_label("Target", dim=True)
        target_key.get_style_context().add_class("key")
        self._inspector_target = make_label("-", wrap=True, selectable=True)
        self._inspector_target.get_style_context().add_class("value")
        self._inspector_target_row.pack_start(target_key, False, False, 0)
        self._inspector_target_row.pack_start(self._inspector_target, False, False, 0)
        box.pack_start(self._inspector_target_row, False, False, 0)

        box.pack_start(Gtk.Separator(), False, False, 4)
        button_grid = Gtk.Grid(column_spacing=6, row_spacing=6)
        buttons = (
            ("Open", self._open_inspector_path),
            ("Terminal", self._terminal_inspector_path),
            ("Copy Path", self._copy_inspector_path),
            ("Permissions", self._permissions_inspector_path),
            ("Trash", self._trash_inspector_path),
            ("Delete", self._delete_inspector_path),
        )
        for index, (label, callback) in enumerate(buttons):
            button = make_button(label=label)
            button.connect("clicked", lambda _b, cb=callback: cb())
            button_grid.attach(button, index % 2, index // 2, 1, 1)
        box.pack_start(button_grid, False, False, 0)
        self._inspector_buttons = button_grid

        hint = make_label(
            "Double-click a folder to expand it, a file to open it. "
            "Tick checkboxes to act on several items at once.",
            dim=True,
            wrap=True,
        )
        hint.get_style_context().add_class("small")
        hint.set_margin_top(8)
        box.pack_start(hint, False, False, 0)
        box.show_all()
        self._inspector_target_row.hide()
        self.inspector_scroll.add(box)

    def _build_statusbar(self):
        self.statusbar = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        self.statusbar.get_style_context().add_class("statbar")
        self.stop_scan_button = make_button(
            icon="media-playback-stop-symbolic",
            tooltip="Stop the background size scan",
        )
        self.stop_scan_button.set_relief(Gtk.ReliefStyle.NONE)
        self.stop_scan_button.set_no_show_all(True)
        self.stop_scan_button.connect("clicked", lambda _b: self._stop_sizing())
        self.statusbar.pack_start(self.stop_scan_button, False, False, 0)
        self.status_path = make_label("/", ellipsize=Pango.EllipsizeMode.MIDDLE)
        self.status_path.set_hexpand(True)
        self.status_path.get_style_context().add_class("small")
        self.statusbar.pack_start(self.status_path, True, True, 0)
        self.status_stats = make_label("", xalign=1.0, dim=True)
        self.status_stats.get_style_context().add_class("small")
        self.statusbar.pack_end(self.status_stats, False, False, 0)
        self.root_box.pack_end(self.statusbar, False, False, 0)

    def _build_shortcuts(self):
        self.connect("key-press-event", self._on_key_press)
        self.connect("size-allocate", self._on_size_allocate)

    def on_shown(self):
        """Re-apply states that Gtk.Window.show_all() would override."""
        self._apply_inspector_visibility(self.show_inspector, save=False)
        self._set_sidebar_revealed(self.sidebar_visible and not self._compact)
        self._apply_responsive()
        GLib.idle_add(self._layout_inspector)
        self._update_stats()
        if self._inspector_path is None:
            self._inspector_target_row.hide()

    # -- theme / settings --------------------------------------------------

    def _apply_theme(self, dark: bool, save: bool = True):
        self.dark = dark
        gtk_settings = Gtk.Settings.get_default()
        if gtk_settings is not None:
            gtk_settings.set_property("gtk-application-prefer-dark-theme", dark)
            try:
                # Silent reloads: no transitions or animated redraws anywhere.
                gtk_settings.set_property("gtk-enable-animations", False)
            except TypeError:
                pass
        screen = Gdk.Screen.get_default()
        if self._css_provider is not None and screen is not None:
            Gtk.StyleContext.remove_provider_for_screen(screen, self._css_provider)
            self._css_provider = None
        provider = Gtk.CssProvider()
        provider.load_from_data((DARK_CSS if dark else LIGHT_CSS).encode("utf-8"))
        if screen is not None:
            Gtk.StyleContext.add_provider_for_screen(
                screen, provider, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION
            )
        self._css_provider = provider
        self._theme_guard = True
        self.theme_toggle.set_active(dark)
        self.theme_toggle.set_image(
            Gtk.Image.new_from_icon_name(
                "weather-clear-night-symbolic" if dark else "weather-clear-symbolic",
                Gtk.IconSize.BUTTON,
            )
        )
        self._theme_guard = False
        if save:
            self.settings_data["theme"] = "dark" if dark else "light"
            core.save_settings(self.settings_data)

    def _on_theme_toggled(self, button):
        if self._theme_guard:
            return
        self._apply_theme(button.get_active())

    def _on_dry_run_toggled(self, button):
        if self._dry_run_guard:
            return
        self._set_dry_run(button.get_active())

    def _on_dry_run_menu_toggled(self, item):
        if self._dry_run_guard:
            return
        self._set_dry_run(item.get_active())

    def _set_dry_run(self, value: bool):
        self.dry_run = bool(value)
        self.settings_data["dry_run"] = self.dry_run
        core.save_settings(self.settings_data)
        self._dry_run_guard = True
        self.dry_run_toggle.set_active(self.dry_run)
        if self._dry_run_menu_item is not None:
            self._dry_run_menu_item.set_active(self.dry_run)
        self._dry_run_guard = False

    def _apply_inspector_visibility(self, visible: bool, save: bool = True):
        self.show_inspector = visible
        self.inspector_scroll.set_visible(visible and not self._phone)
        if visible and not self._phone:
            GLib.idle_add(self._layout_inspector)
        if save:
            self.settings_data["show_inspector"] = visible
            core.save_settings(self.settings_data)

    def _on_inspector_toggled(self, active: bool):
        self._apply_inspector_visibility(active)

    def _on_hidden_menu_toggled(self, active: bool):
        if self._hidden_guard:
            return
        self._set_show_hidden(active)

    def _set_show_hidden(self, visible: bool):
        self.show_hidden = bool(visible)
        self.settings_data["show_hidden"] = self.show_hidden
        core.save_settings(self.settings_data)
        self._hidden_guard = True
        if self._hidden_menu_item is not None:
            self._hidden_menu_item.set_active(self.show_hidden)
        self._hidden_guard = False
        self.navigate(self.current_path)

    def _on_live_watch_toggled(self, active: bool):
        self.live_watch = bool(active)
        self.settings_data["live_watch"] = self.live_watch
        core.save_settings(self.settings_data)
        self._restart_watcher()

    def _set_sort(self, key: str):
        self.sort_key = key
        self.navigate(self.current_path)

    def _on_destroy(self, _widget):
        self._closing = True
        self._scan_event.set()
        if self._search_event is not None:
            self._search_event.set()
        if self._watcher is not None:
            self._watcher.stop()
            self._watcher = None
        if self._watch_timeout:
            GLib.source_remove(self._watch_timeout)
            self._watch_timeout = 0
        self.size_scanner.shutdown()
        width, height = self.get_size()
        self.settings_data["window_width"] = width
        self.settings_data["window_height"] = height
        self.settings_data["sidebar_width"] = self.sidebar_width
        self.settings_data["theme"] = "dark" if self.dark else "light"
        self.settings_data["dry_run"] = self.dry_run
        core.save_settings(self.settings_data)

    # -- navigation --------------------------------------------------------

    def navigate(
        self,
        path: str,
        remember: bool = True,
        history: bool = True,
        restart_watch: bool = True,
    ):
        path = core.normalize_path(os.path.expanduser(path))
        if not os.path.isdir(path):
            try:
                st = os.stat(path)
            except PermissionError:
                self._show_message(
                    Gtk.MessageType.ERROR,
                    "Permission denied",
                    f"You do not have permission to open this folder:\n{path}\n\n"
                    "It belongs to another user (often root). Open it from a root "
                    "shell or an administrator file manager.",
                )
                return
            except OSError as exc:
                if exc.errno == errno.ENOTCONN:
                    self._show_stale_mount_dialog(path)
                else:
                    self._show_message(
                        Gtk.MessageType.ERROR,
                        "Cannot open",
                        f"{path}\n\n{exc.strerror or exc}",
                    )
                return
            if not stat.S_ISDIR(st.st_mode):
                self._show_message(
                    Gtk.MessageType.ERROR,
                    "Not a folder",
                    f"This path is not a folder:\n{path}",
                )
                return
        if restart_watch and self._watch_timeout:
            GLib.source_remove(self._watch_timeout)
            self._watch_timeout = 0
        self._stop_search_ui(clear_entry=True)
        self._scan_event.set()
        self._scan_event = threading.Event()
        self.current_path = path
        self.path_entry.set_text(path)
        self.set_title(f"{core.APP_NAME} - {path}")
        self.model.clear()
        self._row_refs.clear()
        self._size_by_path.clear()
        self._checked.clear()
        self._root_total = 0
        self._root_scanned = False
        self._populate_dir(None, path)
        self._queue_scan(path)
        self.up_button.set_sensitive(path != "/")
        self._update_stats()
        self._update_action_buttons()
        self._clear_inspector()
        if history:
            self._push_history(path)
        if remember:
            self.settings_data["last_path"] = path
            core.save_settings(self.settings_data)
        sidebar_row = self._sidebar_rows.get(path)
        if sidebar_row is not None:
            self.sidebar.select_row(sidebar_row)
        else:
            self.sidebar.unselect_all()
        if restart_watch:
            self._restart_watcher()

    # -- history -----------------------------------------------------------

    def _push_history(self, path: str):
        if self._history_index >= 0 and self._history[self._history_index] == path:
            return
        del self._history[self._history_index + 1 :]
        self._history.append(path)
        if len(self._history) > 100:
            self._history = self._history[-100:]
        self._history_index = len(self._history) - 1
        self._update_history_buttons()

    def _go_back(self):
        if self._history_index > 0:
            self._history_index -= 1
            self.navigate(self._history[self._history_index], history=False)

    def _go_forward(self):
        if self._history_index < len(self._history) - 1:
            self._history_index += 1
            self.navigate(self._history[self._history_index], history=False)

    def _update_history_buttons(self):
        if hasattr(self, "back_button"):
            self.back_button.set_sensitive(self._history_index > 0)
            self.forward_button.set_sensitive(
                self._history_index < len(self._history) - 1
            )

    # -- sidebar / responsive layout --------------------------------------

    def _toggle_sidebar(self):
        self.sidebar_visible = not self.sidebar_visible
        self.settings_data["sidebar_visible"] = self.sidebar_visible
        core.save_settings(self.settings_data)
        self._set_sidebar_revealed(self.sidebar_visible)
        self._sync_sidebar_menu()

    def _on_sidebar_menu_toggled(self, active: bool):
        if self._sidebar_guard:
            return
        self.sidebar_visible = bool(active)
        self.settings_data["sidebar_visible"] = self.sidebar_visible
        core.save_settings(self.settings_data)
        self._set_sidebar_revealed(self.sidebar_visible)

    def _set_sidebar_revealed(self, visible: bool):
        if visible:
            self.sidebar_revealer.set_visible(True)
            self.sidebar_revealer.set_reveal_child(True)
            self._resizing_sidebar = True
            self.main_paned.set_position(self.sidebar_width)
            self._resizing_sidebar = False
        else:
            self.sidebar_revealer.set_reveal_child(False)
            # a visible-but-closed Revealer would still reserve the pane width
            self.sidebar_revealer.set_visible(False)

    def _sync_sidebar_menu(self):
        if self._sidebar_menu_item is None:
            return
        self._sidebar_guard = True
        self._sidebar_menu_item.set_active(self.sidebar_visible)
        self._sidebar_guard = False

    def _on_size_allocate(self, _widget, allocation):
        compact = allocation.width < 820
        phone = allocation.width < 600
        if compact == self._compact and phone == self._phone:
            self._layout_inspector()
            return
        was_compact = self._compact
        self._compact = compact
        self._phone = phone
        if compact and not was_compact:
            self._set_sidebar_revealed(False)
        elif not compact and was_compact:
            self._set_sidebar_revealed(self.sidebar_visible)
        self._apply_responsive()
        self._layout_inspector()

    def _on_main_paned_position(self, paned, _param):
        if self._resizing_sidebar or not self.sidebar_visible:
            return
        position = paned.get_position()
        if 180 <= position <= 1000:
            self.sidebar_width = position
            self.settings_data["sidebar_width"] = position

    def _on_inner_paned_position(self, paned, _param):
        if self._resizing_inspector or not self.inspector_scroll.get_visible():
            return
        width = paned.get_allocated_width()
        position = paned.get_position()
        if width > 0:
            inspector_width = width - position
            if 240 <= inspector_width <= width:
                self.settings_data["inspector_width"] = inspector_width

    def _layout_inspector(self) -> bool:
        """Keep the details panel at its saved width when the window resizes."""
        if not self.inspector_scroll.get_visible():
            return False
        width = int(self.inner_paned.get_allocated_width())
        if width <= 0:
            return False
        desired = int(self.settings_data.get("inspector_width", 340) or 340)
        desired = max(280, min(desired, max(280, width - 320)))
        position = width - desired
        if abs(int(self.inner_paned.get_position()) - position) <= 2:
            return False
        self._resizing_inspector = True
        self.inner_paned.set_position(position)
        self._resizing_inspector = False
        return False

    def _apply_responsive(self):
        for button in self._header_secondary:
            button.set_visible(not self._phone)
        for button in self._toolbar_secondary:
            button.set_visible(not self._compact)
        for button, label in self._toolbar_labels:
            button.set_label("" if self._phone else label)
        if hasattr(self, "search_mode_combo"):
            self.search_mode_combo.set_visible(not self._phone)
        if hasattr(self, "search_entry"):
            self.search_entry.set_width_chars(
                12 if self._phone else (18 if self._compact else 24)
            )
        if hasattr(self, "path_entry"):
            self.path_entry.set_width_chars(
                10 if self._phone else (24 if self._compact else 40)
            )
        if hasattr(self, "inspector_scroll"):
            self.inspector_scroll.set_visible(self.show_inspector and not self._phone)

    # -- live folder watching ---------------------------------------------

    def _restart_watcher(self):
        if self._watcher is not None:
            self._watcher.stop()
            self._watcher = None
        if not self.live_watch or self._closing:
            return
        watcher = core.InotifyWatcher(self.current_path, self._on_watch_event)
        watcher.start()
        self._watcher = watcher

    def _on_watch_event(self):
        GLib.idle_add(self._queue_silent_reload)

    def _queue_silent_reload(self) -> bool:
        if self._closing or self._background_active or self._watch_timeout:
            return False
        if self.stack.get_visible_child_name() == "search":
            return False
        self._watch_timeout = GLib.timeout_add(450, self._silent_reload)
        return False

    def _silent_reload(self) -> bool:
        self._watch_timeout = 0
        if self._closing or self._background_active:
            return False
        if not os.path.isdir(self.current_path):
            self.navigate(os.path.dirname(self.current_path) or "/")
            return False
        expanded, selected, checked = self._snapshot_view_state()
        self.navigate(
            self.current_path,
            remember=False,
            history=False,
            restart_watch=False,
        )
        self._restore_view_state(expanded, selected, checked)
        return False

    def _snapshot_view_state(self):
        expanded: list[str] = []

        def walk(tree_iter):
            while tree_iter is not None:
                path = self.model.get_value(tree_iter, COL_PATH)
                if path and self.tree.row_expanded(self.model.get_path(tree_iter)):
                    expanded.append(path)
                if self.model.iter_has_children(tree_iter):
                    walk(self.model.iter_children(tree_iter))
                tree_iter = self.model.iter_next(tree_iter)

        walk(self.model.iter_first())
        return expanded, self._selected_paths(), set(self._checked)

    def _locate_iter(self, path: str, expand: bool = True):
        path = core.normalize_path(path)
        if not (
            path == self.current_path
            or path.startswith(self.current_path.rstrip("/") + "/")
        ):
            return None
        relative = os.path.relpath(path, self.current_path)
        parts = [] if relative == "." else relative.split(os.sep)
        parent = None
        for part in parts:
            child = self._find_child(parent, part)
            if child is None:
                if parent is not None:
                    self._ensure_loaded(parent)
                    child = self._find_child(parent, part)
                if child is None:
                    return None
            if expand and self.model.iter_has_children(child):
                self.tree.expand_row(self.model.get_path(child), False)
            parent = child
        return parent

    def _restore_view_state(self, expanded, selected, checked=None):
        for path in sorted(expanded, key=lambda p: p.count(os.sep)):
            self._locate_iter(path, expand=True)
        selection = self.tree.get_selection()
        for path in selected:
            tree_iter = self._locate_iter(path, expand=False)
            if tree_iter is not None:
                selection.select_path(self.model.get_path(tree_iter))
        if checked:
            def walk(tree_iter):
                while tree_iter is not None:
                    path = self.model.get_value(tree_iter, COL_PATH)
                    if path in checked:
                        self.model.set_value(tree_iter, COL_CHECKED, True)
                        self._checked.add(path)
                    if self.model.iter_has_children(tree_iter):
                        walk(self.model.iter_children(tree_iter))
                    tree_iter = self.model.iter_next(tree_iter)

            walk(self.model.iter_first())
            self._update_action_buttons()
            self._update_stats()

    def _go_up(self):
        if self.current_path != "/":
            self.navigate(os.path.dirname(self.current_path) or "/")

    def _on_path_entry_activate(self, entry):
        self.navigate(entry.get_text().strip() or "/")

    def _on_path_entry_icon(self, _entry, position, _event):
        if position == Gtk.EntryIconPosition.SECONDARY:
            self.navigate(self.path_entry.get_text().strip() or "/")

    def _on_sidebar_activated(self, _listbox, row):
        path = row.get_name()
        if path:
            self.navigate(path)

    def _refresh(self):
        self.size_scanner.clear_cache()
        self._rebuild_sidebar()
        self.navigate(self.current_path)

    # -- listing / lazy tree ----------------------------------------------

    def _populate_dir(self, parent_iter, dirpath: str):
        try:
            entries = core.sort_entries(core.list_dir(dirpath, self.show_hidden), self.sort_key)
        except PermissionError:
            self._append_message(
                parent_iter, "Permission denied - try an administrator tool", "dialog-password-symbolic"
            )
            return
        except OSError as exc:
            self._append_message(
                parent_iter,
                f"Cannot open folder: {exc.strerror or exc}",
                "dialog-warning-symbolic",
            )
            return
        for info in entries:
            size = info.size
            if info.is_dir:
                known = self.size_scanner.known_size(info.path)
                size = known if known is not None else -1
            row = (
                False,
                info.name,
                info.path,
                info.kind,
                size,
                info.mode_str,
                info.owner,
                info.group,
                info.mtime_str,
                self._icon_for(info),
            )
            child = self.model.append(parent_iter, row)
            self._size_by_path[info.path] = size
            if info.is_dir:
                self.model.append(child, DUMMY_ROW)
                self._row_refs[info.path] = Gtk.TreeRowReference.new(
                    self.model, self.model.get_path(child)
                )

    def _append_message(self, parent_iter, message: str, icon: str):
        self.model.append(
            parent_iter, (False, message, "", "msg", 0, "", "", "", "", icon)
        )

    def _ensure_loaded(self, tree_iter) -> bool:
        if not self.model.iter_has_child(tree_iter):
            return False
        child = self.model.iter_children(tree_iter)
        if (
            self.model.get_value(child, COL_KIND) == ""
            and self.model.get_value(child, COL_PATH) == ""
        ):
            self.model.remove(child)
            dirpath = self.model.get_value(tree_iter, COL_PATH)
            if dirpath:
                self._populate_dir(tree_iter, dirpath)
            return True
        return False

    def _on_row_expanded(self, _tree, tree_iter, _path):
        self._ensure_loaded(tree_iter)
        dirpath = self.model.get_value(tree_iter, COL_PATH)
        if dirpath:
            self._queue_scan(dirpath)

    def _queue_scan(self, path: str):
        event = self._scan_event

        def callback(result: core.ScanResult):
            GLib.idle_add(self._on_scan_done, result, event)

        def progress(child_path: str, size: int):
            GLib.idle_add(self._on_child_scan, child_path, size, event)

        self.size_scanner.submit(path, event, callback, progress)
        self._update_scan_indicator()

    def _update_scan_indicator(self):
        if hasattr(self, "stop_scan_button"):
            self.stop_scan_button.set_visible(self.size_scanner.scan_count() > 0)

    def _stop_sizing(self):
        self._scan_event.set()
        self._scan_event = threading.Event()
        if hasattr(self, "stop_scan_button"):
            self.stop_scan_button.set_visible(False)

    def _on_child_scan(self, path: str, size: int, event: threading.Event) -> bool:
        if event.is_set() or self._closing:
            return False
        self._apply_size(path, size)
        if path in self._checked:
            self._update_stats()
        return False

    def _on_scan_done(self, result: core.ScanResult, event: threading.Event) -> bool:
        if event.is_set() or self._closing:
            return False
        self._apply_size(result.path, result.size)
        for child_path, size in result.children.items():
            self._apply_size(child_path, size)
        if result.path == self.current_path:
            self._root_total = result.size
            self._root_scanned = True
        self._update_stats()
        self._update_scan_indicator()
        return False

    def _apply_size(self, path: str, size: int):
        self._size_by_path[path] = size
        reference = self._row_refs.get(path)
        if reference is None:
            return
        tree_path = reference.get_path()
        if tree_path is None:
            return
        tree_iter = self.model.get_iter(tree_path)
        if tree_iter is not None:
            self.model.set_value(tree_iter, COL_SIZE, size)

    def _on_row_activated(self, _tree, tree_path, _column):
        tree_iter = self.model.get_iter(tree_path)
        if tree_iter is None:
            return
        path = self.model.get_value(tree_iter, COL_PATH)
        if not path:
            return
        if self.model.get_value(tree_iter, COL_KIND) == "dir":
            if self.tree.row_expanded(tree_path):
                self.tree.collapse_row(tree_path)
            else:
                self.tree.expand_row(tree_path, False)
        else:
            self._open_path(path)

    # -- context menu ------------------------------------------------------

    def _on_tree_button_press(self, tree, event):
        if event.button != 3:
            return False
        hit = tree.get_path_at_pos(int(event.x), int(event.y))
        if hit is None:
            return False
        tree_path = hit[0]
        selection = tree.get_selection()
        if not selection.path_is_selected(tree_path):
            selection.unselect_all()
            selection.select_path(tree_path)
        menu = self._build_context_menu()
        menu.show_all()
        if hasattr(menu, "popup_at_pointer"):
            menu.popup_at_pointer(event)
        else:
            menu.popup(None, None, None, None, event.button, event.time)
        return True

    def _build_context_menu(self) -> Gtk.Menu:
        menu = Gtk.Menu()
        targets = self._collect_targets()
        single = targets[0] if len(targets) == 1 else None
        any_target = bool(targets)

        def item(label, callback, icon=None, sensitive=True):
            menu_item = make_menu_item(label, icon)
            menu_item.set_sensitive(sensitive)
            menu_item.connect("activate", lambda _w: callback())
            menu.append(menu_item)
            return menu_item

        item(
            "Open",
            lambda: self._open_path(single),
            "document-open-symbolic",
            single is not None,
        )
        item("Open in Terminal", self._open_terminal_here, "utilities-terminal-symbolic")
        item(
            "Preview / Edit...",
            lambda: self._open_preview(single),
            "document-open-symbolic",
            single is not None and os.path.isfile(single),
        )
        item("Checksum...", self._open_checksum, "dialog-information-symbolic", any_target)
        item("Compress...", self._compress_selected, "package-x-generic-symbolic", any_target)
        item(
            "Extract Here...",
            self._extract_selected,
            "archive-extract-symbolic",
            single is not None and core.archive_kind(single) is not None,
        )
        menu.append(Gtk.SeparatorMenuItem())
        item("Rename...", self._rename_selected, "document-edit-symbolic", single is not None)
        item("Bulk Rename...", self._bulk_rename, "edit-find-replace-symbolic", any_target)
        item(
            "Permissions...",
            self._permissions_selected,
            "dialog-password-symbolic",
            single is not None,
        )
        item(
            "Properties...",
            self._properties_selected,
            "document-properties-symbolic",
            single is not None,
        )
        item("Copy Path", self._copy_selected_paths, "edit-copy-symbolic", any_target)
        item("Move To...", lambda: self._move_or_copy(True), "edit-cut-symbolic", any_target)
        item("Copy To...", lambda: self._move_or_copy(False), "edit-copy-symbolic", any_target)
        menu.append(Gtk.SeparatorMenuItem())
        item(
            "Move to Trash",
            lambda: self._delete_targets(True),
            "user-trash-symbolic",
            any_target,
        )
        item(
            "Delete Permanently",
            lambda: self._delete_targets(False),
            "edit-delete-symbolic",
            any_target,
        )
        return menu

    def _find_child(self, parent_iter, name: str):
        if parent_iter is None:
            tree_iter = self.model.iter_first()
        else:
            tree_iter = self.model.iter_children(parent_iter)
        while tree_iter is not None:
            if self.model.get_value(tree_iter, COL_NAME) == name:
                return tree_iter
            tree_iter = self.model.iter_next(tree_iter)
        return None

    def _reveal_path(self, target: str):
        target = core.normalize_path(target)
        self.stack.set_visible_child_name("main")
        if not (target == self.current_path or target.startswith(self.current_path.rstrip("/") + "/")):
            self.navigate(os.path.dirname(target) or "/")
        relative = os.path.relpath(target, self.current_path)
        parts = [] if relative == "." else relative.split(os.sep)
        parent = None
        for part in parts:
            child = self._find_child(parent, part)
            if child is None:
                if parent is not None:
                    self._ensure_loaded(parent)
                    child = self._find_child(parent, part)
                if child is None:
                    parent = None
                    break
            tree_path = self.model.get_path(child)
            if self.model.iter_has_child(child):
                self.tree.expand_row(tree_path, False)
            parent = child
        if parent is not None:
            tree_path = self.model.get_path(parent)
            selection = self.tree.get_selection()
            selection.unselect_all()
            selection.select_path(tree_path)
            self.tree.scroll_to_cell(tree_path, None, False, 0, 0)
        else:
            self.navigate(os.path.dirname(target) or "/")
            self._select_name(os.path.basename(target))

    def _select_name(self, name: str):
        tree_iter = self._find_child(None, name)
        if tree_iter is not None:
            tree_path = self.model.get_path(tree_iter)
            selection = self.tree.get_selection()
            selection.unselect_all()
            selection.select_path(tree_path)
            self.tree.scroll_to_cell(tree_path, None, False, 0, 0)

    # -- search ------------------------------------------------------------

    def _on_search_changed(self, entry):
        if self._search_timeout:
            GLib.source_remove(self._search_timeout)
            self._search_timeout = 0
        if not entry.get_text().strip():
            self._stop_search_ui(clear_entry=False)
            self.stack.set_visible_child_name("main")
            return
        self._search_timeout = GLib.timeout_add(350, self._start_search)

    def _on_search_mode_changed(self, combo):
        mode = combo.get_active_id() or "contains"
        if mode not in ("contains", "glob", "regex"):
            mode = "contains"
        self.search_mode = mode
        self.settings_data["search_mode"] = mode
        core.save_settings(self.settings_data)
        if self.search_entry.get_text().strip():
            self._start_search()

    def _start_search(self) -> bool:
        self._search_timeout = 0
        query = self.search_entry.get_text().strip()
        if not query:
            return False
        if self._search_event is not None:
            self._search_event.set()
        event = threading.Event()
        self._search_event = event
        self.search_model.clear()
        self.stack.set_visible_child_name("search")
        self.search_label.set_text(f'Searching for "{query}" in {self.current_path} ...')
        root = self.current_path
        mode = self.search_mode

        def work():
            error = None
            try:
                results = core.search_tree(
                    root, query, limit=SEARCH_LIMIT, stop_event=event, mode=mode
                )
            except Exception as exc:  # e.g. an invalid regular expression
                results = []
                error = str(exc)
            GLib.idle_add(self._fill_search, results, event, query, root, error)

        threading.Thread(target=work, daemon=True).start()
        return False

    def _fill_search(self, results, event, query, root, error=None) -> bool:
        if event.is_set() or event is not self._search_event or self._closing:
            return False
        if error:
            self.search_label.set_text(f"Invalid search: {error}")
            return False
        for path in results:
            try:
                info = core.path_info(path)
            except OSError:
                continue
            self.search_model.append(
                (
                    self._icon_for(info),
                    info.name,
                    info.path,
                    info.type_label,
                    info.size,
                    info.mtime_str,
                )
            )
        suffix = " (limit reached)" if len(results) >= SEARCH_LIMIT else ""
        self.search_label.set_text(
            f'{len(results)} result(s) for "{query}" in {root}{suffix}'
        )
        return False

    def _stop_search_ui(self, clear_entry: bool = False):
        if self._search_timeout:
            GLib.source_remove(self._search_timeout)
            self._search_timeout = 0
        if self._search_event is not None:
            self._search_event.set()
            self._search_event = None
        if clear_entry and self.search_entry.get_text():
            self.search_entry.set_text("")

    def _on_stop_search(self, _entry):
        self._stop_search_ui(clear_entry=True)
        self.stack.set_visible_child_name("main")

    def _on_search_row_activated(self, _tree, tree_path, _column):
        tree_iter = self.search_model.get_iter(tree_path)
        if tree_iter is not None:
            self._reveal_path(self.search_model.get_value(tree_iter, SC_PATH))

    # -- selection / checks ------------------------------------------------

    def _active_view(self) -> Gtk.TreeView:
        if self.stack.get_visible_child_name() == "search":
            return self.search_tree
        return self.tree

    def _selected_paths(self) -> list[str]:
        view = self._active_view()
        model, rows = view.get_selection().get_selected_rows()
        paths = []
        for tree_path in rows:
            tree_iter = model.get_iter(tree_path)
            if tree_iter is None:
                continue
            path = (
                model.get_value(tree_iter, SC_PATH)
                if view is self.search_tree
                else model.get_value(tree_iter, COL_PATH)
            )
            if path:
                paths.append(path)
        return paths

    def _collect_targets(self) -> list[str]:
        if self._checked:
            return sorted(self._checked)
        return self._selected_paths()

    def _on_check_toggled(self, _renderer, path):
        if isinstance(path, str):
            path = Gtk.TreePath.new_from_string(path)
        tree_iter = self.model.get_iter(path)
        if tree_iter is None:
            return
        path = self.model.get_value(tree_iter, COL_PATH)
        if not path:
            return
        new_value = not self.model.get_value(tree_iter, COL_CHECKED)
        self.model.set_value(tree_iter, COL_CHECKED, new_value)
        if new_value:
            self._checked.add(path)
        else:
            self._checked.discard(path)
        self._update_action_buttons()
        self._update_stats()

    def _select_all(self):
        if self.stack.get_visible_child_name() == "search":
            self.search_tree.get_selection().select_all()
        else:
            def walk(tree_iter):
                while tree_iter is not None:
                    path = self.model.get_value(tree_iter, COL_PATH)
                    if path:
                        self.model.set_value(tree_iter, COL_CHECKED, True)
                        self._checked.add(path)
                    if self.model.iter_has_children(tree_iter):
                        walk(self.model.iter_children(tree_iter))
                    tree_iter = self.model.iter_next(tree_iter)

            walk(self.model.iter_first())
        self._update_action_buttons()
        self._update_stats()

    def _clear_checks(self):
        def walk(tree_iter):
            while tree_iter is not None:
                if self.model.get_value(tree_iter, COL_CHECKED):
                    self.model.set_value(tree_iter, COL_CHECKED, False)
                if self.model.iter_has_children(tree_iter):
                    walk(self.model.iter_children(tree_iter))
                tree_iter = self.model.iter_next(tree_iter)

        walk(self.model.iter_first())
        self._checked.clear()
        self.tree.get_selection().unselect_all()
        self.search_tree.get_selection().unselect_all()
        self._update_action_buttons()
        self._update_stats()

    def _toggle_selected(self):
        view = self._active_view()
        if view is self.search_tree:
            return
        model, rows = view.get_selection().get_selected_rows()
        for tree_path in rows:
            self._on_check_toggled(None, tree_path)

    def _update_action_buttons(self):
        count = len(self._collect_targets())
        self.trash_button.set_label(f"Trash ({count})" if count else "Trash")
        self.delete_button.set_label(f"Delete ({count})" if count else "Delete")

    def _update_stats(self):
        entries = self.model.iter_n_children(None)
        checked_values = [self._size_by_path.get(p, -1) for p in self._checked]
        checked_size = sum(max(0, value) for value in checked_values)
        still_scanning = any(value < 0 for value in checked_values)
        usage = core.disk_usage(self.current_path)
        folder_text = (
            core.human_size(self._root_total) if self._root_scanned else "scanning..."
        )
        parts = [f"{folder_text} in folder", f"{entries} entries"]
        if self._checked:
            size_text = core.human_size(checked_size) + (
                ", scanning…" if still_scanning else ""
            )
            parts.append(f"{len(self._checked)} checked ({size_text})")
        if usage is not None:
            parts.append(f"{core.human_size(usage.free)} free of {core.human_size(usage.total)}")
        self.status_stats.set_text("   •   ".join(parts))
        self.status_path.set_text(self.current_path)
        if hasattr(self, "empty_state"):
            self.empty_state.set_visible(entries == 0)

    # -- inspector ---------------------------------------------------------

    def _on_selection_changed(self, _selection):
        self._update_action_buttons()
        if self._inspector_timeout:
            GLib.source_remove(self._inspector_timeout)
            self._inspector_timeout = 0
        self._inspector_timeout = GLib.timeout_add(200, self._update_inspector)

    def _update_inspector(self) -> bool:
        self._inspector_timeout = 0
        paths = self._selected_paths()
        if not paths:
            self._clear_inspector()
            return False
        path = paths[0]
        try:
            info = core.path_info(path)
        except OSError:
            self._clear_inspector()
            return False
        self._inspector_path = path
        self._inspector_token += 1
        token = self._inspector_token
        self.inspector_name.set_text(info.name)
        self.inspector_path.set_text(path)
        self.inspector_icon.set_from_icon_name(
            self._icon_for(info), Gtk.IconSize.DIALOG
        )
        values = self._inspector_values
        values["Type"].set_text(info.type_label)
        if info.is_dir:
            known = self._size_by_path.get(path, -1)
            values["Size"].set_text(
                core.human_size(known) if known >= 0 else "scanning..."
            )
        else:
            values["Size"].set_text(core.human_size(info.size))
        values["Permissions"].set_text(f"{info.mode_str} ({stat.S_IMODE(info.mode):03o})")
        values["Owner"].set_text(info.owner)
        values["Group"].set_text(info.group)
        values["Modified"].set_text(info.mtime_str)
        values["Mount"].set_text(self._mount_for(path))
        if info.target:
            self._inspector_target.set_text(info.target)
            self._inspector_target_row.show()
        else:
            self._inspector_target_row.hide()
        if info.is_dir:
            values["Items"].set_text("counting...")
            if self._inspector_stop is not None:
                self._inspector_stop.set()
            stop_event = threading.Event()
            self._inspector_stop = stop_event

            def count_work():
                try:
                    files, dirs, size = core.count_tree(path, stop_event)
                except core.ScanCancelled:
                    return
                except Exception:
                    files = dirs = size = 0
                GLib.idle_add(self._inspector_counts_done, token, files, dirs, size)

            threading.Thread(target=count_work, daemon=True).start()
        else:
            values["Items"].set_text("1 file" if info.kind == "file" else "-")
        return False

    def _inspector_counts_done(self, token, files, dirs, size) -> bool:
        if token != self._inspector_token or self._closing:
            return False
        self._inspector_values["Items"].set_text(
            f"{files} files, {dirs} folders ({core.human_size(size)})"
        )
        self._inspector_values["Size"].set_text(core.human_size(size))
        return False

    def _clear_inspector(self):
        self._inspector_path = None
        self._inspector_token += 1
        if self._inspector_stop is not None:
            self._inspector_stop.set()
            self._inspector_stop = None
        self.inspector_name.set_text("Nothing selected")
        self.inspector_path.set_text("")
        self.inspector_icon.set_from_icon_name("folder-symbolic", Gtk.IconSize.DIALOG)
        for label in self._inspector_values.values():
            label.set_text("-")
        self._inspector_target_row.hide()

    def _mount_for(self, path: str) -> str:
        best = "/"
        for mount in self._mounts:
            mountpoint = mount.mountpoint.rstrip("/") or "/"
            if path == mountpoint or path.startswith(mountpoint + "/"):
                if len(mountpoint) > len(best):
                    best = mountpoint
        return best

    def _open_inspector_path(self):
        if self._inspector_path:
            self._open_path(self._inspector_path)

    def _terminal_inspector_path(self):
        if self._inspector_path:
            target = self._inspector_path
            directory = target if os.path.isdir(target) else os.path.dirname(target)
            self._open_terminal(directory or "/")

    def _copy_inspector_path(self):
        if self._inspector_path:
            Gtk.Clipboard.get(Gdk.SELECTION_CLIPBOARD).set_text(
                self._inspector_path, -1
            )
            Gtk.Clipboard.get(Gdk.SELECTION_CLIPBOARD).store()

    def _permissions_inspector_path(self):
        if self._inspector_path:
            self._permissions_for(self._inspector_path)

    def _trash_inspector_path(self):
        if self._inspector_path:
            self._delete_targets(True, paths=[self._inspector_path])

    def _delete_inspector_path(self):
        if self._inspector_path:
            self._delete_targets(False, paths=[self._inspector_path])

    # -- icons -------------------------------------------------------------

    def _icon_for(self, info: core.EntryInfo) -> str:
        if info.kind == "dir":
            return "folder-symbolic"
        executable = bool(info.mode & 0o111)
        extension = os.path.splitext(info.name)[1].lower()
        cache_key = (info.kind, executable, extension)
        cached = self._icon_cache.get(cache_key)
        if cached is not None:
            return cached
        icon = self._compute_icon(info.kind, executable, extension)
        self._icon_cache[cache_key] = icon
        return icon

    def _compute_icon(self, kind: str, executable: bool, extension: str) -> str:
        if kind == "link":
            return self._first_icon("emblem-symbolic-link-symbolic", "emblem-symbolic-link")
        if kind == "other":
            return "dialog-question-symbolic"
        if executable:
            return self._first_icon(
                "application-x-executable-symbolic", "text-x-generic-symbolic"
            )
        if extension in {".png", ".jpg", ".jpeg", ".gif", ".webp", ".svg", ".bmp", ".ico", ".tiff"}:
            return self._first_icon("image-x-generic-symbolic", "image-x-generic")
        if extension in {".mp3", ".wav", ".flac", ".ogg", ".m4a", ".opus"}:
            return self._first_icon("audio-x-generic-symbolic", "audio-x-generic")
        if extension in {".mp4", ".mkv", ".webm", ".avi", ".mov"}:
            return self._first_icon("video-x-generic-symbolic", "video-x-generic")
        if extension in {".zip", ".tar", ".gz", ".xz", ".bz2", ".7z", ".deb", ".rpm", ".snap", ".flatpak"}:
            return self._first_icon("package-x-generic-symbolic", "package-x-generic")
        if extension in {".pdf"}:
            return self._first_icon("application-pdf-symbolic", "x-office-document-symbolic")
        if extension in {".html", ".htm"}:
            return self._first_icon("text-html-symbolic", "text-x-generic-symbolic")
        if extension in {".sh", ".bash", ".zsh", ".py", ".js", ".ts", ".c", ".h", ".cpp", ".rs", ".go", ".json", ".xml", ".yml", ".yaml", ".toml", ".ini", ".conf"}:
            return self._first_icon("text-x-script-symbolic", "text-x-generic-symbolic")
        return self._first_icon("text-x-generic-symbolic", "text-x-generic")

    def _first_icon(self, *names: str) -> str:
        theme = Gtk.IconTheme.get_default()
        if theme is not None:
            for name in names:
                if theme.has_icon(name):
                    return name
        return names[-1]

    # -- opening -----------------------------------------------------------

    def _open_path(self, path: str):
        if not os.path.lexists(path):
            self._show_message(Gtk.MessageType.ERROR, "Missing", f"Path no longer exists:\n{path}")
            return
        try:
            subprocess.Popen(
                ["xdg-open", path],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                start_new_session=True,
            )
        except OSError as exc:
            self._show_message(Gtk.MessageType.ERROR, "Cannot open", str(exc))

    def _open_terminal(self, directory: str):
        for name, command in TERMINALS:
            if shutil.which(name) is None:
                continue
            args = list(command)
            if name != "x-terminal-emulator":
                args.append(directory)
            try:
                subprocess.Popen(
                    args,
                    cwd=directory,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    start_new_session=True,
                )
                return
            except OSError:
                continue
        self._show_message(
            Gtk.MessageType.ERROR,
            "No terminal found",
            "Install a terminal emulator to use this feature.",
        )

    def _open_terminal_here(self):
        self._open_terminal(self.current_path)

    # -- operations --------------------------------------------------------

    def _targets_or_warn(self) -> list[str]:
        targets = self._collect_targets()
        if not targets:
            self._show_message(
                Gtk.MessageType.INFO,
                "Nothing selected",
                "Select a row or tick a checkbox first.",
            )
        return targets

    def _delete_targets(self, prefer_trash: bool, paths: list[str] | None = None):
        targets = paths if paths else self._targets_or_warn()
        if not targets:
            return
        blocked = [t for t in targets if core.is_protected(t)]
        if blocked:
            self._show_message(
                Gtk.MessageType.ERROR,
                "Protected paths",
                "These paths can never be deleted as a whole:\n\n" + "\n".join(blocked),
            )
            targets = [t for t in targets if not core.is_protected(t)]
            if not targets:
                return
        sizes = {t: max(0, self._size_by_path.get(t, 0)) for t in targets}
        dialog = ConfirmDeleteDialog(self, targets, sizes, self.dry_run, prefer_trash)
        response = dialog.run()
        plan = dialog.get_plan() if response == Gtk.ResponseType.OK else None
        dialog.destroy()
        if not plan:
            return
        final_paths, use_trash = plan
        if not final_paths:
            self._show_message(
                Gtk.MessageType.INFO, "Nothing to delete", "All items were unchecked."
            )
            return
        title = "Dry run: delete" if self.dry_run else ("Moving to Trash..." if use_trash else "Deleting...")
        self._run_background(
            title, lambda log: self._delete_worker(final_paths, use_trash, log)
        )

    def _delete_worker(self, paths: list[str], use_trash: bool, log) -> str:
        user_paths: list[str] = []
        root_paths: list[str] = []
        for path in paths:
            if core.is_protected(path):
                log(f"BLOCKED (protected): {path}")
                continue
            needs_root = core.path_needs_root(path)
            if self.dry_run:
                if use_trash and not needs_root:
                    action = "gio trash"
                elif needs_root:
                    action = "(admin) rm -rf"
                else:
                    action = "rm -rf"
                log(f"[dry-run] {action} -- {path}")
                continue
            if needs_root:
                root_paths.append(path)
            else:
                user_paths.append(path)

        if self.dry_run:
            core.append_action_log("DRY-RUN delete: " + ", ".join(paths))
            return "Dry run finished - nothing was changed."

        done = failed = 0
        for path in user_paths:
            if use_trash:
                result = subprocess.run(
                    ["gio", "trash", "--", path], capture_output=True, text=True
                )
                if result.returncode == 0:
                    log(f"Trashed: {path}")
                    done += 1
                else:
                    log(f"FAILED trash: {path}: {result.stderr.strip()}")
                    failed += 1
                continue
            try:
                if os.path.islink(path) or os.path.isfile(path):
                    os.unlink(path)
                elif os.path.isdir(path):
                    shutil.rmtree(path)
                elif os.path.lexists(path):
                    os.unlink(path)
                else:
                    log(f"Missing: {path}")
                    continue
                log(f"Deleted: {path}")
                done += 1
            except OSError as exc:
                log(f"FAILED: {path}: {exc}")
                failed += 1

        if root_paths:
            if core.can_elevate():
                log(f"Requesting administrator rights for {len(root_paths)} system path(s)...")
                try:
                    result = subprocess.run(["pkexec", "rm", "-rf", "--"] + root_paths)
                    if result.returncode == 0:
                        log(f"Deleted {len(root_paths)} system path(s).")
                        done += len(root_paths)
                    else:
                        log(f"Administrator deletion failed (exit {result.returncode}).")
                        failed += len(root_paths)
                except OSError as exc:
                    log(f"FAILED: {exc}")
                    failed += len(root_paths)
            else:
                log("pkexec is not available - cannot delete system paths.")
                failed += len(root_paths)

        core.append_action_log(
            f"{'Trash' if use_trash else 'Delete'}: {done} ok, {failed} failed: "
            + ", ".join(paths)
        )
        return f"Finished: {done} removed, {failed} failed."

    def _move_or_copy(self, move: bool):
        targets = self._targets_or_warn()
        if not targets:
            return
        destination = self._choose_folder(
            "Move to folder" if move else "Copy to folder"
        )
        if not destination:
            return
        conflicts = [
            t for t in targets
            if os.path.lexists(os.path.join(destination, os.path.basename(t.rstrip("/"))))
        ]
        if conflicts:
            self._show_message(
                Gtk.MessageType.WARNING,
                "Some items already exist",
                f"{len(conflicts)} item(s) already exist in the destination and will be skipped.",
            )
        self._run_background(
            "Dry run: transfer" if self.dry_run else ("Moving..." if move else "Copying..."),
            lambda log: self._transfer_worker(targets, destination, move, log),
        )

    def _transfer_worker(self, targets, destination: str, move: bool, log) -> str:
        done = failed = skipped = 0
        for source in targets:
            name = os.path.basename(source.rstrip("/")) or source
            target = os.path.join(destination, name)
            if os.path.lexists(target):
                log(f"Skipped (already exists): {source}")
                skipped += 1
                continue
            if self.dry_run:
                log(f"[dry-run] {'mv' if move else 'cp -a'} -- {source} {target}")
                continue
            if move:
                needs_root = core.path_needs_root(source) or not os.access(
                    destination, os.W_OK
                )
            else:
                needs_root = not os.access(source, os.R_OK | os.X_OK) or not os.access(
                    destination, os.W_OK
                )
            if needs_root:
                if not core.can_elevate():
                    log(f"Needs administrator, skipped: {source}")
                    failed += 1
                    continue
                command = ["pkexec", "mv" if move else "cp", "-a", "--", source, target]
                try:
                    result = subprocess.run(command)
                    if result.returncode == 0:
                        log(f"{'Moved' if move else 'Copied'}: {source} -> {target}")
                        done += 1
                    else:
                        log(f"FAILED (exit {result.returncode}): {source}")
                        failed += 1
                except OSError as exc:
                    log(f"FAILED: {source}: {exc}")
                    failed += 1
                continue
            try:
                if move:
                    shutil.move(source, target)
                elif os.path.isdir(source) and not os.path.islink(source):
                    shutil.copytree(source, target, symlinks=True)
                else:
                    shutil.copy2(source, target, follow_symlinks=False)
                log(f"{'Moved' if move else 'Copied'}: {source} -> {target}")
                done += 1
            except OSError as exc:
                log(f"FAILED: {source}: {exc}")
                failed += 1
        core.append_action_log(
            f"{'Move' if move else 'Copy'} to {destination}: {done} ok, {failed} failed, {skipped} skipped"
        )
        if self.dry_run:
            return "Dry run finished - nothing was changed."
        return f"Finished: {done} done, {failed} failed, {skipped} skipped."

    def _choose_folder(self, title: str) -> str | None:
        dialog = Gtk.FileChooserDialog(
            title,
            self,
            Gtk.FileChooserAction.SELECT_FOLDER,
            ("Cancel", Gtk.ResponseType.CANCEL, "Select", Gtk.ResponseType.OK),
        )
        dialog.set_modal(True)
        try:
            dialog.set_current_folder(self.current_path)
        except OSError:
            dialog.set_current_folder(core.user_home())
        result = dialog.run()
        destination = dialog.get_filename() if result == Gtk.ResponseType.OK else None
        dialog.destroy()
        return destination

    def _new_folder(self):
        name = PromptDialog(self, "New Folder", f"Create a folder in:\n{self.current_path}").get_text()
        if not name:
            return
        self._create_entry(name, folder=True)

    def _new_file(self):
        name = PromptDialog(self, "New File", f"Create an empty file in:\n{self.current_path}").get_text()
        if not name:
            return
        self._create_entry(name, folder=False)

    def _create_entry(self, name: str, folder: bool):
        if "/" in name or name in (".", ".."):
            self._show_message(Gtk.MessageType.ERROR, "Invalid name", "The name cannot contain '/'.")
            return
        target = os.path.join(self.current_path, name)
        if os.path.lexists(target):
            self._show_message(Gtk.MessageType.ERROR, "Already exists", target)
            return
        try:
            if core.path_needs_root(target):
                if not core.can_elevate():
                    self._show_message(
                        Gtk.MessageType.ERROR,
                        "Administrator required",
                        "pkexec is not available to create this entry.",
                    )
                    return
                command = ["pkexec", "mkdir", "--", target] if folder else ["pkexec", "touch", "--", target]
                result = subprocess.run(command)
                if result.returncode != 0:
                    self._show_message(Gtk.MessageType.ERROR, "Failed", "The administrator action failed.")
                    return
            else:
                if folder:
                    os.mkdir(target)
                else:
                    with open(target, "x", encoding="utf-8"):
                        pass
        except OSError as exc:
            self._show_message(Gtk.MessageType.ERROR, "Cannot create", str(exc))
            return
        self._refresh()

    def _rename_selected(self):
        targets = self._targets_or_warn()
        if len(targets) != 1:
            self._show_message(
                Gtk.MessageType.INFO, "Rename", "Select exactly one item to rename."
            )
            return
        source = targets[0]
        current_name = os.path.basename(source.rstrip("/")) or source
        new_name = PromptDialog(
            self, "Rename", f"New name for:\n{source}", current_name
        ).get_text()
        if not new_name or new_name == current_name:
            return
        if "/" in new_name or new_name in (".", ".."):
            self._show_message(Gtk.MessageType.ERROR, "Invalid name", "The name cannot contain '/'.")
            return
        target = os.path.join(os.path.dirname(source), new_name)
        if os.path.lexists(target):
            self._show_message(Gtk.MessageType.ERROR, "Already exists", target)
            return
        try:
            if core.path_needs_root(source):
                if not core.can_elevate():
                    self._show_message(Gtk.MessageType.ERROR, "Administrator required", "pkexec is not available.")
                    return
                result = subprocess.run(["pkexec", "mv", "--", source, target])
                if result.returncode != 0:
                    self._show_message(Gtk.MessageType.ERROR, "Rename failed", "The administrator action failed.")
                    return
            else:
                os.rename(source, target)
        except OSError as exc:
            self._show_message(Gtk.MessageType.ERROR, "Rename failed", str(exc))
            return
        self._refresh()

    def _permissions_selected(self):
        targets = self._targets_or_warn()
        if len(targets) != 1:
            self._show_message(
                Gtk.MessageType.INFO, "Permissions", "Select exactly one item first."
            )
            return
        self._permissions_for(targets[0])

    def _permissions_for(self, path: str):
        try:
            info = core.path_info(path)
        except OSError as exc:
            self._show_message(Gtk.MessageType.ERROR, "Cannot inspect", str(exc))
            return
        if info.is_link:
            self._show_message(
                Gtk.MessageType.INFO,
                "Symlink",
                "Permissions of a symlink cannot be changed. Select its target instead.",
            )
            return
        dialog = PermissionsDialog(self, info)
        response = dialog.run()
        values = dialog.get_values() if response == Gtk.ResponseType.OK else None
        recursive = dialog.is_recursive() if response == Gtk.ResponseType.OK else False
        dialog.destroy()
        if not values:
            return
        mode, owner, group = values
        if mode == stat.S_IMODE(info.mode):
            mode = None
        if owner == info.owner:
            owner = None
        if group == info.group:
            group = None
        if mode is None and owner is None and group is None:
            return
        if owner:
            try:
                import pwd as pwd_module
                pwd_module.getpwnam(owner)
            except KeyError:
                self._show_message(Gtk.MessageType.ERROR, "Unknown user", owner)
                return
        if group:
            try:
                import grp as grp_module
                grp_module.getgrnam(group)
            except KeyError:
                self._show_message(Gtk.MessageType.ERROR, "Unknown group", group)
                return
        self._apply_permissions(path, mode, owner, group, recursive)

    def _apply_permissions(self, path: str, mode, owner, group, recursive=False):
        extra = ["-R"] if recursive else []
        try:
            if mode is not None:
                command = ["chmod"] + extra + [f"{mode:o}", "--", path]
                if core.owns_path(path) or os.geteuid() == 0:
                    try:
                        if subprocess.run(command).returncode != 0 and not self._privileged(command):
                            return
                    except OSError:
                        if not self._privileged(command):
                            return
                elif not self._privileged(command):
                    return
            if owner or group:
                if owner and group:
                    spec = f"{owner}:{group}"
                elif owner:
                    spec = owner
                else:
                    spec = f":{group}"
                if not self._privileged(["chown"] + extra + ["--", spec, path]):
                    return
        finally:
            self._refresh()

    def _privileged(self, args: list[str]) -> bool:
        if not core.can_elevate():
            self._show_message(
                Gtk.MessageType.ERROR,
                "Administrator required",
                "pkexec is not available on this system.",
            )
            return False
        try:
            result = subprocess.run(["pkexec"] + args)
        except OSError as exc:
            self._show_message(Gtk.MessageType.ERROR, "Failed", str(exc))
            return False
        if result.returncode != 0:
            self._show_message(
                Gtk.MessageType.ERROR,
                "Failed",
                f"The administrator action failed (exit {result.returncode}).",
            )
            return False
        return True

    def _properties_selected(self):
        targets = self._targets_or_warn()
        if not targets:
            return
        path = targets[0]
        try:
            dialog = PropertiesDialog(self, path, self._mount_for(path))
        except OSError as exc:
            self._show_message(Gtk.MessageType.ERROR, "Cannot inspect", str(exc))
            return
        dialog.run()
        dialog.destroy()

    def _export_report(self, fmt: str):
        filters = {
            "json": ("JSON report", "*.json", "json"),
            "csv": ("CSV report", "*.csv", "csv"),
            "md": ("Markdown report", "*.md", "md"),
        }
        label, pattern, extension = filters[fmt]
        dialog = Gtk.FileChooserDialog(
            "Export report",
            self,
            Gtk.FileChooserAction.SAVE,
            ("Cancel", Gtk.ResponseType.CANCEL, "Save", Gtk.ResponseType.OK),
        )
        dialog.set_modal(True)
        dialog.set_do_overwrite_confirmation(True)
        dialog.set_current_name(f"folder-clear-report.{extension}")
        file_filter = Gtk.FileFilter()
        file_filter.set_name(label)
        file_filter.add_pattern(pattern)
        dialog.add_filter(file_filter)
        try:
            dialog.set_current_folder(core.user_home())
        except OSError:
            pass
        result = dialog.run()
        path = dialog.get_filename() if result == Gtk.ResponseType.OK else None
        dialog.destroy()
        if not path:
            return
        rows = self._loaded_rows()
        meta = {"root": self.current_path, "entries": len(rows)}
        if fmt == "json":
            text = core.rows_to_json(rows, meta)
        elif fmt == "csv":
            text = core.rows_to_csv(rows)
        else:
            text = core.rows_to_markdown(rows, meta)
        try:
            with open(path, "w", encoding="utf-8") as handle:
                handle.write(text)
        except OSError as exc:
            self._show_message(Gtk.MessageType.ERROR, "Cannot save", str(exc))
            return
        self._show_message(
            Gtk.MessageType.INFO,
            "Report saved",
            f"{len(rows)} loaded entries written to:\n{path}",
        )

    def _loaded_rows(self) -> list[dict]:
        type_labels = {"dir": "Folder", "file": "File", "link": "Symlink", "other": "Special", "msg": "Message"}
        rows: list[dict] = []

        def walk(tree_iter):
            while tree_iter is not None:
                path = self.model.get_value(tree_iter, COL_PATH)
                if path:
                    size = max(0, self.model.get_value(tree_iter, COL_SIZE))
                    rows.append(
                        {
                            "path": path,
                            "name": self.model.get_value(tree_iter, COL_NAME),
                            "type": type_labels.get(
                                self.model.get_value(tree_iter, COL_KIND), "Item"
                            ),
                            "size_bytes": size,
                            "size_human": core.human_size(size),
                            "permissions": self.model.get_value(tree_iter, COL_PERMS),
                            "owner": self.model.get_value(tree_iter, COL_OWNER),
                            "group": self.model.get_value(tree_iter, COL_GROUP),
                            "modified": self.model.get_value(tree_iter, COL_MTIME),
                        }
                    )
                if self.model.iter_has_children(tree_iter):
                    walk(self.model.iter_children(tree_iter))
                tree_iter = self.model.iter_next(tree_iter)

        walk(self.model.iter_first())
        return rows

    # -- extra tools -------------------------------------------------------

    def _open_preview(self, path=None):
        target = path
        if target is None:
            targets = self._collect_targets()
            if len(targets) != 1:
                self._show_message(
                    Gtk.MessageType.INFO, "Preview", "Select exactly one file to preview."
                )
                return
            target = targets[0]
        if os.path.isdir(target):
            self._show_message(
                Gtk.MessageType.INFO, "Preview", "Preview works on files, not folders."
            )
            return
        dialog = PreviewDialog(self, target)
        dialog.run()
        dialog.destroy()

    def _open_checksum(self):
        targets = self._targets_or_warn()
        if not targets:
            return
        dialog = ChecksumDialog(self, targets)
        dialog.run()
        dialog.destroy()

    def _open_duplicates(self):
        dialog = DuplicatesDialog(self, self.current_path)
        dialog.run()
        dialog.destroy()

    def _open_empty_dirs(self):
        dialog = EmptyDirsDialog(self, self.current_path)
        dialog.run()
        dialog.destroy()

    def _open_large_files(self):
        dialog = LargeFilesDialog(self, self.current_path)
        dialog.run()
        dialog.destroy()

    def _open_content_search(self):
        dialog = ContentSearchDialog(self, self.current_path)
        dialog.run()
        dialog.destroy()

    def _open_junk(self):
        dialog = JunkFinderDialog(self, self.current_path)
        dialog.run()
        dialog.destroy()

    def _open_old_files(self):
        dialog = OldFilesDialog(self, self.current_path)
        dialog.run()
        dialog.destroy()

    def _open_type_breakdown(self):
        dialog = TypeBreakdownDialog(self, self.current_path)
        dialog.run()
        dialog.destroy()

    def _open_large_dirs(self):
        dialog = LargeDirsDialog(self, self.current_path)
        dialog.run()
        dialog.destroy()

    def _open_mounts(self):
        dialog = MountsDialog(self, self.current_path)
        dialog.run()
        dialog.destroy()

    def _open_compare(self):
        dialog = CompareDialog(self, self.current_path)
        dialog.run()
        dialog.destroy()

    def _open_trash(self):
        dialog = TrashDialog(self)
        dialog.run()
        dialog.destroy()

    def _open_system_info(self):
        dialog = SystemInfoDialog(self)
        dialog.run()
        dialog.destroy()

    def _open_features(self):
        dialog = FeaturesDialog(self)
        dialog.run()
        dialog.destroy()

    def _open_bookmarks(self):
        dialog = BookmarksDialog(self, self.bookmarks, self.current_path)
        dialog.run()
        self.bookmarks = dialog.get_bookmarks()
        dialog.destroy()
        self.settings_data["bookmarks"] = self.bookmarks
        core.save_settings(self.settings_data)
        self._rebuild_sidebar()
        row = self._sidebar_rows.get(self.current_path)
        if row is not None:
            self.sidebar.select_row(row)

    def _open_sync(self):
        dialog = SyncDialog(self)
        dialog.run()
        dialog.destroy()

    def _open_docker(self):
        dialog = DockerDialog(self)
        dialog.run()
        dialog.destroy()

    def _toggle_bookmark(self):
        if self.current_path in self.bookmarks:
            self.bookmarks.remove(self.current_path)
        else:
            self.bookmarks.append(self.current_path)
        self.settings_data["bookmarks"] = self.bookmarks
        core.save_settings(self.settings_data)
        self._rebuild_sidebar()
        row = self._sidebar_rows.get(self.current_path)
        if row is not None:
            self.sidebar.select_row(row)

    def _copy_selected_paths(self):
        targets = self._targets_or_warn()
        if not targets:
            return
        clipboard = Gtk.Clipboard.get(Gdk.SELECTION_CLIPBOARD)
        clipboard.set_text("\n".join(targets), -1)
        clipboard.store()

    def _bulk_rename(self):
        targets = self._targets_or_warn()
        if not targets:
            return
        dialog = BulkRenameDialog(self, targets)
        dialog.run()
        applied = dialog.applied
        dialog.destroy()
        if applied:
            self._refresh()

    def _compress_selected(self):
        targets = self._targets_or_warn()
        if not targets:
            return
        dialog = Gtk.FileChooserDialog(
            "Save archive",
            self,
            Gtk.FileChooserAction.SAVE,
            ("Cancel", Gtk.ResponseType.CANCEL, "Save", Gtk.ResponseType.OK),
        )
        dialog.set_do_overwrite_confirmation(True)
        dialog.set_current_name(f"folder-clear-{time.strftime('%Y%m%d-%H%M')}.tar.gz")
        for name, pattern in (
            ("Tar GZip", "*.tar.gz"),
            ("Tar XZ", "*.tar.xz"),
            ("Zip", "*.zip"),
        ):
            file_filter = Gtk.FileFilter()
            file_filter.set_name(name)
            file_filter.add_pattern(pattern)
            dialog.add_filter(file_filter)
        response = dialog.run()
        destination = dialog.get_filename() if response == Gtk.ResponseType.OK else None
        dialog.destroy()
        if not destination:
            return
        lower = destination.lower()
        if lower.endswith(".zip"):
            fmt = "zip"
        elif lower.endswith((".tar.xz", ".txz")):
            fmt = "tar.xz"
        else:
            fmt = "tar.gz"
            if not lower.endswith((".tar.gz", ".tgz")):
                destination += ".tar.gz"
        self._run_background(
            "Compressing...",
            lambda log: self._compress_worker(targets, destination, fmt, log),
        )

    def _compress_worker(self, targets, destination, fmt, log) -> str:
        if self.dry_run:
            log(f"[dry-run] would create a {fmt} archive: {destination}")
            for target in targets:
                log(f"  + {target}")
            return "Dry run finished - nothing was changed."
        log(f"Creating {fmt} archive: {destination}")
        try:
            path = core.create_archive(targets, destination, fmt=fmt)
        except Exception as exc:  # noqa: BLE001 - shown to the user
            log(f"ERROR: {exc}")
            return "Compression failed."
        log(f"Created: {path} ({core.human_size(os.path.getsize(path))})")
        core.append_action_log(f"Archive {fmt}: {path} <- " + ", ".join(targets))
        return "Archive created."

    def _extract_selected(self):
        targets = self._targets_or_warn()
        if len(targets) != 1:
            self._show_message(
                Gtk.MessageType.INFO, "Extract", "Select exactly one archive first."
            )
            return
        archive = targets[0]
        if core.archive_kind(archive) is None:
            self._show_message(
                Gtk.MessageType.ERROR, "Not an archive", archive
            )
            return
        destination = self._choose_folder("Extract to folder")
        if not destination:
            return
        self._run_background(
            "Extracting...",
            lambda log: self._extract_worker(archive, destination, log),
        )

    def _extract_worker(self, archive, destination, log) -> str:
        if self.dry_run:
            log(f"[dry-run] extract {archive} -> {destination}")
            return "Dry run finished - nothing was changed."
        try:
            count = core.extract_archive(archive, destination)
        except Exception as exc:  # noqa: BLE001 - shown to the user
            log(f"ERROR: {exc}")
            return "Extraction failed."
        log(f"Extracted {count} file(s) to {destination}")
        core.append_action_log(f"Extract {archive} -> {destination}")
        return "Extraction finished."

    # -- background tasks --------------------------------------------------

    def _run_background(self, title: str, work):
        self._background_active = True
        dialog = ProgressDialog(self, title)
        dialog.show_all()

        def log(message: str):
            GLib.idle_add(dialog.log, message)

        def runner():
            try:
                summary = work(log)
            except Exception as exc:  # noqa: BLE001 - reported to the user
                log(f"ERROR: {exc}")
                summary = "Finished with errors."
            GLib.idle_add(self._on_task_done, dialog, summary)

        threading.Thread(target=runner, daemon=True).start()

    def _on_task_done(self, dialog: ProgressDialog, summary: str):
        dialog.log("")
        dialog.log(summary)
        dialog.finish()
        self._refresh_after_change()
        self._background_active = False

    def _refresh_after_change(self):
        self.size_scanner.clear_cache()
        path = self.current_path
        while path and not os.path.isdir(path):
            parent = os.path.dirname(path)
            if parent == path:
                path = "/"
                break
            path = parent
        self.current_path = path or "/"
        self._rebuild_sidebar()
        self.navigate(self.current_path)

    # -- keyboard ----------------------------------------------------------

    def _on_key_press(self, _widget, event) -> bool:
        key = event.keyval
        state = event.state
        control = bool(state & Gdk.ModifierType.CONTROL_MASK)
        alt = bool(state & Gdk.ModifierType.MOD1_MASK)
        shift = bool(state & Gdk.ModifierType.SHIFT_MASK)
        focus = self.get_focus()
        if isinstance(focus, (Gtk.Entry, Gtk.TextView)) and key != Gdk.KEY_Escape:
            # Text widgets keep their keys; only the global focus shortcuts stay.
            if not (control and key in (Gdk.KEY_f, Gdk.KEY_l)):
                return False
        if control and shift and key == Gdk.KEY_N:
            self._new_folder()
            return True
        if control and key == Gdk.KEY_f:
            self.search_entry.grab_focus()
            return True
        if control and key == Gdk.KEY_l:
            self.path_entry.grab_focus()
            self.path_entry.select_region(0, -1)
            return True
        if control and key == Gdk.KEY_a:
            self._select_all()
            return True
        if control and key == Gdk.KEY_d:
            self._toggle_bookmark()
            return True
        if control and key == Gdk.KEY_h:
            self._set_show_hidden(not self.show_hidden)
            return True
        if key == Gdk.KEY_F5:
            self._refresh()
            return True
        if key == Gdk.KEY_F2:
            self._rename_selected()
            return True
        if key == Gdk.KEY_F3:
            self._open_preview()
            return True
        if key == Gdk.KEY_F4:
            self._open_terminal_here()
            return True
        if key == Gdk.KEY_F9:
            self._toggle_sidebar()
            return True
        if key == Gdk.KEY_Delete:
            self._delete_targets(True)
            return True
        if key == Gdk.KEY_space:
            self._toggle_selected()
            return True
        if alt and key == Gdk.KEY_Up:
            self._go_up()
            return True
        if alt and key == Gdk.KEY_Left:
            self._go_back()
            return True
        if alt and key == Gdk.KEY_Right:
            self._go_forward()
            return True
        if key == Gdk.KEY_Escape:
            if self.stack.get_visible_child_name() == "search":
                self._stop_search_ui(clear_entry=True)
                self.stack.set_visible_child_name("main")
                return True
            if self.search_entry.get_text():
                self.search_entry.set_text("")
                return True
        return False

    # -- misc --------------------------------------------------------------

    def _show_message(self, message_type, title: str, text: str):
        dialog = Gtk.MessageDialog(self, 0, message_type, Gtk.ButtonsType.OK, title)
        dialog.format_secondary_text(text)
        dialog.run()
        dialog.destroy()

    def _show_stale_mount_dialog(self, path: str):
        """A dead FUSE mount: explain it and offer to unmount it."""
        dialog = Gtk.MessageDialog(
            self,
            0,
            Gtk.MessageType.ERROR,
            Gtk.ButtonsType.NONE,
            "Mount unavailable",
        )
        dialog.format_secondary_text(
            f"{path}\n\n"
            "Transport endpoint is not connected - this is usually a stale FUSE "
            "mount. Unmount it and it disappears from the sidebar."
        )
        dialog.add_button("Close", Gtk.ResponseType.CLOSE)
        dialog.add_button("Copy Command", Gtk.ResponseType.APPLY)
        unmount_button = None
        if core.can_elevate():
            unmount_button = dialog.add_button(
                "Unmount Now (admin)", Gtk.ResponseType.YES
            )
        response = dialog.run()
        dialog.destroy()
        command = f"sudo umount -l -- {shlex.quote(path)}"
        if response == Gtk.ResponseType.APPLY:
            clipboard = Gtk.Clipboard.get(Gdk.SELECTION_CLIPBOARD)
            clipboard.set_text(command, -1)
            clipboard.store()
        elif unmount_button is not None and response == Gtk.ResponseType.YES:
            try:
                result = subprocess.run(["pkexec", "umount", "-l", "--", path])
            except OSError as exc:
                self._show_message(Gtk.MessageType.ERROR, "Unmount failed", str(exc))
                return
            if result.returncode == 0:
                self._mounts = core.read_mounts()
                self._rebuild_sidebar()
                self.navigate(os.path.dirname(path) or "/")
            else:
                self._show_message(
                    Gtk.MessageType.ERROR,
                    "Unmount failed",
                    f"{command}\n\nreturned exit code {result.returncode}.",
                )

    def _show_about(self):
        about = Gtk.AboutDialog()
        about.set_transient_for(self)
        about.set_modal(True)
        about.set_program_name(core.APP_NAME)
        about.set_version(core.APP_VERSION)
        about.set_comments(
            "Scan, inspect and control folders across the whole Linux system.\n\n"
            "Features:\n"
            "• Lazy full-filesystem tree with 4-worker parallel size scanning\n"
            "• Multi-select, bulk trash / permanent delete with typed confirmation\n"
            "• Move, copy, rename, permissions and properties\n"
            "• Privileged actions via pkexec for system paths\n"
            "• Trash or permanent removal, dry-run mode and action log\n"
            "• Light and dark themes, details inspector, JSON/CSV/Markdown export\n"
            "• Zenity fallback for systems without GTK"
        )
        about.set_license_type(Gtk.License.AGPL_3_0)
        about.set_icon_name(
            self._first_icon(core.APP_ID, "system-file-manager")
        )
        about.run()
        about.destroy()


# ---------------------------------------------------------------------------
# Application
# ---------------------------------------------------------------------------


class FolderClearApp(Gtk.Application):
    def __init__(self, options):
        # NON_UNIQUE: `folder-clear /path` while the app is open must open a
        # second window at that path instead of being swallowed by the first.
        super().__init__(
            application_id=core.APP_ID, flags=Gio.ApplicationFlags.NON_UNIQUE
        )
        self.options = options

    def do_activate(self):
        window = self.get_active_window()
        if window is None:
            window = FolderClearWindow(self, self.options)
            window.show_all()
            window.on_shown()
        window.present()


def run_gui(options) -> int:
    app = FolderClearApp(options)
    return app.run([os.path.basename(sys.argv[0]) or "folder-clear"])

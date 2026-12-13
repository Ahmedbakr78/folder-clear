# Contributing to Folder Clear

Thanks for helping! This project is a GTK 3 / Python desktop app with a
GUI-free engine, so it is easy to work on even without a display.

## Development setup

```bash
sudo apt install python3-gi gir1.2-gtk-3.0 zenity pkexec   # UI + optional tools
git clone <your fork>
cd Linux_Folder_clear
./folder-clear.sh
```

No virtualenv or pip packages are needed.

## Running the tests

```bash
python3 -m unittest discover -s tests -v
```

The suite covers `folder_clear_core` and the pure parts of
`folder_clear_sync`. It never needs GTK, a display or a network connection. If
you add engine code, add a test in `tests/test_core.py`; for sync helpers use
`tests/test_sync.py`.

## Code layout

| File | Rule |
| --- | --- |
| `folder_clear_core.py` | No GUI imports. Everything filesystem-related belongs here. |
| `folder_clear_gui.py` | GTK only. Call the engine; do not reimplement file logic. |
| `folder_clear_sync.py` | Matrix transport. Pure helpers at the top, threads below. |
| `folder-clear.py` | CLI and dispatch only. |

## Style

- Python 3.9+, `from __future__ import annotations`, 4-space indentation.
- Keep the existing naming style (snake_case, `_private` helpers).
- Docstrings on public engine functions.
- No new third-party dependencies for the core app.
- GTK calls only from the main thread; long work goes to a thread and comes
  back through `GLib.idle_add`.

## Safety rules for patches

- Never weaken `is_protected`, the confirmation dialogs or the typed `DELETE`
  gate without a design discussion.
- Destructive operations must respect Dry Run and write to the audit log.
- Do not follow symlinks when sizing or deleting.
- Privileged commands must use `pkexec` per operation, never run the whole app
  as root, and must validate paths first.
- Never add demo/fake entries to the UI; show real system data or an explicit
  empty state.

## Pull requests

1. Fork, create a branch (`feature/duplicate-filters`).
2. Make the change, run the tests and the app.
3. Update the docs and `CHANGELOG.md` if behaviour changed.
4. Open the PR with a short description, screenshots for UI changes, and the
   test command output.

Please keep PRs focused - one feature or fix per PR.

## Reporting bugs

Use the GitHub issue template. Include:

- distro and version (`cat /etc/os-release`)
- session (`echo $XDG_SESSION_TYPE`)
- GTK/Python versions
- steps to reproduce
- what you expected and what happened
- terminal output if the app crashed

Do not attach files containing private data. For security issues read
[SECURITY.md](../SECURITY.md).

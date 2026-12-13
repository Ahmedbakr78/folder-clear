# Small screens and "mobile"

## What you get today

Folder Clear is a GTK 3 app and adapts to small windows:

| Width | Behaviour |
| --- | --- |
| >= 820 px | Full layout: sidebar, toolbar actions with labels, inspector |
| < 820 px | Sidebar auto-collapses, secondary toolbar buttons hide |
| < 600 px | Inspector hides, header extras hide, buttons become icon-only, path and search fields shrink |

- Minimum window size: **380 x 420**.
- Every action remains reachable from the menu when a button is hidden.
- Rows are touch-friendly; long-press/right-click opens the context menu.
- The sidebar can still be opened manually on a small screen (`F9` or the
  header button) and overlays the content area by shrinking it.

This makes Folder Clear usable on a small laptop, a tablet and Linux phones
running a GTK environment (for example PinePhone / Librem 5 with Phosh or Plasma
Mobile, where GTK apps run in a container).

## What it is not

It is **not an Android or iOS app**. GTK 3 does not run on those platforms, and
no amount of responsive CSS changes that. A real mobile app would be a separate
project, for example:

- a Flutter/React Native front-end,
- or a small local web UI served by a Python backend on the phone,
- talking to the same engine (scanning, safety, sync) over a local API.

That is a different codebase with its own packaging, permissions and store
requirements; it is not included here and is not pretended to exist.

## Tips on a touch screen

- Use the sidebar to jump between places, then hide it with the header button.
- The path bar, search field and checkboxes accept touch input; the context
  menu carries the actions that do not fit.
- The inspector is optional on narrow screens; its actions are also in the
  context menu.
- For long operations keep the app in the foreground; the log window shows
  progress.

## If you want a true mobile client

Open an issue with the platform you need. A realistic first step is a phone-sized
web front-end for the *sync* features (Matrix works well on mobile), while file
operations stay on the Linux machine. Full filesystem control from a phone is a
security product of its own and needs remote-authentication design before any
code is written.

# Winnux Start Menu: a classic Start menu for Linux

A **Start menu** in the spirit of Open-Shell / Classic Shell on Windows, for Debian-based desktops (Ubuntu, Kubuntu, Linux Mint, Debian, Pop!_OS, Xubuntu …). It has three **styles**, four **skins**, an editable item list and per-input **controls**. The default is the Windows 7 layout drawn in the flat Windows 10 look.

```
 Windows 7 style                                    Classic            Classic with two columns
 +--------------------------------+----------------+ +--+------------+ +--+-------------+------------+
 | pinned programs                |   (picture)    | |  | pinned     | |  | pinned      | Your name  |
 | ------------------------------ |  Your name     | |B | ---------- | |B | recent      | Documents >|
 | frequently used programs   [>] |  Documents     | |A | Programs  >| |A | ----------- | Pictures   |
 |   … or the All Programs tree   |  Pictures      | |N | Documents >| |N | Programs   >| Computer  >|
 |   … or search results          |  Music  …      | |N | Settings  >| |N |             | Control P >|
 | ------------------------------ |  Computer      | |E | Help       | |E |             | Run...     |
 |  > All Programs                |  Control Panel | |R | Run...     | |R |             | ---------- |
 | [Search programs and files  Q] | [Shut down][>] | |  | Shut Down >| |  | [Search   ] | Shut Down >|
 +--------------------------------+----------------+ +--+------------+ +--+-------------+------------+
```

## Styles, skins and the Start button

| | |
|---|---|
| **Styles** | *Windows 7* (two columns, Jump Lists, expanding All Programs), *Classic* (one column of cascading menus with a vertical banner, like Windows 2000) and *Classic with two columns*. Shift+click or another input can open a different style from the usual one. |
| **Skins** | *Windows 10* (flat, dark or light, your accent colour), *Windows Aero* (tinted glass, white program list, glossy highlight; options: tint, rounded corners, darker glass), *Classic* (Windows 2000 grey bevels and navy highlight, or flat XP classic, or your accent colour) and *Metro* (solid accent colour). The Windows 7 style and the Classic styles each have their own skin. Opacity, font size and icon sizes are adjustable. |
| **Cascading submenus** | Programs, Documents, Settings, Favorites (your file manager bookmarks), Computer, Control Panel, folders, Shut Down and your own submenus cascade to the side. Resting the pointer opens them after a delay you choose, and moving on to another item switches straight to its submenu. Arrow keys, Enter, Escape and first-letter keys work as in Windows menus. In the Windows 7 style, every item "Displayed as a menu" cascades the same way, and All Programs can cascade too, Windows XP style. |
| **Start button** | Winnux logo, an *Aero orb*, a *Classic* logo with the text "Start" (or your own text), *Metro*, or a picture of your own. Right-click it for Start Menu Settings. |

## What it does

| Windows 7 Start menu | Winnux Start Menu |
|---|---|
| Pinned programs at the top | ✔ right-click → *Pin to Start Menu*, drag to reorder, drag from All Programs onto the list (hover *Back* while dragging). Files and folders can be pinned too |
| Drag and drop | ✔ drag programs, files, folders and Jump List items out of the menu and any submenu: to the desktop, a folder, another program. Programs and files are copied; folders become a link. Nothing is ever moved out of the menu. Drop programs (`.desktop` files), files or folders on the pinned list to pin them, or on the VictoriOS taskbar's Start button: resting there while dragging opens the menu |
| Frequently used programs | ✔ ranked by use (a launch counts half as much a week later); *Remove from this list*; useful programs pre-filled on first run |
| Jump Lists (recent documents per program) | ✔ the arrow on a program, or rest on it: recent files that program opened (from the desktop's shared recently-used list), *Pin to this list*, *Remove from this list* |
| All Programs | ✔ the desktop's own menu folders, expanding inline; Winnux Setup *Start Menu folders* appear as real folders on every desktop, GNOME included |
| Highlight newly installed programs | ✔ new programs, their folders and *All Programs* are tinted until first used |
| Search programs and files | ✔ as you type: Programs, Control Panel (settings), Files (recent + your home folder); a command such as `gedit` or `~/Documents` runs or opens on Enter |
| Right-hand column | ✔ your name, Documents, Pictures, Music, Videos, Downloads, Recent Items, Games, Computer, Network, Control Panel, Devices and Printers, Default Programs, Help and Support, Run… each *Display as a link / as a menu / Don't display* |
| Picture changes to the hovered item's icon | ✔ |
| Shut down button + arrow | ✔ Switch user, Log off, Lock, Restart, Sleep, Hibernate (only what the machine supports); the button's own action is configurable |
| Run… | ✔ history, Browse…, opens programs, folders, documents and URLs |
| Typing anywhere searches; arrows, Enter, Esc, menu key | ✔ Right opens a Jump List / folder / submenu, Left goes back |
| Context menu | ✔ Windows 10's Start menu entries and Winnux Explorer's for the same file. Programs: Open, Open file location, Pin to taskbar (Plasma, or GNOME's dash), Pin to Start Menu, Remove from this list, Send to, Cut, Copy, Delete (hides the shortcut; the program stays), Rename (for you), Uninstall (Programs and Features), Properties. Files and folders: Open, Open file location, Open with, Pin to Start Menu or to a Jump List, Send to (Compressed folder, Desktop, Mail recipient, Documents, removable drives), Cut, Copy, Delete (Recycle Bin), Rename, Properties. With Winnux Explorer installed, the entries other programs add (7-Zip, VLC, KDE service menus, Windows programs in Wine) appear as in Explorer, Shift+right-click for the extended ones, and Properties and *Choose another app* open Explorer's own |
| Customize Start Menu | ✔ **Start Menu Settings** → *Customize Start Menu*: every item of every style can be a link, a menu or hidden, renamed, given another icon, reordered. Add separators, column breaks and **custom items**: a command, a program (`org.gnome.Calculator.desktop`), a file, a folder (shown as a menu, it lists its contents) or a web address, and **custom submenus** holding items of their own. |

## Controls

What each input opens: the menu in its usual style, a particular style, the menu straight into All Programs, the desktop's own menu, or nothing.

| Input | Default | Where it comes from |
|---|---|---|
| Left click | the Start menu | GNOME / Cinnamon Start button, or a launcher for `winnux-startmenu --toggle --input click` |
| Shift + click | the desktop's own menu | GNOME / Cinnamon Start button |
| Middle click | nothing | GNOME / Cinnamon Start button |
| Windows key | the Start menu | GNOME extension, Cinnamon applet, KDE Meta key, XFCE shortcut |
| Shift + Windows key | the desktop's own menu | Cinnamon applet, XFCE shortcut (not available on GNOME or KDE) |
| Resting the pointer on the Start button | nothing | GNOME / Cinnamon Start button (after the submenu delay) |
| Hot corner | nothing | GNOME: the top-left corner (GNOME's own hot corner is switched off while this is in use). Cinnamon: set a hot corner to run `winnux-startmenu --toggle --input hot_corner` |

"The desktop's own menu" opens GNOME's Activities overview, Cinnamon's window overview, Plasma's launcher or XFCE's Whisker / Applications menu.

## Start Menu Settings

Basic pages first: Start Menu Style, Basic Settings, Skin, Customize Start Menu, Search and Reset. **Show all settings** adds Controls, Menu Look, Behaviour, and Sounds and Animation. Other options:

- **Search Settings**: type in the box to find any setting by name.
- **Backup**: save all settings to a file, load them back on another computer, or reset everything.
- **Menu animation**: fade or slide, at a chosen speed.
- **Menu sounds**: played from the desktop's sound theme, through `canberra-gtk-play`.
- **Search the internet**: an optional search result that searches the web with the search address of your choice.
- **Search box modes**: *normal* (typing searches), *Tab to select* (letters pick menu items, Tab moves into the search box) or *hidden*.
- **Recent programs order**: most frequently used first, or most recently used first.

`winnux-startmenu-settings --page items` opens a page directly. The page names are style, basic, skin, items, controls, look, behaviour, search, sounds and reset.

## The Start button and the Windows key

| Desktop | Start button | Windows (Super) key |
|---|---|---|
| GNOME (Ubuntu) 40–50 | Bundled Shell extension: button at the left of the top bar | Taken over by the extension; set back to the Activities overview in Settings |
| Cinnamon (Mint) | Bundled applet, put in the place of the Menu applet | Owned by the applet |
| KDE Plasma (Kubuntu) | Keep Kickoff on the panel, or add a launcher for *Start Menu* | Meta opens this menu (`kwinrc` ModifierOnlyShortcuts) |
| XFCE (Xubuntu) | Add a launcher for `winnux-startmenu --toggle` | `Super_L` keyboard shortcut |
| MATE, LXQt, others | Add a launcher | Add a shortcut for `winnux-startmenu --toggle` |

This is set up once per user at login, and every change is recorded in `~/.config/winnux-startmenu/integration.json`. If you undo something by hand, it stays undone. Switching the Windows key back to the desktop in Start Menu Settings, running `winnux-startmenu --revert`, or **removing the package** puts the desktop's own menu and key back for every user.

## Install

Download **`WinnuxStartMenu-Setup-<version>.deb`** from the Releases page and double-click it. The [Winnux Setup](../winnux-setup) wizard asks for the install location (default `/Program Files/Winnux/Winnux Start Menu`), the menu style, the colour, whether the Windows key opens the menu, and Jump Lists. These are the defaults for everyone; each person can change them in Start Menu Settings. **Log out and back in afterwards**: GNOME only loads the new extension at login.

- **Silent / scripted:** `sudo env WINNUX_SETUP_SILENT=1 WINNUX_SETUP_OPTIONS="style=classic theme=light super=yes jumplists=yes" apt install ./WinnuxStartMenu-Setup-<version>.deb`
- **Terminal one-liner:** `curl -fsSL https://<your-gitea>/<owner>/winnux-startmenu/releases/download/<tag>/install.sh | sudo sh`
- **Later:** *Programs and Features* → Change, Repair or Uninstall.

## Command line

```
winnux-startmenu [--toggle]                 open or close the menu (what the Windows key does)
winnux-startmenu --toggle --input NAME      the same for an input: click, shift_click, middle_click,
                                            super or shift_super (Controls decides what it opens)
winnux-startmenu --show --style STYLE       open a style: win7, classic or classic2
winnux-startmenu --show --anchor JSON       open (never close) the menu at a Start button
winnux-startmenu --pin FILE...              pin programs (.desktop files), files or folders
winnux-startmenu --run                      the Run… dialog
winnux-startmenu --settings                 Start Menu Settings
winnux-startmenu --integrate                (re)do the Start button / Windows key setup for this desktop
winnux-startmenu --revert                   give them back to the desktop
```

The menu runs as one hidden process per session (started at login), so it opens instantly. The Start button and key talk to it over D-Bus at `org.winnux.StartMenu`, `/org/winnux/StartMenu`. Its members:

- `Activate(s anchor, s input) → s` returns `shown`, `hidden`, `nothing`, `desktop` (the caller should open the desktop's menu) or `desktop-done`.
- Further methods: `Toggle`, `ToggleAt(s anchor)`, `Show`, `ShowAt(s anchor)` (opens, never closes), `ShowStyle(s style)`, `Hide`, `Pin(as uris)`, `RunDialog`, `Reload`.
- Every call gets an answer. If something goes wrong inside the menu, the error is logged with its traceback, the menu closes, and the next call works as usual. The same goes for an error in any click, key or timer handler, and a damaged `state.json` only loses what it can't hold.
- The signal `VisibilityChanged(b)` and the property `Visible`.

Settings: `~/.config/winnux-startmenu/settings.json` over the all-users `/etc/winnux-startmenu/defaults.json`. In between, the Plasma global theme can ask for settings with an `X-VictoriOS-StartMenu` object in its `metadata.json` (VictoriOS's Victorious 95 and 98 ask for the Classic style and skin): settings nobody changed follow the theme, and change when it does. Pins, usage and Run history: `~/.local/share/winnux-startmenu/state.json`.

## Wayland

A program can only place itself next to a Start button on Wayland through *layer-shell*. On KDE Plasma and wlroots compositors (Sway, Hyprland, labwc …) the menu uses it when `gir1.2-gtklayershell-0.1` is installed. GNOME has no layer-shell, so there the menu runs through XWayland. That's automatic, and the extension hands it the keyboard focus.

## Building

```sh
./build-deb.sh                                     # dist/winnux-startmenu_<v>_all.deb (plain package)
python3 ../winnux-setup/winnux-setup-build --deb dist/winnux-startmenu_*_all.deb \
    --manifest setup/winnux-setup.json --license LICENSE --out dist   # dist/WinnuxStartMenu-Setup-<v>.deb
```

On Windows, use Docker: `docker run --rm -v "$PWD/..:/w" -w /w/winnux-startmenu ubuntu:24.04 sh -c '...'`.

Tests (as root, in a throwaway container):

- `tests/ci-test.sh` covers the plain package. It checks the desktop files, the extension builds, settings validation, frequent-program ranking, the program catalog and search, Winnux Setup folders, the Run box, the all-users defaults, the KDE/Cinnamon/XFCE key setup and its revert (with faked desktop tools), and that removal gives every user their desktop back.
- `tests/setup-test.sh` covers the setup package: Program Files, Change, Repair and Uninstall.
- `tests/ci-test.sh` also checks styles, skins, controls and item validation, migration of 1.0 settings, Backup round trips, custom item parsing, and that every skin's CSS parses in GTK without errors.
- `tests/screenshot-test.sh <deb> [dark|light]` opens the menu on a virtual X display, drives it with `xdotool` and saves screenshots to `build/shots/`: main view, search, file search, All Programs, an expanded folder, a Jump List, the power menu, the context menu, a *Display as a menu* submenu, the Run box and Start Menu Settings.
- `tests/modes-test.sh <deb>` runs the menu service in-process on a virtual display and exercises every operation mode, with about 870 checks:
  - every style in every skin, skin option and colour
  - every menu item in every display mode in each style, with its submenus opened two levels deep
  - custom items of every kind
  - every input with every action, from each style
  - search box modes, recent-program orders, animations, sort orders, power button actions and every screen edge
- `tests/dnd-test.sh <deb>` does real drags with `xdotool`, with about 40 checks:
  - out of the menu (a pinned program, a right-hand folder, a program in a Classic submenu) into another program's window, checking what it receives and how (copy or link)
  - a file from another program onto the pinned list (pinned, and not moved), and reordering the pinned list
  - recovering from errors: a damaged `state.json`, context menus that must not keep the menu open, an error in a handler, a failing D-Bus call, a hover that outlives its submenu, and file names that aren't UTF-8
- `tests/context-test.sh <deb>` runs every right-click menu in-process, with about 50 checks: the entries for a program, a file, a missing file, a Jump List file, a folder and a right-hand place, and each one done (taskbar and Start pins, Cut and Copy as file managers paste them, Send to, Delete and Rename with their boxes, Properties, Uninstall, Open with). Stand-ins record how Winnux Explorer, Plasma's scripting and the Control Panel are called, and Explorer's entries are shown as they come and run through it
- `tests/styles-test.sh <deb>` takes screenshots like the screenshot test, into `build/shots/styles/`. It covers:
  - both Classic styles with nested cascades, by mouse and keyboard, and their search
  - the Windows 7 style in every skin, and the cascading All Programs
  - Controls routing (middle click → nothing, Shift+click → Classic)
  - the new Start Menu Settings pages and the settings search

The Gitea workflow in `.gitea/workflows/build.yml` builds both packages and runs both tests on every push. Pushing a `v*` tag also publishes a release. It works like `vic-uac`'s (VictoriOS User Account Control, formerly `winnux-uac`): the same `RELEASE_TOKEN` secret and `WINNUX_SETUP_REPO` / `WINNUX_SETUP_REF` variables.

## Status

Built and tested in clean Ubuntu 24.04 containers:

- all five test scripts pass
- every style, skin and submenu in the lists above was opened and driven on a virtual X display, and checked by eye

**Not yet tested on a real desktop session.** That includes:
- the GNOME extension and the Cinnamon applet running inside their shells, including the new Start button looks and the Shift/middle-click controls
- the real KDE/XFCE shortcut tools, and opening the desktop's own menu from Controls
- power actions against a real session manager
- Aero's translucent glass and rounded corners, which need a compositor (the test display has none)
- cascading submenus on Wayland with layer-shell (KDE, wlroots)
- HiDPI or fractional scaling, where the button position may be off under XWayland

Try it in a VM first.

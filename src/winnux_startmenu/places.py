"""The right-hand column: your folders, Computer, Control Panel, Run... and where each one
goes on this particular desktop."""

import os
import pwd
import re
import shlex
import shutil
import subprocess

import gi

gi.require_version("Gdk", "3.0")
from gi.repository import Gio, GLib  # noqa: E402

DE = os.environ.get("XDG_CURRENT_DESKTOP", "").upper()


def _de(*names):
    return any(n in DE for n in names)


def user_display_name():
    try:
        pw = pwd.getpwuid(os.getuid())
        name = pw.pw_gecos.split(",")[0].strip()
        return name or pw.pw_name
    except KeyError:
        return GLib.get_user_name()


def user_picture():
    home = os.path.expanduser("~")
    user = GLib.get_user_name()
    for p in (os.path.join(home, ".face"), os.path.join(home, ".face.icon"),
              "/var/lib/AccountsService/icons/" + user):
        if os.path.isfile(p) and os.access(p, os.R_OK):
            return p
    return None


def _special(kind, fallback):
    p = GLib.get_user_special_dir(kind)
    if p and os.path.isdir(p) and os.path.realpath(p) != os.path.realpath(os.path.expanduser("~")):
        return p
    p = os.path.expanduser("~/" + fallback)
    return p if os.path.isdir(p) else None


def folder_for(place):
    if place == "user":
        return os.path.expanduser("~")
    table = {
        "documents": (GLib.UserDirectory.DIRECTORY_DOCUMENTS, "Documents"),
        "pictures": (GLib.UserDirectory.DIRECTORY_PICTURES, "Pictures"),
        "music": (GLib.UserDirectory.DIRECTORY_MUSIC, "Music"),
        "videos": (GLib.UserDirectory.DIRECTORY_VIDEOS, "Videos"),
        "downloads": (GLib.UserDirectory.DIRECTORY_DOWNLOAD, "Downloads"),
    }
    if place in table:
        return _special(*table[place])
    return None


def _first(*cmds):
    """First command line whose program exists."""
    for c in cmds:
        if c and shutil.which(c[0]):
            return c
    return None


# The VictoriOS Control Panel (Windows 7 style, for KDE Plasma), when it is installed.
VICTORIOS_CONTROL = "victorios-control"


def control_panel_cmd():
    if _de("CINNAMON"):
        c = _first(["cinnamon-settings"])
    elif _de("KDE"):
        c = _first([VICTORIOS_CONTROL], ["systemsettings"], ["systemsettings5"])
    elif _de("XFCE"):
        c = _first(["xfce4-settings-manager"])
    elif _de("MATE"):
        c = _first(["mate-control-center"])
    elif _de("LXQT"):
        c = _first(["lxqt-config"])
    elif _de("BUDGIE"):
        c = _first(["budgie-control-center"], ["gnome-control-center"])
    else:
        c = None
    return c or _first(["gnome-control-center"], ["cinnamon-settings"], ["systemsettings"],
                       ["xfce4-settings-manager"], ["mate-control-center"], ["lxqt-config"])


def devices_cmd():
    if _de("KDE"):
        c = _first([VICTORIOS_CONTROL, "devices"], ["kcmshell6", "kcm_printer_manager"],
                   ["kcmshell5", "kcm_printer_manager"])
        if c:
            return c
    if _de("GNOME", "UNITY", "BUDGIE") and shutil.which("gnome-control-center"):
        return ["gnome-control-center", "printers"]
    if _de("CINNAMON") and shutil.which("cinnamon-settings"):
        return _first(["system-config-printer"]) or ["cinnamon-settings", "printers"]
    return _first(["system-config-printer"], ["gnome-control-center", "printers"])


def default_programs_cmd():
    if _de("CINNAMON"):
        c = _first(["cinnamon-settings", "default"])
    elif _de("KDE"):
        c = _first([VICTORIOS_CONTROL, "--applet", "defaults"], ["kcmshell6", "kcm_componentchooser"],
                   ["kcmshell5", "componentchooser"])
    elif _de("XFCE"):
        c = _first(["xfce4-mime-settings"])
    elif _de("MATE"):
        c = _first(["mate-default-applications-properties"])
    else:
        c = None
    return c or _first(["gnome-control-center", "default-apps"])


def help_cmd():
    if _de("KDE"):
        c = _first(["khelpcenter"])
        if c:
            return c
    return _first(["yelp"], ["khelpcenter"])


def computer_uri():
    if _de("KDE"):
        return "file:///"
    if "computer" in (Gio.Vfs.get_default().get_supported_uri_schemes() or []):
        return "computer:///"
    return "file:///"


def network_uri():
    if _de("KDE"):
        return "remote:/"
    if "network" in (Gio.Vfs.get_default().get_supported_uri_schemes() or []):
        return "network:///"
    return None


def file_manager():
    return Gio.AppInfo.get_default_for_type("inode/directory", False)


def open_uri(uri, timestamp=0):
    """Open a folder or file the desktop's way."""
    from gi.repository import Gdk
    display = Gdk.Display.get_default()
    ctx = display.get_app_launch_context() if display else None
    if ctx and timestamp:
        ctx.set_timestamp(timestamp)
    scheme = GLib.uri_parse_scheme(uri) or "file"
    try:
        if scheme in ("computer", "network", "remote", "trash", "recent"):
            fm = file_manager()
            if fm:
                return fm.launch_uris([uri], ctx)
        Gio.AppInfo.launch_default_for_uri(uri, ctx)
        return True
    except GLib.Error as e:
        print("winnux-startmenu: cannot open %s: %s" % (uri, e.message))
        fm = file_manager()
        if fm and scheme in ("computer", "network"):
            try:
                return fm.launch_uris(["file:///"], ctx)
            except GLib.Error:
                pass
        return False


def show_in_folder(path):
    """Open the folder that contains `path` with the file selected (FileManager1)."""
    uri = Gio.File.new_for_path(path).get_uri()
    try:
        bus = Gio.bus_get_sync(Gio.BusType.SESSION, None)
        bus.call_sync("org.freedesktop.FileManager1", "/org/freedesktop/FileManager1",
                      "org.freedesktop.FileManager1", "ShowItems",
                      GLib.Variant("(ass)", ([uri], "")), None, Gio.DBusCallFlags.NONE, 3000, None)
        return True
    except GLib.Error:
        return open_uri(Gio.File.new_for_path(os.path.dirname(path)).get_uri())


def spawn(argv):
    try:
        subprocess.Popen(argv, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                         stderr=subprocess.DEVNULL, start_new_session=True,
                         cwd=os.path.expanduser("~"))
        return True
    except OSError as e:
        print("winnux-startmenu: cannot run %s: %s" % (argv[0], e))
        return False


class Place:
    """One menu entry with a target: a URI (folder, file, web page), an argv list, a
    program (.desktop id) or a special key the menu handles itself."""

    def __init__(self, key, label, icon, uri=None, argv=None, special=None, folder=None,
                 app_id=None, item=None, tip=None):
        self.key, self.label, self.icon = key, label, icon
        self.uri, self.argv, self.special, self.folder = uri, argv, special, folder
        self.app_id, self.item, self.tip = app_id, item or {}, tip

    @property
    def available(self):
        return bool(self.uri or self.argv or self.special or self.app_id or self.children)

    @property
    def children(self):
        return self.item.get("children", [])


FOLDER_LABELS = {"documents": ("Documents", "folder-documents"), "pictures": ("Pictures", "folder-pictures"),
                 "music": ("Music", "folder-music"), "videos": ("Videos", "folder-videos"),
                 "downloads": ("Downloads", "folder-download")}
_URI = re.compile(r"^[a-zA-Z][a-zA-Z0-9+.-]*:")


def builtin_label(key):
    """The name an item has in the menu (and in Start Menu Settings)."""
    names = {
        "user": user_display_name(), "recent": "Recent Items", "games": "Games",
        "computer": "Computer", "network": "Network", "control_panel": "Control Panel",
        "devices": "Devices and Printers", "default_programs": "Default Programs",
        "help": "Help and Support", "run": "Run...", "pinned": "Pinned programs",
        "recent_programs": "Recent programs", "programs": "Programs", "favorites": "Favorites",
        "settings": "Settings", "logoff": "Log Off %s..." % user_display_name(),
        "shutdown": "Shut Down...", "start_settings": "Start Menu Settings",
    }
    if key in names:
        return names[key]
    return FOLDER_LABELS.get(key, (key,))[0]


def place_for(key):
    """The built-in item `key` on this desktop, or None if this computer has no such thing."""
    if key == "user":
        home = folder_for("user")
        return Place(key, user_display_name(), "user-home", uri=Gio.File.new_for_path(home).get_uri(),
                     folder=home)
    if key in FOLDER_LABELS:
        path = folder_for(key)
        if path:
            return Place(key, FOLDER_LABELS[key][0], FOLDER_LABELS[key][1],
                         uri=Gio.File.new_for_path(path).get_uri(), folder=path)
        return None
    if key == "recent":
        return Place(key, "Recent Items", "document-open-recent", uri="recent:///", special="recent")
    if key == "games":
        return Place(key, "Games", "applications-games", special="games")
    if key == "computer":
        return Place(key, "Computer", "computer", uri=computer_uri(), folder="/")
    if key == "network":
        uri = network_uri()
        return Place(key, "Network", "network-workgroup", uri=uri) if uri else None
    if key == "control_panel":
        cmd = control_panel_cmd()
        return Place(key, "Control Panel", "preferences-system", argv=cmd, special="settings") if cmd else None
    if key == "devices":
        cmd = devices_cmd()
        return Place(key, "Devices and Printers", "printer", argv=cmd) if cmd else None
    if key == "default_programs":
        cmd = default_programs_cmd()
        return Place(key, "Default Programs", "preferences-desktop-default-applications", argv=cmd) if cmd else None
    if key == "help":
        cmd = help_cmd()
        return Place(key, "Help and Support", "help-browser", argv=cmd) if cmd else None
    if key == "run":
        return Place(key, "Run...", "system-run", special="run")
    icons = {
        "pinned": "starred", "recent_programs": "document-open-recent",
        "programs": ["applications-other", "folder"], "favorites": ["user-bookmarks", "bookmark-new", "folder"],
        "settings": "preferences-system", "logoff": "system-log-out", "shutdown": "system-shutdown",
        "start_settings": "winnux-start",
    }
    if key in icons:
        return Place(key, builtin_label(key), icons[key], special=key)
    return None


def custom_place(item):
    """A custom item: its command can be a program with arguments, a .desktop id, a
    folder or file, or a URL."""
    cmd = (item.get("command") or "").strip()
    p = Place("custom", item.get("label") or "New item", item.get("icon") or None, item=item)
    if not cmd:
        p.icon = p.icon or ("folder" if p.children else "application-x-executable")
        return p
    path = os.path.expanduser(cmd)
    if cmd.endswith(".desktop") and "/" not in cmd and " " not in cmd:
        p.app_id = cmd
    elif _URI.match(cmd) and not os.path.isabs(cmd):
        p.uri = cmd
        p.icon = p.icon or ("web-browser" if cmd.startswith(("http:", "https:")) else "text-x-generic")
    elif os.path.isabs(path) and os.path.isdir(path):
        p.uri, p.folder = Gio.File.new_for_path(path).get_uri(), path
        p.icon = p.icon or "folder"
    elif os.path.isabs(path) and os.path.isfile(path) and not os.access(path, os.X_OK):
        p.uri = Gio.File.new_for_path(path).get_uri()
        p.icon = p.icon or "text-x-generic"
    else:
        try:
            argv = shlex.split(cmd)
        except ValueError:
            argv = [cmd]
        p.argv = [os.path.expanduser(a) if a.startswith("~") else a for a in argv]
        p.icon = p.icon or "application-x-executable"
    return p


def build_items(items):
    """[(Place, mode)] for a list of menu items, leaving out hidden ones and those this
    computer doesn't have. Separators and column breaks come through as Places with
    key "separator" / "column_break"."""
    out = []
    for it in items:
        mode = it.get("mode", "link")
        if mode == "hidden":
            continue
        key = it.get("id")
        if key in ("separator", "column_break"):
            out.append((Place(key, "", None), mode))
            continue
        p = custom_place(it) if key == "custom" else place_for(key)
        if p is None or not p.available:
            continue
        if key != "custom":
            p.item = it
            if it.get("label"):
                p.label = it["label"]
            if it.get("icon"):
                p.icon = it["icon"]
        p.tip = it.get("tip") or None
        out.append((p, mode))
    # No separators at the ends or next to each other or a column break.
    tidy = []
    for p, mode in out:
        if p.key == "separator" and (not tidy or tidy[-1][0].key in ("separator", "column_break")):
            continue
        if p.key == "column_break" and tidy and tidy[-1][0].key == "separator":
            tidy.pop()
        tidy.append((p, mode))
    while tidy and tidy[-1][0].key == "separator":
        tidy.pop()
    return tidy


def build(settings):
    """The Windows 7 style's right-hand column."""
    return build_items(settings["win7_items"])


def bookmarks():
    """GTK file manager bookmarks (Files, Nemo, Caja, Thunar ...): Favorites."""
    out = []
    for path in (os.path.join(GLib.get_user_config_dir(), "gtk-3.0", "bookmarks"),
                 os.path.expanduser("~/.gtk-bookmarks")):
        try:
            with open(path, encoding="utf-8") as f:
                lines = f.read().splitlines()
        except OSError:
            continue
        for line in lines:
            if not line.strip():
                continue
            uri, _, name = line.partition(" ")
            if not name:
                name = Gio.File.new_for_uri(uri).get_basename() or uri
                name = GLib.uri_unescape_string(name, None) or name
            out.append((uri, name))
        if out:
            break
    return out


def run_place(p, timestamp=0):
    """Open a Place that has a direct target. Returns False if it has none."""
    if p.app_id:
        try:
            info = Gio.DesktopAppInfo.new(p.app_id)
        except TypeError:
            info = None
        if info is None:
            return False
        from gi.repository import Gdk
        display = Gdk.Display.get_default()
        ctx = display.get_app_launch_context() if display else None
        if ctx and timestamp:
            ctx.set_timestamp(timestamp)
        try:
            return info.launch([], ctx)
        except GLib.Error:
            return False
    if p.argv:
        return spawn(p.argv)
    if p.uri:
        return open_uri(p.uri, timestamp)
    return False


def list_folder(path, limit=300):
    """(dirs, files) of a folder for "Display as a menu", hidden files left out."""
    dirs, files = [], []
    try:
        with os.scandir(path) as it:
            for e in it:
                if e.name.startswith("."):
                    continue
                try:
                    (dirs if e.is_dir() else files).append(e.path)
                except OSError:
                    continue
                if len(dirs) + len(files) >= limit:
                    break
    except OSError:
        pass
    key = lambda p: os.path.basename(p).lower()  # noqa: E731
    return sorted(dirs, key=key), sorted(files, key=key)

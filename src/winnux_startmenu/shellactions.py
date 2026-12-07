"""What the right-click menu of a program, file or folder in the Start menu does: Windows 10's
Start menu entries (Pin to Start, Pin to taskbar, Open file location, Uninstall) and what
Winnux Explorer's right-click menu has for the same file (Open with, the entries other programs
add, Send to, Cut, Copy, Delete, Rename, Properties). Explorer itself answers for the entries
other programs add, its Properties sheet and its Open with dialog
(winnuxexplorer --shell-menu / --shell-menu-run / --properties / --open-with)."""

import configparser
import json
import os
import shutil
import threading
import zipfile

from gi.repository import Gio, GLib

from . import places

EXPLORER = "winnuxexplorer"


def explorer():
    return shutil.which(EXPLORER)


# ------------------------------------------------------------------ the menu's entries

class Entry:
    """One line of the menu: a command (`action`), a submenu (`children`), a separator, or
    the place where the entries other programs add go (`slot`)."""
    __slots__ = ("label", "action", "children", "icon", "sep", "bold", "slot")

    def __init__(self, label="", action=None, children=None, icon=None, sep=False, bold=False, slot=False):
        self.label, self.action, self.children = label, action, children
        self.icon, self.sep, self.bold, self.slot = icon, sep, bold, slot

    def __repr__(self):
        return "---" if self.sep else ("<slot>" if self.slot else self.label)


def sep():
    return Entry(sep=True)


def tidy(entries):
    """No separator first, last or twice in a row (a slot counts as nothing)."""
    out = []
    for e in entries:
        if e.sep and (not out or out[-1].sep or all(x.slot for x in out)):
            continue
        out.append(e)
    while out and out[-1].sep:
        out.pop()
    return out


def labels(entries):
    """The labels, submenus as "Label >" (for tests and debugging)."""
    return [repr(e) + (" >" if e.children is not None else "") for e in entries]


def find(entries, *path):
    """The entry under the labels `path` (into submenus), or None."""
    for i, name in enumerate(path):
        e = next((x for x in entries if not x.sep and not x.slot and x.label == name), None)
        if e is None or i == len(path) - 1:
            return e
        entries = e.children or []
    return None


# ------------------------------------------------------------------ Explorer's own entries

def shell_items(paths, extended, on_update):
    """Runs `winnuxexplorer --shell-menu`: `on_update(items)` gets the entries other programs
    add (Explorer's JSON) each time another source answers. Returns a function that stops it
    (when the menu closes), or None without Explorer."""
    exe = explorer()
    if not exe or not paths:
        return None
    argv = [exe, "--shell-menu"] + (["--extended"] if extended else []) + list(paths)
    try:
        proc = Gio.Subprocess.new(argv, Gio.SubprocessFlags.STDOUT_PIPE | Gio.SubprocessFlags.STDERR_SILENCE)
    except GLib.Error as e:
        print("winnux-startmenu: %s: %s" % (EXPLORER, e.message))
        return None
    stream = Gio.DataInputStream.new(proc.get_stdout_pipe())
    cancel = Gio.Cancellable()

    def got(src, res):
        try:
            line, _len = src.read_line_finish_utf8(res)
        except GLib.Error:
            return
        if line is None:
            return
        try:
            items = json.loads(line)
        except ValueError:
            items = None
        if isinstance(items, list) and not cancel.is_cancelled():
            on_update(items)
        src.read_line_async(GLib.PRIORITY_DEFAULT, cancel, got)

    stream.read_line_async(GLib.PRIORITY_DEFAULT, cancel, got)

    def stop():
        cancel.cancel()
        proc.force_exit()
    return stop


def run_shell_item(titles, paths, extended):
    exe = explorer()
    if exe:
        places.spawn([exe, "--shell-menu-run", json.dumps(list(titles))]
                     + (["--extended"] if extended else []) + list(paths))


def can_show_properties():
    return bool(explorer()) or _activatable("org.freedesktop.FileManager1")


def show_properties(paths):
    """Explorer's Properties sheet (or the file manager's, through FileManager1)."""
    exe = explorer()
    if exe:
        return places.spawn([exe, "--properties"] + list(paths))
    try:
        bus = Gio.bus_get_sync(Gio.BusType.SESSION, None)
        bus.call_sync("org.freedesktop.FileManager1", "/org/freedesktop/FileManager1",
                      "org.freedesktop.FileManager1", "ShowItemProperties",
                      GLib.Variant("(ass)", ([Gio.File.new_for_path(p).get_uri() for p in paths], "")),
                      None, Gio.DBusCallFlags.NONE, 3000, None)
        return True
    except GLib.Error as e:
        print("winnux-startmenu: properties: %s" % e.message)
        return False


def choose_app(path):
    """Explorer's Open with dialog ("Choose another app")."""
    exe = explorer()
    return bool(exe) and places.spawn([exe, "--open-with", path])


_ACTIVATABLE = {}


def _activatable(name):
    if name not in _ACTIVATABLE:
        try:
            bus = Gio.bus_get_sync(Gio.BusType.SESSION, None)
            res = bus.call_sync("org.freedesktop.DBus", "/org/freedesktop/DBus", "org.freedesktop.DBus",
                                "ListActivatableNames", None, GLib.VariantType("(as)"),
                                Gio.DBusCallFlags.NONE, 1000, None)
            owned = bus.call_sync("org.freedesktop.DBus", "/org/freedesktop/DBus", "org.freedesktop.DBus",
                                  "NameHasOwner", GLib.Variant("(s)", (name,)), GLib.VariantType("(b)"),
                                  Gio.DBusCallFlags.NONE, 1000, None)
            _ACTIVATABLE[name] = name in res.unpack()[0] or owned.unpack()[0]
        except GLib.Error:
            _ACTIVATABLE[name] = False
    return _ACTIVATABLE[name]


# ------------------------------------------------------------------ Open with

def open_with_apps(path):
    """The programs for the file's type, its default first (as Explorer's "Open with")."""
    ctype = _content_type(path)
    if not ctype:
        return []
    default = Gio.AppInfo.get_default_for_type(ctype, False)
    found = Gio.AppInfo.get_all_for_type(ctype) or []
    if default is not None:
        found = [default] + [a for a in found if a.get_id() != default.get_id()]
    seen, out = set(), []
    for a in found:
        if a.get_id() not in seen and a.should_show():
            seen.add(a.get_id())
            out.append(a)
    return out


def _content_type(path):
    try:
        info = Gio.File.new_for_path(path).query_info("standard::content-type", Gio.FileQueryInfoFlags.NONE, None)
        return info.get_content_type()
    except GLib.Error:
        return None


# ------------------------------------------------------------------ Send to

def _unique(folder, name):
    stem, ext = os.path.splitext(name)
    path, i = os.path.join(folder, name), 2
    while os.path.lexists(path):
        path = os.path.join(folder, "%s (%d)%s" % (stem, i, ext))
        i += 1
    return path


def desktop_dir():
    return GLib.get_user_special_dir(GLib.UserDirectory.DIRECTORY_DESKTOP) or os.path.expanduser("~/Desktop")


def documents_dir():
    return places.folder_for("documents")


def removable_drives():
    """(name, mount folder) of mounted removable drives, as Explorer's Send to lists them."""
    out = []
    for m in Gio.VolumeMonitor.get().get_mounts():
        root = m.get_root().get_path()
        drive = m.get_drive()
        if root and (m.can_eject() or (drive is not None and drive.is_removable())):
            out.append((m.get_name(), root))
    return out


def app_shortcut(desktop_file, folder):
    """A program's shortcut: its .desktop file, marked trusted so the desktop runs it."""
    os.makedirs(folder, exist_ok=True)
    dst = _unique(folder, os.path.basename(desktop_file))
    shutil.copyfile(desktop_file, dst)
    os.chmod(dst, 0o755)
    try:
        Gio.File.new_for_path(dst).set_attribute_string("metadata::trusted", "true", Gio.FileQueryInfoFlags.NONE, None)
    except GLib.Error:
        pass
    return dst


def file_shortcut(path, folder):
    """A file or folder's shortcut, as Explorer makes them: "name - link.ext", a symlink."""
    os.makedirs(folder, exist_ok=True)
    name = os.path.basename(path.rstrip("/"))
    stem, ext = (name, "") if os.path.isdir(path) else os.path.splitext(name)
    dst = os.path.join(folder, "%s - link%s" % (stem, ext))
    i = 2
    while os.path.lexists(dst):
        dst = os.path.join(folder, "%s - link (%d)%s" % (stem, i, ext))
        i += 1
    os.symlink(path, dst)
    return dst


def copy_into(paths, folder):
    out = []
    for p in paths:
        dst = _unique(folder, os.path.basename(p.rstrip("/")))
        if os.path.isdir(p) and not os.path.islink(p):
            shutil.copytree(p, dst, symlinks=True)
        else:
            shutil.copy2(p, dst)
        out.append(dst)
    return out


def zip_paths(paths):
    """Send to > Compressed (zipped) folder: "name.zip" beside the first item, or on the
    desktop where that folder can't be written (as Windows offers)."""
    first = paths[0].rstrip("/")
    folder = os.path.dirname(first)
    if not os.access(folder, os.W_OK):
        folder = desktop_dir()
        os.makedirs(folder, exist_ok=True)
    stem = os.path.basename(first) if os.path.isdir(first) else os.path.splitext(os.path.basename(first))[0]
    dst = _unique(folder, stem + ".zip")
    with zipfile.ZipFile(dst, "w", zipfile.ZIP_DEFLATED) as z:
        for p in paths:
            p = p.rstrip("/")
            base = os.path.dirname(p)
            if os.path.isdir(p):
                for d, _dirs, files in os.walk(p):
                    z.write(d, os.path.relpath(d, base))
                    for f in files:
                        z.write(os.path.join(d, f), os.path.relpath(os.path.join(d, f), base))
            else:
                z.write(p, os.path.basename(p))
    return dst


def in_background(fn, *args):
    """File copies and zips run off the menu's thread; a failure is printed."""
    def run():
        try:
            fn(*args)
        except (OSError, shutil.Error, zipfile.BadZipFile) as e:
            print("winnux-startmenu: %s" % e)
    t = threading.Thread(target=run, daemon=True)
    t.start()
    return t


def mail(paths):
    if shutil.which("xdg-email"):
        argv = ["xdg-email"]
        for p in paths:
            argv += ["--attach", p]
        return places.spawn(argv)
    return False


# ------------------------------------------------------------------ Delete and Rename

USER_APPS = os.path.join(GLib.get_user_data_dir(), "applications")


def _user_copy(app):
    """The program's .desktop file in the user's own folder (copied there first unless it is
    the user's own already), which then overrides the system's."""
    src = app.info.get_filename()
    dst = os.path.join(USER_APPS, app.id)
    if src and os.path.realpath(src) != os.path.realpath(dst):
        os.makedirs(USER_APPS, exist_ok=True)
        shutil.copyfile(src, dst)
    return dst


def is_users_own(app):
    src = app.info.get_filename() or ""
    return os.path.realpath(os.path.dirname(src)) == os.path.realpath(USER_APPS)


def _edit_entry(path, changes, drop_localized=()):
    """Sets keys of [Desktop Entry], keeping the rest of the file as it is."""
    with open(path, encoding="utf-8") as f:
        lines = f.read().splitlines()
    out, in_main, done = [], False, set()
    for line in lines:
        s = line.strip()
        if s.startswith("["):
            if in_main:
                out += ["%s=%s" % (k, v) for k, v in changes.items() if k not in done]
                done.update(changes)
            in_main = s == "[Desktop Entry]"
            out.append(line)
            continue
        if in_main and "=" in s:
            key = s.split("=", 1)[0].strip()
            if key in changes:
                if key not in done:
                    out.append("%s=%s" % (key, changes[key]))
                    done.add(key)
                continue
            if any(key.startswith(k + "[") for k in drop_localized):
                continue
        out.append(line)
    if in_main:
        out += ["%s=%s" % (k, v) for k, v in changes.items() if k not in done]
    with open(path, "w", encoding="utf-8") as f:
        f.write("\n".join(out) + "\n")


def delete_app(app):
    """Delete, for a program: its shortcut goes, the program stays (as deleting a Start menu
    shortcut on Windows). The user's own shortcut goes to the Recycle Bin; a system one is
    hidden from menus for this user (NoDisplay), and still opens its files."""
    if is_users_own(app):
        return trash(app.info.get_filename())
    _edit_entry(_user_copy(app), {"NoDisplay": "true"})
    return True


def rename_app(app, name):
    """Rename, for a program: its name in menus, for this user."""
    name = " ".join(name.split())
    if not name:
        return False
    _edit_entry(_user_copy(app), {"Name": name}, drop_localized=("Name",))
    return True


def trash(path):
    try:
        Gio.File.new_for_path(path).trash(None)
        return True
    except GLib.Error as e:
        print("winnux-startmenu: delete: %s" % e.message)
        return False


def rename_file(path, name):
    """The new path, or None."""
    name = name.strip()
    if not name or "/" in name or name in (".", ".."):
        return None
    try:
        f = Gio.File.new_for_path(path).set_display_name(name, None)
        return f.get_path()
    except GLib.Error as e:
        print("winnux-startmenu: rename: %s" % e.message)
        return None


# ------------------------------------------------------------------ Uninstall

def uninstall_argv():
    """Programs and Features (Windows 10's Uninstall opens it for desktop programs)."""
    for argv in (["victorios-control", "--applet", "programs"], ["winnux-programs-and-features"],
                 ["plasma-discover", "--mode", "Installed"], ["gnome-software", "--mode", "installed"]):
        if shutil.which(argv[0]):
            return argv
    return None


# ------------------------------------------------------------------ Pin to taskbar

TASKBARS = ("org.victorios.taskbar", "org.kde.plasma.taskmanager", "org.kde.plasma.icontasks")
KDE_DEFAULT_LAUNCHERS = ["preferred://filemanager", "preferred://browser", "applications:org.kde.discover.desktop"]


class Taskbar:
    """Pinned programs of Plasma's taskbar (each task manager widget's `launchers`, through
    Plasma's scripting, which the running widgets follow) or of GNOME's dash (favorite-apps)."""

    def __init__(self):
        self._gnome = None
        desktop = os.environ.get("XDG_CURRENT_DESKTOP", "")
        if "GNOME" in desktop.split(":"):
            src = Gio.SettingsSchemaSource.get_default()
            if src is not None and src.lookup("org.gnome.shell", True) is not None:
                self._gnome = Gio.Settings.new("org.gnome.shell")

    def _script(self, js):
        bus = Gio.bus_get_sync(Gio.BusType.SESSION, None)
        res = bus.call_sync("org.kde.plasmashell", "/PlasmaShell", "org.kde.PlasmaShell", "evaluateScript",
                            GLib.Variant("(s)", (js,)), GLib.VariantType("(s)"), Gio.DBusCallFlags.NO_AUTO_START,
                            2000, None)
        return res.unpack()[0]

    _READ = ("var out = []; panels().forEach(function (p) { p.widgets().forEach(function (w) {"
             " if (%s.indexOf(w.type) >= 0) { w.currentConfigGroup = ['General'];"
             # (the default's type is what the value is read as: a list, with a mark for
             # "never saved", when the widget's own default applies)
             " var l = w.readConfig('launchers', ['\\u0001unset']);"
             " if (typeof l == 'string') l = l ? l.split(',') : [];"
             " else l = Array.prototype.slice.call(l);"
             " if (l.length == 1 && l[0] == '\\u0001unset') l = null;"
             " out.push(l); } }); }); print(JSON.stringify(out));")

    def _plasma_lists(self):
        """Each taskbar's launchers (a never-saved list is the widget's default), or None."""
        try:
            out = self._script(self._READ % json.dumps(list(TASKBARS)))
        except GLib.Error:
            return None
        try:
            lists = json.loads(out.strip().splitlines()[-1]) if out.strip() else []
        except ValueError:
            return None
        if not lists:
            return None
        return [l if l is not None else list(KDE_DEFAULT_LAUNCHERS) for l in lists]

    @staticmethod
    def _launcher_id(url):
        if url.startswith("applications:"):
            return url[len("applications:"):]
        if url.startswith("file://"):
            return os.path.basename(Gio.File.new_for_uri(url).get_path() or "")
        if url.startswith("preferred://"):
            kind = url[len("preferred://"):]
            info = (Gio.AppInfo.get_default_for_uri_scheme("https") if kind == "browser"
                    else Gio.AppInfo.get_default_for_type("inode/directory", False) if kind == "filemanager"
                    else None)
            return info.get_id() if info else None
        return None

    def pinned(self, app_id):
        """Whether the program is pinned; None when there's no taskbar to pin it to."""
        if self._gnome is not None:
            return app_id in self._gnome.get_strv("favorite-apps")
        lists = self._plasma_lists()
        if lists is None:
            return None
        return any(self._launcher_id(u) == app_id for l in lists for u in l)

    def set_pinned(self, app_id, pin):
        if self._gnome is not None:
            favs = [a for a in self._gnome.get_strv("favorite-apps") if a != app_id]
            self._gnome.set_strv("favorite-apps", favs + [app_id] if pin else favs)
            return True
        lists = self._plasma_lists()
        if lists is None:
            return False
        # Each taskbar gets its own list back, changed.
        new = []
        for l in lists:
            kept = [u for u in l if self._launcher_id(u) != app_id]
            new.append(kept + ["applications:" + app_id] if pin else kept)
        js = ("var lists = %s; var i = 0; panels().forEach(function (p) { p.widgets().forEach(function (w) {"
              " if (%s.indexOf(w.type) >= 0) { w.currentConfigGroup = ['General'];"
              " w.writeConfig('launchers', lists[i++]); } }); });") % (json.dumps(new), json.dumps(list(TASKBARS)))
        try:
            self._script(js)
            return True
        except GLib.Error as e:
            print("winnux-startmenu: pin to taskbar: %s" % e.message)
            return False


# ------------------------------------------------------------------ desktop files

def desktop_name(path):
    """The Name= of a .desktop file (for tests and the rename box)."""
    cp = configparser.RawConfigParser(strict=False, interpolation=None)
    cp.optionxform = str
    try:
        cp.read(path, encoding="utf-8")
        return cp.get("Desktop Entry", "Name", fallback=None)
    except (configparser.Error, OSError):
        return None


# ------------------------------------------------------------------ Cut and Copy

class FileClipboard:
    """Cut and Copy: files on the clipboard the way Winnux Explorer, Dolphin and GNOME's Files
    paste them (x-special/gnome-copied-files, text/uri-list, application/x-kde-cutselection),
    and as text, their paths. The menu's process keeps them while it runs."""
    TARGETS = ("x-special/gnome-copied-files", "text/uri-list", "application/x-kde-cutselection",
               "UTF8_STRING", "text/plain;charset=utf-8", "text/plain")

    def __init__(self):
        from gi.repository import Gdk, Gtk
        self._Gdk, self._Gtk = Gdk, Gtk
        self._w = Gtk.Invisible()
        self._w.realize()
        self._clip = Gdk.Atom.intern("CLIPBOARD", False)
        for i, t in enumerate(self.TARGETS):
            Gtk.selection_add_target(self._w, self._clip, Gdk.Atom.intern(t, False), i)
        self._w.connect("selection-get", self._get)
        self.paths, self.cut = [], False

    def put(self, paths, cut, time=0):
        self.paths, self.cut = list(paths), cut
        return self._Gtk.selection_owner_set(self._w, self._clip, time or self._Gdk.CURRENT_TIME)

    def payload(self, target):
        uris = [Gio.File.new_for_path(p).get_uri() for p in self.paths]
        if target == "x-special/gnome-copied-files":
            return "\n".join(["cut" if self.cut else "copy"] + uris)
        if target == "text/uri-list":
            return "".join(u + "\r\n" for u in uris)
        if target == "application/x-kde-cutselection":
            return "1" if self.cut else "0"
        return "\n".join(self.paths)

    def _get(self, _w, data, info, _time):
        target = self.TARGETS[info] if 0 <= info < len(self.TARGETS) else "text/plain"
        data.set(data.get_target(), 8, self.payload(target).encode("utf-8", "surrogateescape"))

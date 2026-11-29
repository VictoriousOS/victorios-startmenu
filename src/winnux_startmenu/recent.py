"""Jump Lists, Recent Items and file search.

Jump Lists use the desktop's shared recently-used list (~/.local/share/recently-used.xbel,
written by GTK, Qt/KDE and LibreOffice programs): each entry records which programs opened
it, so "recent documents of this program" works the way it does on Windows 7.
"""

import os
import threading
import time
import urllib.parse

from gi.repository import Gio, GLib

import gi
gi.require_version("Gtk", "3.0")
from gi.repository import Gtk  # noqa: E402


class RecentItem:
    __slots__ = ("uri", "name", "gicon", "stamp", "apps")

    def __init__(self, uri, name, gicon, stamp, apps):
        self.uri, self.name, self.gicon, self.stamp, self.apps = uri, name, gicon, stamp, apps


def _display_name(uri):
    if uri.startswith("file://"):
        return os.path.basename(urllib.parse.unquote(uri[7:].rstrip("/"))) or uri
    return urllib.parse.unquote(uri.rstrip("/").rsplit("/", 1)[-1]) or uri


def _exists(uri):
    if uri.startswith("file://"):
        return os.path.exists(urllib.parse.unquote(uri[7:]))
    return True


class Recent:
    def __init__(self):
        self.manager = Gtk.RecentManager.get_default()

    def items(self, limit=200):
        out = []
        try:
            infos = self.manager.get_items()
        except Exception:
            return out
        for info in infos:
            uri = info.get_uri()
            if not uri or not _exists(uri):
                continue
            apps = []
            for name in info.get_applications() or []:
                try:
                    ok, exe, _count, _stamp = info.get_application_info(name)
                except (TypeError, ValueError):
                    ok, exe = False, ""
                apps.append((name.lower(), (exe or "").split(" ")[0].strip("'\"").lower()))
            stamp = info.get_modified()
            stamp = stamp.to_unix() if hasattr(stamp, "to_unix") else int(stamp or 0)
            out.append(RecentItem(uri, info.get_display_name() or _display_name(uri),
                                  info.get_gicon(), stamp, apps))
        out.sort(key=lambda r: -r.stamp)
        return out[:limit]

    @staticmethod
    def matches(app, item):
        """Did `app` open this item? Recorded names are program names (gedit, LibreOffice,
        org.gnome.TextEditor ...) or command lines, so try every way of naming the app."""
        names = {app.stem.lower(), app.stem.lower().rsplit(".", 1)[-1], app.exe, app.wmclass,
                 app.name.lower()}
        names.discard("")
        for name, exe in item.apps:
            if name in names or os.path.basename(exe) in names:
                return True
            if app.exe and (name.startswith(app.exe) or os.path.basename(exe) == app.exe):
                return True
        return False

    def for_app(self, app, limit, hidden=()):
        out = []
        for it in self.items():
            if it.uri in hidden:
                continue
            if self.matches(app, it):
                out.append(it)
                if len(out) >= limit:
                    break
        return out

    def remove(self, uri):
        try:
            self.manager.remove_item(uri)
        except GLib.Error:
            pass


# ------------------------------------------------------------------- file search

SKIP_DIRS = {"node_modules", "__pycache__", "venv", ".git", "snap", "site-packages", "build", "dist"}


class FileIndex:
    """A small in-memory index of file names under the user's folders, built in a thread.
    Good enough for 'Search programs and files' without a desktop search engine."""

    MAX_FILES = 60000
    MAX_DEPTH = 6
    TTL = 300

    def __init__(self):
        self.paths = []
        self.built = 0.0
        self.building = False
        self.lock = threading.Lock()
        self.waiters = []

    def roots(self):
        return [os.path.expanduser("~")]

    def ensure(self, callback=None):
        """Start a (re)build if the index is stale; `callback` runs on the main loop when
        a build finishes."""
        with self.lock:
            fresh = bool(self.paths) and time.time() - self.built < self.TTL
            if fresh and not self.building:
                if callback:
                    GLib.idle_add(callback)
                return
            if callback:
                self.waiters.append(callback)
            if self.building:
                return
            self.building = True
        threading.Thread(target=self._build, daemon=True).start()

    def _build(self):
        paths = []
        for root in self.roots():
            base_depth = root.rstrip("/").count("/")
            for dirpath, dirnames, filenames in os.walk(root, onerror=None):
                depth = dirpath.count("/") - base_depth
                dirnames[:] = [d for d in dirnames
                               if not d.startswith(".") and d not in SKIP_DIRS and depth < self.MAX_DEPTH]
                for d in dirnames:
                    paths.append(os.path.join(dirpath, d) + "/")
                for f in filenames:
                    if not f.startswith(".") and not f.endswith("~"):
                        paths.append(os.path.join(dirpath, f))
                if len(paths) > self.MAX_FILES:
                    break
        with self.lock:
            self.paths = paths
            self.built = time.time()
            self.building = False
            waiters, self.waiters = self.waiters, []
        for w in waiters:
            GLib.idle_add(w)

    def search(self, query, limit=8):
        words = query.lower().split()
        if not words:
            return []
        hits = []
        with self.lock:
            paths = self.paths
        for p in paths:
            name = os.path.basename(p.rstrip("/")).lower()
            if all(w in name for w in words):
                rank = 0 if name.startswith(words[0]) else 1
                hits.append((rank, len(name), p))
                if len(hits) > 400:
                    break
        hits.sort()
        return [h[2] for h in hits[:limit]]


def gicon_for_path(path):
    try:
        info = Gio.File.new_for_path(path.rstrip("/")).query_info(
            "standard::icon", Gio.FileQueryInfoFlags.NONE, None)
        return info.get_icon()
    except GLib.Error:
        return Gio.ThemedIcon.new("folder" if path.endswith("/") else "text-x-generic")

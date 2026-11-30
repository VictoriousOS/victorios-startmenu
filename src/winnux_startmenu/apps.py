"""Installed programs: the flat index (for pinning, recent and search) and the All Programs
tree.

The tree comes from the desktop's own XDG menu (applications.menu, through libgnome-menu)
when that is available, so it shows the same folders as the desktop's menu, including the
Start Menu folders that Winnux Setup creates. Without it (GNOME doesn't ship one) programs
are sorted into Windows-style folders by category, and Winnux Setup folders are still
honoured through their X-Winnux-Folder-* category.
"""

import os
import shutil

import gi

gi.require_version("Gio", "2.0")
gi.require_version("Gdk", "3.0")
from gi.repository import Gio, GLib  # noqa: E402

try:
    gi.require_version("GMenu", "3.0")
    from gi.repository import GMenu  # noqa: E402
except (ValueError, ImportError):
    GMenu = None

# Fallback folders, by freedesktop main category (first match wins).
CATEGORY_FOLDERS = (
    ("Utility", "Accessories", "applications-accessories"),
    ("Development", "Programming", "applications-development"),
    ("Education", "Education", "applications-science"),
    ("Game", "Games", "applications-games"),
    ("Graphics", "Graphics", "applications-graphics"),
    ("Network", "Internet", "applications-internet"),
    ("Office", "Office", "applications-office"),
    ("Science", "Science", "applications-science"),
    ("AudioVideo", "Sound & Video", "applications-multimedia"),
    ("Audio", "Sound & Video", "applications-multimedia"),
    ("Video", "Sound & Video", "applications-multimedia"),
    ("Settings", "Preferences", "preferences-desktop"),
    ("System", "System Tools", "applications-system"),
)
WINNUX_DIRS = ("/usr/local/share/desktop-directories", "/usr/share/desktop-directories")

# First-run "recent programs", so a new menu isn't empty (first installed one of each wins).
SEED = (
    ("io.github.tcgm.WinnuxExplorer", "org.gnome.Nautilus", "nemo", "org.kde.dolphin", "caja", "thunar", "pcmanfm-qt", "pcmanfm"),
    ("org.gnome.Terminal", "org.gnome.Console", "org.kde.konsole", "xfce4-terminal",
     "mate-terminal", "gnome-terminal", "qterminal", "lxterminal", "xterm"),
    ("org.gnome.TextEditor", "org.gnome.gedit", "gedit", "org.xfce.mousepad", "xed",
     "org.kde.kate", "org.kde.kwrite", "pluma", "featherpad"),
    ("org.gnome.Calculator", "gnome-calculator", "org.kde.kcalc", "mate-calc", "galculator",
     "org.xfce.galculator"),
    ("org.gnome.Settings", "gnome-control-center", "cinnamon-settings", "systemsettings",
     "kdesystemsettings", "xfce-settings-manager", "matecc", "lxqt-config"),
    ("org.gnome.Software", "snap-store_snap-store", "io.snapcraft.Store", "mintinstall",
     "org.kde.discover", "gnome-software"),
    ("org.gnome.SystemMonitor", "gnome-system-monitor", "org.kde.plasma-systemmonitor",
     "xfce4-taskmanager", "mate-system-monitor", "lxqt-taskmanager"),
    ("org.gnome.Screenshot", "org.kde.spectacle", "xfce4-screenshooter", "mate-screenshot"),
)


class App:
    __slots__ = ("id", "info", "name", "icon", "comment", "keywords", "is_setting", "exe",
                 "wmclass", "categories")

    def __init__(self, info):
        self.info = info
        self.id = info.get_id()
        self.name = info.get_display_name() or info.get_name() or self.id
        self.icon = info.get_icon()
        self.comment = info.get_description() or info.get_generic_name() or ""
        cats = (info.get_categories() or "").split(";")
        self.categories = [c for c in cats if c]
        self.is_setting = ("Settings" in self.categories or "X-GNOME-Settings-Panel" in self.categories
                           or "X-KDE-settings" in "".join(self.categories)
                           or bool(info.get_string("X-GNOME-Settings-Panel")))
        words = [self.name, info.get_generic_name() or "", self.comment,
                 info.get_executable() or "", self.id.rsplit(".desktop", 1)[0]]
        words += list(info.get_keywords() or [])
        self.keywords = " ".join(words).lower()
        self.exe = os.path.basename(info.get_executable() or "").lower()
        self.wmclass = (info.get_startup_wm_class() or "").lower()

    @property
    def stem(self):
        return self.id[:-8] if self.id.endswith(".desktop") else self.id


class Folder:
    __slots__ = ("key", "name", "icon", "children", "has_new")

    def __init__(self, key, name, icon):
        self.key, self.name, self.icon = key, name, icon
        self.children = []      # Folder and App objects, in display order
        self.has_new = False


class Catalog:
    """All programs. Rebuilt when .desktop files change (on_changed callback)."""

    def __init__(self, on_changed=None):
        self.on_changed = on_changed
        self.apps = {}
        self.root = Folder("", "All Programs", "folder")
        self._tree = None
        self._monitor = Gio.AppInfoMonitor.get()
        self._monitor.connect("changed", self._changed)
        self._pending = None
        self.reload()

    def _changed(self, *_):
        # Package installs touch many files at once: rebuild once things settle.
        if self._pending:
            GLib.source_remove(self._pending)
        self._pending = GLib.timeout_add(800, self._rebuild_now)

    def _rebuild_now(self):
        self._pending = None
        self.reload()
        if self.on_changed:
            self.on_changed()
        return False

    def reload(self):
        apps = {}
        for info in Gio.AppInfo.get_all():
            if isinstance(info, Gio.DesktopAppInfo) and info.should_show() and info.get_id():
                try:
                    apps[info.get_id()] = App(info)
                except Exception:  # a broken .desktop file must not break the menu
                    continue
        self.apps = apps
        self.root = self._tree_from_gmenu() or self._tree_from_categories()

    def get(self, app_id):
        app = self.apps.get(app_id)
        if app is None and app_id and not app_id.endswith(".desktop"):
            app = self.apps.get(app_id + ".desktop")
        return app

    def resolve(self, candidates):
        for c in candidates:
            a = self.get(c)
            if a:
                return a
        return None

    def seed_ids(self):
        out = []
        for group in SEED:
            a = self.resolve(group)
            if a:
                out.append(a.id)
        return out

    def default_pins(self):
        """Windows 7 pinned the web browser and e-mail program out of the box."""
        pins = []
        for kind in ("x-scheme-handler/https", "x-scheme-handler/mailto"):
            info = Gio.AppInfo.get_default_for_type(kind, False)
            if info and info.get_id() and self.get(info.get_id()):
                pins.append(self.get(info.get_id()).id)
        return pins

    def mark_new(self, new_ids):
        def walk(folder):
            folder.has_new = False
            for c in folder.children:
                if isinstance(c, Folder):
                    if walk(c):
                        folder.has_new = True
                elif c.id in new_ids:
                    folder.has_new = True
            return folder.has_new
        walk(self.root)

    # ------------------------------------------------------------------- the tree

    def _menu_file(self):
        prefix = os.environ.get("XDG_MENU_PREFIX", "")
        names = [prefix + "applications.menu"] if prefix else []
        desktop = os.environ.get("XDG_CURRENT_DESKTOP", "").lower()
        for de, p in (("kde", "plasma-"), ("kde", "kf5-"), ("kde", "kf6-"), ("cinnamon", "cinnamon-"),
                      ("mate", "mate-"), ("xfce", "xfce-"), ("lxqt", "lxqt-"), ("lxde", "lxde-"),
                      ("budgie", "gnome-"), ("gnome", "gnome-")):
            if de in desktop:
                names.append(p + "applications.menu")
        names += ["applications.menu", "gnome-applications.menu", "cinnamon-applications.menu",
                  "mate-applications.menu", "xfce-applications.menu"]
        dirs = [GLib.get_user_config_dir()] + list(GLib.get_system_config_dirs())
        for name in names:
            for d in dirs:
                if os.path.isfile(os.path.join(d, "menus", name)):
                    return name
        return None

    def _tree_from_gmenu(self):
        if GMenu is None:
            return None
        name = self._menu_file()
        if not name:
            return None
        try:
            self._tree = GMenu.Tree.new(name, GMenu.TreeFlags.SORT_DISPLAY_NAME)
            if not self._tree.load_sync():
                return None
            root = Folder("", "All Programs", "folder")
            self._walk_gmenu(self._tree.get_root_directory(), root)
        except GLib.Error:
            return None
        if not root.children:
            return None
        self._sort(root)
        return root

    def _walk_gmenu(self, directory, folder):
        it = directory.iter()
        while True:
            t = it.next()
            if t == GMenu.TreeItemType.INVALID:
                break
            if t == GMenu.TreeItemType.DIRECTORY:
                d = it.get_directory()
                sub = Folder("%s/%s" % (folder.key, d.get_menu_id()), d.get_name() or d.get_menu_id(),
                             d.get_icon() or Gio.ThemedIcon.new("folder"))
                self._walk_gmenu(d, sub)
                if sub.children:
                    folder.children.append(sub)
            elif t == GMenu.TreeItemType.ENTRY:
                e = it.get_entry()
                app = self.get(e.get_desktop_file_id())
                if app and not e.get_is_excluded():
                    folder.children.append(app)

    def _tree_from_categories(self):
        root = Folder("", "All Programs", "folder")
        folders = {}
        winnux_names = self._winnux_folder_names()

        def folder(name, icon):
            if name not in folders:
                folders[name] = Folder("/" + name, name, Gio.ThemedIcon.new_with_default_fallbacks(icon))
                root.children.append(folders[name])
            return folders[name]

        for app in self.apps.values():
            target = None
            for c in app.categories:
                if c.startswith("X-Winnux-Folder-"):
                    slug = c[len("X-Winnux-Folder-"):]
                    target = folder(winnux_names.get(slug, slug.replace("-", " ").title()), "folder")
                    break
            if target is None:
                for cat, name, icon in CATEGORY_FOLDERS:
                    if cat in app.categories:
                        target = folder(name, icon)
                        break
            if target is None:
                target = folder("Other", "applications-other")
            target.children.append(app)
        self._sort(root)
        return root

    def _winnux_folder_names(self):
        names = {}
        for d in WINNUX_DIRS:
            try:
                files = os.listdir(d)
            except OSError:
                continue
            for f in files:
                if f.startswith("winnux-") and f.endswith(".directory"):
                    kf = GLib.KeyFile()
                    try:
                        kf.load_from_file(os.path.join(d, f), GLib.KeyFileFlags.NONE)
                        names.setdefault(f[7:-10], kf.get_string("Desktop Entry", "Name"))
                    except GLib.Error:
                        pass
        return names

    def _sort(self, folder):
        # Windows: loose programs first, then folders, each alphabetically.
        apps = sorted((c for c in folder.children if isinstance(c, App)), key=lambda a: a.name.lower())
        subs = sorted((c for c in folder.children if isinstance(c, Folder)), key=lambda f: f.name.lower())
        for s in subs:
            self._sort(s)
        folder.children = apps + subs

    # ------------------------------------------------------------------- search

    def search(self, query, settings_only=False, programs_only=False):
        words = query.lower().split()
        if not words:
            return []
        scored = []
        for app in self.apps.values():
            if settings_only and not app.is_setting:
                continue
            if programs_only and app.is_setting:
                continue
            if not all(w in app.keywords for w in words):
                continue
            name = app.name.lower()
            if name.startswith(query.lower()):
                s = 0
            elif any(part.startswith(words[0]) for part in name.split()):
                s = 1
            elif words[0] in name:
                s = 2
            else:
                s = 3
            scored.append((s, name, app))
        scored.sort(key=lambda t: (t[0], t[1]))
        return [t[2] for t in scored]


def launch(app, uris=None, timestamp=0):
    """Start a program the way the desktop would (startup notification, terminal apps)."""
    from gi.repository import Gdk  # only needed in the GUI process
    display = Gdk.Display.get_default()
    ctx = display.get_app_launch_context() if display else None
    if ctx and timestamp:
        ctx.set_timestamp(timestamp)
    try:
        return app.info.launch_uris(uris or [], ctx)
    except GLib.Error as e:
        print("winnux-startmenu: could not start %s: %s" % (app.id, e.message))
        return False


def executable_path(app):
    exe = app.info.get_executable()
    if not exe:
        return None
    path = exe if os.path.isabs(exe) else shutil.which(exe)
    return os.path.realpath(path) if path else None

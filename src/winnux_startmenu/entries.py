"""What goes into each submenu (cascading menu): built when the submenu opens, so a big
Programs tree or a folder with thousands of files costs nothing until it is needed."""

import os

from gi.repository import Gio

from . import apps as apps_mod
from . import places, session
from .recent import gicon_for_path


class Entry:
    """One submenu row. `sub` is a function returning the entries of its own submenu."""
    __slots__ = ("kind", "obj", "label", "icon", "sub", "tip", "extra", "new", "bold")

    def __init__(self, kind, obj, label, icon=None, sub=None, tip=None, extra=None,
                 new=False, bold=False):
        self.kind, self.obj, self.label, self.icon = kind, obj, label, icon
        self.sub, self.tip, self.extra, self.new, self.bold = sub, tip, extra, new, bold


def SEP():
    return Entry("sep", None, "")


def EMPTY():
    return Entry("empty", None, "(Empty)")


def sorted_children(folder, mode):
    """Programs and folders of an All Programs folder in the chosen order."""
    kids = list(folder.children)
    apps = [c for c in kids if isinstance(c, apps_mod.App)]
    subs = [c for c in kids if isinstance(c, apps_mod.Folder)]
    if mode == "folders_first":
        return subs + apps
    if mode == "mixed":
        return sorted(kids, key=lambda c: c.name.lower())
    return apps + subs


def app_entry(menu, app):
    s = menu.ctl.settings
    return Entry("app", app, app.name, app.icon, tip=app.comment or None,
                 new=s["highlight_new"] and app.id in menu.ctl.state.new_apps)


def programs(menu, folder=None):
    folder = folder or menu.ctl.catalog.root
    if folder is menu.ctl.catalog.root:
        new = menu.ctl.state.new_apps if menu.ctl.settings["highlight_new"] else set()
        menu.ctl.catalog.mark_new(new)
    out = []
    for c in sorted_children(folder, menu.ctl.settings["sort"]):
        if isinstance(c, apps_mod.Folder):
            out.append(Entry("cfolder", c, c.name, c.icon or "folder",
                             sub=lambda f=c: programs(menu, f), new=c.has_new))
        else:
            out.append(app_entry(menu, c))
    return out or [EMPTY()]


def folder(path, limit=300):
    dirs, files = places.list_folder(path, limit)
    out = [Entry("dir", d, os.path.basename(d), "folder", sub=lambda d=d: folder(d)) for d in dirs]
    out += [Entry("file", Gio.File.new_for_path(f).get_uri(), os.path.basename(f), gicon_for_path(f),
                  tip=f) for f in files]
    if not out:
        out.append(EMPTY())
    out += [SEP(), Entry("uri", Gio.File.new_for_path(path).get_uri(), "Open folder", "folder-open")]
    return out


def apps_where(menu, pred):
    lst = sorted((a for a in menu.ctl.catalog.apps.values() if pred(a)), key=lambda a: a.name.lower())
    return [app_entry(menu, a) for a in lst] or [EMPTY()]


def recent_docs(menu, with_documents=False):
    out = []
    if with_documents:
        p = places.place_for("documents")
        if p and p.folder:
            out += [Entry("dir", p.folder, p.label, p.icon, sub=lambda: folder(p.folder)), SEP()]
    items = menu.recent.items(20)
    out += [Entry("file", it.uri, it.name, it.gicon, tip=_tip(it.uri)) for it in items]
    if not items:
        out.append(EMPTY())
    return out


def computer(menu):
    out = [Entry("uri", "file:///", "File System", "drive-harddisk")]
    for m in Gio.VolumeMonitor.get().get_mounts():
        if m.is_shadowed():
            continue
        out.append(Entry("uri", m.get_root().get_uri(), m.get_name(), m.get_icon()))
    uri = places.computer_uri()
    if uri != "file:///":
        out += [SEP(), Entry("uri", uri, "Open Computer", "computer")]
    return out


def favorites(menu):
    marks = places.bookmarks()
    out = []
    for uri, name in marks:
        f = Gio.File.new_for_uri(uri)
        path = f.get_path()
        if path and os.path.isdir(path):
            out.append(Entry("dir", path, name, "folder", sub=lambda p=path: folder(p)))
        else:
            out.append(Entry("uri", uri, name, "folder-remote" if not path else "folder"))
    return out or [EMPTY()]


def settings_menu(menu):
    out = []
    cp = places.place_for("control_panel")
    if cp:
        out.append(Entry("place", cp, cp.label, cp.icon,
                         sub=lambda: apps_where(menu, lambda a: a.is_setting)))
    for key in ("network", "devices", "default_programs"):
        p = places.place_for(key)
        if p:
            out.append(Entry("place", p, p.label, p.icon))
    st = places.place_for("start_settings")
    out += [SEP(), Entry("place", st, st.label, st.icon)]
    return out


def power(menu):
    acts = session.available()
    default = menu.ctl.settings["power_button"]
    out = []
    for group in (("switch_user", "logoff", "lock"), ("sleep", "hibernate", "restart", "shutdown")):
        items = [a for a in group if a in acts]
        if items and out:
            out.append(SEP())
        for a in items:
            out.append(Entry("power", a, session.LABELS[a], POWER_ICONS.get(a), bold=(a == default)))
    return out or [EMPTY()]


POWER_ICONS = {"shutdown": "system-shutdown", "restart": "system-reboot", "logoff": "system-log-out",
               "switch_user": "system-switch-user", "lock": "system-lock-screen",
               "sleep": "weather-clear-night", "hibernate": "drive-harddisk"}


def jump(menu, app):
    """A program's Jump List as a submenu (Classic styles)."""
    st, s = menu.ctl.state, menu.ctl.settings
    pins = st.jump_pins.get(app.id, [])
    out = []
    if pins:
        out.append(Entry("header", None, "Pinned"))
        out += [Entry("jump", app, _short_name(u), _gicon_for_uri(u), tip=_tip(u), extra=(u, True))
                for u in pins]
    items = [it for it in menu.recent.for_app(app, s["jumplist_count"] + len(pins), st.jump_hidden)
             if it.uri not in pins][:s["jumplist_count"]]
    if items:
        out.append(Entry("header", None, "Recent"))
        out += [Entry("jump", app, it.name, it.gicon, tip=_tip(it.uri), extra=(it.uri, False))
                for it in items]
    return out or [EMPTY()]


def frequent(menu):
    cat, st = menu.ctl.catalog, menu.ctl.state
    s = menu.ctl.settings
    ids = st.frequent(cat.apps, s["recent_count"], s["recent_order"]) if s["track_programs"] else []
    return [app_entry(menu, cat.get(a)) for a in ids] or [EMPTY()]


def pinned(menu):
    """Pinned programs, files and folders."""
    out = []
    for key, app in menu.pinned_items():
        if app is not None:
            e = app_entry(menu, app)
        else:
            path = Gio.File.new_for_uri(key).get_path()
            e = Entry("file", key, _short_name(key), _gicon_for_uri(key), tip=path)
        e.extra = "pinned"
        out.append(e)
    return out or [EMPTY()]


def custom_children(menu, item):
    out = []
    for p, mode in places.build_items(item.get("children", [])):
        if p.key == "separator":
            out.append(SEP())
        elif p.key != "column_break":
            out.append(place_entry(menu, p, mode))
    return out or [EMPTY()]


def place_entry(menu, p, mode):
    sub = for_place(menu, p) if mode == "menu" else None
    return Entry("place", p, p.label, p.icon, sub=sub, tip=p.tip)


def for_place(menu, p):
    """The submenu function of a menu item shown "as a menu", or None if it has none."""
    k = p.key
    if k == "custom":
        if p.children:
            return lambda: custom_children(menu, p.item)
        if p.folder:
            return lambda: folder(p.folder)
        return None
    if k == "recent":
        return lambda: recent_docs(menu, with_documents=p.label != "Recent Items")
    if k == "games":
        return lambda: apps_where(menu, lambda a: "Game" in a.categories)
    if k == "control_panel":
        return lambda: apps_where(menu, lambda a: a.is_setting)
    if k == "computer":
        return lambda: computer(menu)
    if k == "programs":
        return lambda: programs(menu)
    if k == "favorites":
        return lambda: favorites(menu)
    if k == "settings":
        return lambda: settings_menu(menu)
    if k == "shutdown":
        return lambda: power(menu)
    if k == "pinned":
        return lambda: pinned(menu)
    if k == "recent_programs":
        return lambda: frequent(menu)
    if p.folder:
        return lambda: folder(p.folder)
    return None


def _short_name(uri):
    from .recent import _display_name
    return _display_name(uri)


def _tip(uri):
    f = Gio.File.new_for_uri(uri)
    return f.get_path() or uri


def _gicon_for_uri(uri):
    f = Gio.File.new_for_uri(uri)
    path = f.get_path()
    if path:
        return gicon_for_path(path + ("/" if os.path.isdir(path) else ""))
    return Gio.ThemedIcon.new("text-x-generic")

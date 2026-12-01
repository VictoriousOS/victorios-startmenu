"""The resident Start menu service (see app.py for the command line)."""

import json
import os
import shutil
import signal
import subprocess
import sys

import gi

gi.require_version("Gtk", "3.0")
from gi.repository import Gio, GLib, Gtk  # noqa: E402

from . import BUS_NAME, DBUS_XML, INTERFACE, OBJECT_PATH, SYSTEM_DEFAULTS  # noqa: E402


class StartMenuApp(Gtk.Application):
    def __init__(self, opts):
        super().__init__(application_id=BUS_NAME, flags=Gio.ApplicationFlags.FLAGS_NONE)
        self.opts = opts
        self.menus = {}          # style -> its window, created when first used
        self.run_dialog = None
        self.settings = None
        self.state = None
        self.catalog = None
        self._dbus_id = 0
        self._monitors = []
        self._reload_timer = None
        self._theme = {}

    # ----------------------------------------------------------------- lifecycle

    def do_startup(self):
        Gtk.Application.do_startup(self)
        from . import apps, config
        self.config = config
        self.settings = config.load()
        self.state = config.State()
        self.catalog = apps.Catalog(on_changed=self._apps_changed)
        if self.state.first_run:
            self.state.seed(self.catalog.seed_ids())
            for a in self.catalog.default_pins():
                if a not in self.state.pinned:
                    self.state.pinned.append(a)
        self.state.update_known(self.catalog.apps)

        self.menu_for(self.settings["style"])
        self.hold()   # stay resident while hidden

        conn = self.get_dbus_connection()
        if conn is not None:
            info = Gio.DBusNodeInfo.new_for_xml(DBUS_XML).interfaces[0]
            try:
                self._dbus_id = conn.register_object(OBJECT_PATH, info, self._on_call,
                                                     self._on_get_property, None)
            except GLib.Error as e:
                print("winnux-startmenu: D-Bus registration failed: %s" % e.message, file=sys.stderr)

        for path in (config.settings_path(), SYSTEM_DEFAULTS):
            try:
                if path != SYSTEM_DEFAULTS:
                    os.makedirs(os.path.dirname(path), exist_ok=True)
                mon = Gio.File.new_for_path(path).monitor_file(Gio.FileMonitorFlags.NONE, None)
                mon.connect("changed", self._settings_file_changed)
                self._monitors.append(mon)
            except (GLib.Error, OSError):
                pass
        # the global theme can ask for a Start menu style (config.theme_defaults): follow a
        # theme change (Plasma writes it to kdeglobals, which changes often for other reasons)
        self._theme = config.theme_defaults()
        try:
            mon = Gio.File.new_for_path(config.kdeglobals_path()).monitor_file(Gio.FileMonitorFlags.NONE, None)
            mon.connect("changed", self._kdeglobals_changed)
            self._monitors.append(mon)
        except GLib.Error:
            pass
        GLib.unix_signal_add(GLib.PRIORITY_DEFAULT, signal.SIGTERM, self._quit)
        GLib.unix_signal_add(GLib.PRIORITY_DEFAULT, signal.SIGINT, self._quit)

    def _quit(self):
        self.quit()
        return False

    def do_activate(self):
        act = self.opts.pop("action", None) if self.opts else None
        if act == "background":
            GLib.timeout_add_seconds(4, self._login_integration)
            return
        anchor = _anchor(self.opts.get("anchor")) if self.opts else None
        if act == "run":
            self.show_run_dialog()
        elif act == "toggle":
            self.activate(anchor, self.opts.get("input") or "super")
        elif act == "show":
            self.show_menu(anchor, self.opts.get("style"))
        elif act is None:
            self.activate(None, "super")

    def _login_integration(self):
        from . import integrate
        try:
            msg = integrate.apply(self.settings)
            if msg:
                print("winnux-startmenu:", msg)
        except Exception as e:  # never let desktop tweaks take the menu down
            print("winnux-startmenu: integration failed: %s" % e, file=sys.stderr)
        return False

    # ----------------------------------------------------------------- D-Bus

    def _on_call(self, conn, sender, path, iface, method, params, invocation):
        if method == "Activate":
            anchor, input_ = params.unpack()
            invocation.return_value(GLib.Variant("(s)", (self.activate(_anchor(anchor), input_),)))
            return
        if method == "Toggle":
            self.activate(None, "super")
        elif method == "ToggleAt":
            self.activate(_anchor(params.unpack()[0]), "click")
        elif method == "Show":
            self.show_menu()
        elif method == "ShowStyle":
            style = params.unpack()[0]
            self.show_menu(None, style if style in self.config.STYLES else None)
        elif method == "Hide":
            self.hide_menu()
        elif method == "RunDialog":
            self.show_run_dialog()
        elif method == "Reload":
            self.state = self.config.State()
            self._reload_settings()
        invocation.return_value(None)

    def _on_get_property(self, conn, sender, path, iface, name):
        if name == "Visible":
            return GLib.Variant("b", self.visible_menu() is not None)
        return None

    def _emit_visible(self, visible):
        conn = self.get_dbus_connection()
        if conn is not None:
            try:
                conn.emit_signal(None, OBJECT_PATH, INTERFACE, "VisibilityChanged",
                                 GLib.Variant("(b)", (visible,)))
            except GLib.Error:
                pass

    # ----------------------------------------------------------------- menu control

    @property
    def menu(self):
        """The open menu, else the one in the chosen style."""
        return self.visible_menu() or self.menu_for(self.settings["style"])

    def menu_for(self, style):
        if style not in self.menus:
            if style == "classic":
                from .classic import ClassicMenu as cls
            elif style == "classic2":
                from .classic import Classic2Menu as cls
            else:
                from .menu import StartMenu as cls
            m = cls(self)
            self.add_window(m)
            m.realize()
            self.menus[style] = m
        return self.menus[style]

    def visible_menu(self):
        for m in self.menus.values():
            if m.get_visible():
                return m
        return None

    def activate(self, anchor=None, input_="click"):
        """What the Start button, the Windows key and `--toggle` do: open or close the
        menu, or whatever Controls in Start Menu Settings says for this input."""
        if self.visible_menu() is not None:
            self.hide_menu()
            return "hidden"
        if any(m.recently_hidden for m in self.menus.values()):
            return "hidden"     # the click on the Start button already closed it
        action = self.settings["controls"].get(input_, "menu")
        if action == "nothing":
            return "nothing"
        if action == "desktop":
            return "desktop-done" if self._desktop_menu() else "desktop"
        if action == "all_programs":
            self.show_menu(anchor, self.settings["style"])
            GLib.idle_add(lambda: self.menu_for(self.settings["style"]).open_all_programs() and False)
        else:
            self.show_menu(anchor, self.settings["style"] if action == "menu" else action)
        return "shown"

    def toggle(self, anchor=None):
        return self.activate(anchor, "super")

    def show_menu(self, anchor=None, style=None):
        if self.run_dialog and self.run_dialog.get_visible():
            self.run_dialog.hide()
        style = style or self.settings["style"]
        for st, m in self.menus.items():
            if st != style and m.get_visible():
                m.conceal()
        self.menu_for(style).popup(anchor)
        self._emit_visible(True)

    def hide_menu(self):
        hid = False
        for m in self.menus.values():
            if m.get_visible():
                m.conceal()
                hid = True
        if hid:
            self._emit_visible(False)

    def _desktop_menu(self):
        """Open the desktop's own menu where we can do that from here. GNOME's overview
        and Cinnamon's are opened by the Start button itself (result "desktop")."""
        from . import integrate, places
        de = integrate.desktop()
        if de == "kde":
            try:
                bus = Gio.bus_get_sync(Gio.BusType.SESSION, None)
                bus.call_sync("org.kde.plasmashell", "/PlasmaShell", "org.kde.PlasmaShell",
                              "activateLauncherMenu", None, None, Gio.DBusCallFlags.NONE, 2000, None)
                return True
            except GLib.Error:
                return False
        if de == "xfce":
            for cmd in ("xfce4-popup-whiskermenu", "xfce4-popup-applicationsmenu"):
                if shutil.which(cmd):
                    return places.spawn([cmd])
        return False

    def dialog_open(self):
        return False

    def show_run_dialog(self, text=None, error=None):
        from .rundialog import RunDialog
        if self.run_dialog is None:
            self.run_dialog = RunDialog(self)
            self.add_window(self.run_dialog)
        if text is not None:
            self.run_dialog.entry.set_text(text)
        self.run_dialog.open()
        if error:
            self.run_dialog.error.set_text(error)
            self.run_dialog.error.show()

    def run_command(self, text):
        from .rundialog import resolve_and_run
        err = resolve_and_run(text, self.catalog, Gtk.get_current_event_time())
        if err:
            self.show_run_dialog(text, err)
        else:
            self.state.add_run_history(text)

    def open_settings(self):
        try:
            subprocess.Popen(["winnux-startmenu-settings"], start_new_session=True)
        except OSError as e:
            print("winnux-startmenu: %s" % e, file=sys.stderr)

    # ----------------------------------------------------------------- changes

    def _apps_changed(self):
        self.state.update_known(self.catalog.apps)
        for m in self.menus.values():
            if not m.get_visible():
                m.rebuild_main()

    def _settings_file_changed(self, *_):
        if self._reload_timer:
            GLib.source_remove(self._reload_timer)
        self._reload_timer = GLib.timeout_add(250, self._reload_settings)

    def _kdeglobals_changed(self, *_):
        theme = self.config.theme_defaults()
        if theme != self._theme:        # only a theme change matters, not every write
            self._theme = theme
            self._settings_file_changed()

    def _reload_settings(self):
        self._reload_timer = None
        old = self.settings
        self.settings = self.config.load()
        for m in self.menus.values():
            if m.get_visible():
                m.conceal()
            m.apply_settings()
        self.menu_for(self.settings["style"])
        if old and (old["super_key"] != self.settings["super_key"]
                    or old["start_button"] != self.settings["start_button"]
                    or old["controls"]["shift_super"] != self.settings["controls"]["shift_super"]):
            from . import integrate
            try:
                integrate.apply(self.settings, force=True)
            except Exception as e:
                print("winnux-startmenu: integration failed: %s" % e, file=sys.stderr)
        return False


def _anchor(text):
    if not text:
        return None
    try:
        a = json.loads(text)
    except ValueError:
        return None
    if not isinstance(a, dict):
        return None
    out = {}
    for k in ("x", "y", "w", "h"):
        v = a.get(k)
        if isinstance(v, (int, float)):
            out[k] = int(v)
    if a.get("edge") in ("top", "bottom", "left", "right"):
        out["edge"] = a["edge"]
    return out if "x" in out and "y" in out else None

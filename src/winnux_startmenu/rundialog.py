"""Run... : "Type the name of a program, folder, document, or Internet resource"."""

import os
import re
import shutil
import subprocess

import gi

gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
from gi.repository import Gdk, Gio, GLib, Gtk  # noqa: E402

from . import theme  # noqa: E402

URI_RE = re.compile(r"^[a-zA-Z][a-zA-Z0-9+.-]*:")


def resolve_and_run(text, catalog=None, timestamp=0):
    """Open `text` the way Windows' Run box does. Returns None or an error message."""
    raw = text.strip()
    if not raw:
        return "Type the name of a program, folder, document, or Internet resource."
    expanded = os.path.expandvars(os.path.expanduser(raw))
    display = Gdk.Display.get_default()
    ctx = display.get_app_launch_context() if display else None
    if ctx and timestamp:
        ctx.set_timestamp(timestamp)

    def open_uri(uri):
        try:
            Gio.AppInfo.launch_default_for_uri(uri, ctx)
            return None
        except GLib.Error as e:
            return e.message

    # A URL (https://..., mailto:, smb://, file://, ...) - but not "C:" style or "cmd:arg".
    if URI_RE.match(raw) and ("://" in raw or raw.split(":", 1)[0].lower() in ("mailto", "tel", "magnet")):
        return open_uri(raw)
    if raw.lower().startswith("www."):
        return open_uri("https://" + raw)
    # A file or folder.
    if os.path.exists(expanded):
        if os.path.isfile(expanded) and os.access(expanded, os.X_OK) and not _is_document(expanded):
            return _spawn([expanded])
        return open_uri(Gio.File.new_for_path(os.path.abspath(expanded)).get_uri())
    # A command line.
    try:
        argv = GLib.shell_parse_argv(expanded)[1]
    except GLib.Error as e:
        return e.message
    if argv and shutil.which(argv[0]):
        return _spawn(argv)
    # A program's name ("calculator", "Text Editor").
    if catalog is not None:
        hits = catalog.search(raw)
        exact = [a for a in hits if a.name.lower() == raw.lower() or a.exe == raw.lower()
                 or a.stem.lower().rsplit(".", 1)[-1] == raw.lower()]
        if exact:
            try:
                exact[0].info.launch([], ctx)
                return None
            except GLib.Error as e:
                return e.message
    return ("Winnux cannot find '%s'. Make sure you typed the name correctly, and then try again."
            % raw)


def _is_document(path):
    ctype, _ = Gio.content_type_guess(path, None)
    return not (Gio.content_type_can_be_executable(ctype) or ctype in ("application/x-executable",
                                                                         "application/x-sharedlib"))


def _spawn(argv):
    try:
        subprocess.Popen(argv, stdin=subprocess.DEVNULL, start_new_session=True,
                         cwd=os.path.expanduser("~"))
        return None
    except OSError as e:
        return str(e)


class RunDialog(Gtk.Window):
    def __init__(self, ctl):
        super().__init__(title="Run")
        self.ctl = ctl
        self.set_icon_name("system-run")
        self.set_resizable(False)
        self.set_position(Gtk.WindowPosition.CENTER)
        self.set_wmclass("winnux-run", "Winnux-run")
        self.get_style_context().add_class("wsm-run")
        provider = Gtk.CssProvider()
        provider.load_from_data(theme.RUN_CSS)
        Gtk.StyleContext.add_provider_for_screen(Gdk.Screen.get_default(), provider,
                                                 Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)

        outer = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        self.add(outer)
        banner = Gtk.Box(spacing=14)
        banner.get_style_context().add_class("banner")
        img = Gtk.Image.new_from_icon_name("system-run", Gtk.IconSize.DIALOG)
        banner.pack_start(img, False, False, 0)
        text = Gtk.Label(label="Type the name of a program, folder, document, or Internet "
                               "resource, and Winnux will open it for you.")
        text.set_line_wrap(True)
        text.set_max_width_chars(46)
        text.set_xalign(0)
        banner.pack_start(text, True, True, 0)
        outer.pack_start(banner, False, False, 0)

        body = Gtk.Box(spacing=10)
        body.get_style_context().add_class("body")
        lbl = Gtk.Label.new_with_mnemonic("_Open:")
        body.pack_start(lbl, False, False, 0)
        self.combo = Gtk.ComboBoxText.new_with_entry()
        self.entry = self.combo.get_child()
        self.entry.set_activates_default(True)
        self.entry.set_width_chars(36)
        lbl.set_mnemonic_widget(self.entry)
        body.pack_start(self.combo, True, True, 0)
        outer.pack_start(body, False, False, 0)

        self.error = Gtk.Label()
        self.error.get_style_context().add_class("error")
        self.error.set_line_wrap(True)
        self.error.set_max_width_chars(56)
        self.error.set_xalign(0)
        self.error.set_margin_start(16)
        self.error.set_margin_end(16)
        self.error.set_no_show_all(True)
        outer.pack_start(self.error, False, False, 0)

        buttons = Gtk.Box(spacing=8)
        buttons.get_style_context().add_class("buttons")
        buttons.set_halign(Gtk.Align.END)
        ok = Gtk.Button(label="OK")
        ok.set_can_default(True)
        ok.connect("clicked", self._ok)
        cancel = Gtk.Button(label="Cancel")
        cancel.connect("clicked", lambda *_: self.close())
        browse = Gtk.Button(label="Browse...")
        browse.connect("clicked", self._browse)
        for b in (ok, cancel, browse):
            buttons.pack_start(b, False, False, 0)
        outer.pack_start(buttons, False, False, 0)
        self.ok = ok
        self.connect("key-press-event", self._key)
        self.connect("delete-event", self._on_delete)

    def open(self):
        self.combo.remove_all()
        for h in self.ctl.state.run_history:
            self.combo.append_text(h)
        if self.ctl.state.run_history and not self.entry.get_text():
            self.entry.set_text(self.ctl.state.run_history[0])
        self.error.hide()
        self.show_all()
        self.ok.grab_default()
        self.entry.grab_focus()
        self.present()

    def _ok(self, *_):
        text = self.entry.get_text()
        err = resolve_and_run(text, self.ctl.catalog, Gtk.get_current_event_time())
        if err:
            self.error.set_text(err)
            self.error.show()
            return
        self.ctl.state.add_run_history(text)
        self.entry.set_text("")
        self.hide()

    def _browse(self, *_):
        dlg = Gtk.FileChooserNative.new("Browse", self, Gtk.FileChooserAction.OPEN, "_Open", "_Cancel")
        dlg.set_current_folder(os.path.expanduser("~"))
        if dlg.run() == Gtk.ResponseType.ACCEPT:
            path = dlg.get_filename()
            if path:
                self.entry.set_text(GLib.shell_quote(path) if " " in path else path)
        dlg.destroy()

    def _key(self, _w, ev):
        if ev.keyval == Gdk.KEY_Escape:
            self.hide()
            return True
        return False

    def _on_delete(self, *_):
        self.hide()
        return True

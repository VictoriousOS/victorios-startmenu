"""Rows and small helpers shared by both menu styles and their submenus."""

import gi

gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
from gi.repository import Gdk, Gio, GLib, Gtk, Pango  # noqa: E402

JUMP_W = 30            # width of the jump-list arrow at the end of a program row


def gicon(icon):
    """A Gio.Icon from an icon, an icon name, a list of names (first found wins) or a path."""
    if icon is None or isinstance(icon, Gio.Icon):
        return icon
    if isinstance(icon, (list, tuple)):
        return Gio.ThemedIcon.new_from_names(list(icon))
    if icon.startswith("/"):
        return Gio.FileIcon.new(Gio.File.new_for_path(icon))
    return Gio.ThemedIcon.new_with_default_fallbacks(icon)


def icon(icon_, size):
    img = Gtk.Image()
    g = gicon(icon_) or Gio.ThemedIcon.new("application-x-executable")
    img.set_from_gicon(g, Gtk.IconSize.MENU)
    img.set_pixel_size(size)
    return img


def text(s):
    """Text GTK can show: a file name that isn't UTF-8 comes from Python with surrogate
    escapes, which GTK refuses; those bytes show as � instead."""
    if not s:
        return ""
    try:
        s.encode("utf-8")
        return s
    except UnicodeEncodeError:
        return s.encode("utf-8", "surrogateescape").decode("utf-8", "replace")


def label(text_, css=None, ellipsize=True):
    lbl = Gtk.Label(label=text(text_))
    lbl.set_xalign(0.0)
    if ellipsize:
        lbl.set_ellipsize(Pango.EllipsizeMode.END)
    for c in (css or "").split():
        lbl.get_style_context().add_class(c)
    return lbl


def css(widget, *classes):
    ctx = widget.get_style_context()
    for c in classes:
        ctx.add_class(c)
    return widget


class Row(Gtk.ListBoxRow):
    """A clickable list entry. kind: app, folder, cfolder, dir, jump, place, command,
    file, uri, power, web. `entry` (submenus) holds what the row stands for."""

    def __init__(self, kind, obj, text_, icon_=None, size=32, jump=False, submenu=False,
                 indent=0, new=False, small=False, bold=False, tooltip=None, extra=None,
                 entry=None):
        super().__init__()
        self.kind, self.obj, self.extra, self.entry = kind, obj, extra, entry
        self.has_jump, self.has_submenu = jump, submenu
        self.indent = indent
        css(self, "item")
        if small:
            css(self, "small")
        if new:
            css(self, "new")
        box = Gtk.Box(spacing=8 if size <= 16 else 10)
        if indent:
            box.set_margin_start(indent)
        if icon_ is not None:
            box.pack_start(icon(icon_, size), False, False, 0)
        self.label = label(text_, "username" if bold else None)
        if bold:
            self.label.set_markup("<b>%s</b>" % GLib.markup_escape_text(text(text_)))
        box.pack_start(self.label, True, True, 0)
        if jump or submenu:
            self.arrow = Gtk.EventBox()
            self.arrow.add_events(Gdk.EventMask.ENTER_NOTIFY_MASK | Gdk.EventMask.LEAVE_NOTIFY_MASK)
            css(self.arrow, "jumpbtn" if jump else "subarrow")
            self.arrow.add(icon("pan-end-symbolic", 12))
            self.arrow.set_size_request(JUMP_W if jump else 16, -1)
            box.pack_end(self.arrow, False, False, 0)
        else:
            self.arrow = None
        if tooltip:
            self.set_tooltip_text(text(tooltip))
        # Hover is tracked with enter/leave on each row: unlike motion events these are
        # always delivered, however fast the pointer jumps between rows and columns.
        self.ev = Gtk.EventBox()
        self.ev.set_visible_window(False)
        self.ev.add_events(Gdk.EventMask.ENTER_NOTIFY_MASK | Gdk.EventMask.LEAVE_NOTIFY_MASK)
        self.ev.add(box)
        self.add(self.ev)


class HeaderRow(Gtk.ListBoxRow):
    def __init__(self, text_):
        super().__init__()
        self.kind = "header"
        self.set_selectable(False)
        self.set_activatable(False)
        css(self, "header")
        self.add(label(text_))


class SepRow(Gtk.ListBoxRow):
    def __init__(self):
        super().__init__()
        self.kind = "sep"
        self.set_selectable(False)
        self.set_activatable(False)
        css(self, "sep")
        self.add(css(Gtk.Box(), "hline"))


def row_at(lb, event):
    """The row a button event happened on. (Its coordinates are those of the window that
    got it: each row's own input window, not the list's, so get_row_at_y alone would
    always find the first rows.)"""
    w = Gtk.get_event_widget(event)
    while w is not None and w is not lb:
        if isinstance(w, Gtk.ListBoxRow) and w.get_parent() is lb:
            return w
        w = w.get_parent()
    return lb.get_row_at_y(int(event.y))


def clear(lb):
    for c in lb.get_children():
        lb.remove(c)
        c.destroy()

"""Cascading submenus (Programs >, Documents >, Settings > ... and "Display as a menu").

They are popup windows of our own rather than GtkMenus: a GtkMenu grabs the pointer, so
resting on another item of the Start menu could not switch to its submenu the way the
classic Start menu does. These never grab anything; the Start menu window keeps the
keyboard focus and passes keys to the innermost open submenu.
"""

import gi

gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
from gi.repository import Gdk, GLib, Gtk  # noqa: E402

from .widgets import HeaderRow, Row, SepRow, css, row_at  # noqa: E402

MIN_W, MAX_W = 180, 420


def widget_rect(widget, origin_of):
    """(x, y, w, h) of `widget` on screen; `origin_of(toplevel)` gives a window's position."""
    top = widget.get_toplevel()
    pos = widget.translate_coordinates(top, 0, 0)
    ox, oy = origin_of(top)
    a = widget.get_allocation()
    x, y = (pos[0], pos[1]) if pos else (0, 0)
    return ox + x, oy + y, a.width, a.height


class Cascade(Gtk.Window):
    def __init__(self, host, entries, from_row, level, anchor=None, prefer_up=False):
        super().__init__(type=Gtk.WindowType.TOPLEVEL if host.layer_shell else Gtk.WindowType.POPUP)
        self.host, self.level, self.from_row = host, level, from_row
        self.anchor = anchor or from_row
        self.prefer_up = prefer_up
        self.pos = (0, 0)
        self.set_type_hint(Gdk.WindowTypeHint.POPUP_MENU)
        self.set_transient_for(host)
        self.set_decorated(False)
        self.set_resizable(False)
        self.set_skip_taskbar_hint(True)
        self.set_skip_pager_hint(True)
        self.set_accept_focus(False)
        for c in host.get_style_context().list_classes():
            css(self, c)
        css(self, "cascade")
        if host.composited:
            self.set_visual(host.get_screen().get_rgba_visual())
            self.set_app_paintable(True)
        if host.layer_shell:
            LS = host.layer_shell
            LS.init_for_window(self)
            LS.set_layer(self, LS.Layer.OVERLAY)
            LS.set_keyboard_mode(self, LS.KeyboardMode.NONE)
            LS.set_namespace(self, "winnux-startmenu-submenu")

        frame = css(Gtk.EventBox(), "wsm-frame", "cascade-frame")
        self.add(frame)
        self.sw = Gtk.ScrolledWindow()
        self.sw.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        self.sw.set_propagate_natural_height(True)
        self.sw.set_propagate_natural_width(True)
        self.sw.set_min_content_width(MIN_W)
        self.sw.set_max_content_width(MAX_W)
        self.sw.set_overlay_scrolling(True)
        frame.add(self.sw)
        self.lb = Gtk.ListBox()
        self.lb.set_selection_mode(Gtk.SelectionMode.SINGLE)
        self.lb.set_activate_on_single_click(True)
        self.lb.connect("row-activated", lambda _lb, row: host.cascade_activate(self, row))
        self.lb.connect("button-press-event", self._button)
        host.drag_source(self.lb)
        self.sw.add(self.lb)
        size = host.ctl.settings["submenu_icons"]
        tips = host.ctl.settings["tooltips"]
        for e in entries:
            if e.kind == "sep":
                row = SepRow()
            elif e.kind == "header":
                row = HeaderRow(e.label)
            else:
                row = Row(e.kind, e.obj, e.label, e.icon, size=size, submenu=bool(e.sub),
                          new=e.new, small=True, bold=e.bold, tooltip=e.tip if tips else None,
                          extra=e.extra, entry=e)
                if e.kind == "empty":
                    row.set_selectable(False)
                    row.set_activatable(False)
                    row.set_sensitive(False)
                else:
                    row.ev.connect("enter-notify-event", self._enter, row)
            self.lb.add(row)
        frame.show_all()

    # ----------------------------------------------------------------- placement

    def place(self, monitor):
        wa = getattr(self.host, "workarea", None) or monitor.get_workarea()
        self.sw.set_max_content_height(max(120, wa.height - 4))
        w, h = self.get_preferred_size()[1].width, self.get_preferred_size()[1].height
        w = max(w, MIN_W)
        h = min(h, wa.height)
        ax, ay, aw, ah = widget_rect(self.anchor, self.host.window_origin)
        x = ax + aw - 1
        if x + w > wa.x + wa.width:
            x = ax - w + 1                   # no room on the right: open to the left
        y = (ay + ah - h) if self.prefer_up else ay - 3
        y = max(wa.y, min(y, wa.y + wa.height - h))
        x = max(wa.x, min(x, wa.x + wa.width - w))
        self.pos = (int(x), int(y))
        if self.host.layer_shell:
            LS = self.host.layer_shell
            geo = monitor.get_geometry()
            LS.set_monitor(self, monitor)
            LS.set_anchor(self, LS.Edge.LEFT, True)
            LS.set_anchor(self, LS.Edge.TOP, True)
            LS.set_margin(self, LS.Edge.LEFT, self.pos[0] - geo.x)
            LS.set_margin(self, LS.Edge.TOP, self.pos[1] - geo.y)
        else:
            self.move(*self.pos)

    # ----------------------------------------------------------------- rows

    def rows(self):
        return [r for r in self.lb.get_children()
                if isinstance(r, Row) and r.get_selectable() and r.get_sensitive()]

    def selected(self):
        return self.lb.get_selected_row()

    def select(self, row):
        if row is not None:
            self.lb.select_row(row)
            GLib.idle_add(self._scroll_to, row)

    def select_first(self):
        rows = self.rows()
        if rows:
            self.select(rows[0])

    def move_selection(self, delta):
        rows = self.rows()
        if not rows:
            return
        cur = self.selected()
        if cur not in rows:
            i = 0 if delta > 0 else len(rows) - 1
        else:
            i = (rows.index(cur) + delta) % len(rows)
        self.select(rows[i])

    def _scroll_to(self, row):
        a = row.get_allocation()
        adj = self.sw.get_vadjustment()
        if a.y < adj.get_value():
            adj.set_value(a.y)
        elif a.y + a.height > adj.get_value() + adj.get_page_size():
            adj.set_value(a.y + a.height - adj.get_page_size())
        return False

    def _enter(self, _w, ev, row):
        self.host.cascade_row_enter(self, row, ev)
        return False

    def _button(self, lb, event):
        row = row_at(lb, event)
        self.host.arm_drag(lb, row)
        if event.type == Gdk.EventType.BUTTON_PRESS and event.button == 3 and isinstance(row, Row):
            lb.select_row(row)
            self.host.cascade_context(self, row, event)
            return True
        return False


class CascadeHost:
    """Mixed into the Start menu window: opens, closes and drives the submenus."""

    def _init_cascades(self):
        self.cascades = []
        self._win_pos = (0, 0)

    def window_origin(self, top):
        if top is self:
            if self.layer_shell:
                return self._win_pos
        elif isinstance(top, Cascade):
            if self.layer_shell:
                return top.pos
        win = top.get_window()
        if win is None:
            return (0, 0)
        _ok, x, y = win.get_origin()
        return (x, y)

    def open_cascade(self, row, entries_fn, level=0, select_first=False, anchor=None, prefer_up=False):
        if entries_fn is None or level > len(self.cascades):
            return None         # (its parent submenu closed meanwhile)
        top = (anchor or row).get_toplevel()
        if top is not self and not (isinstance(top, Cascade) and top in self.cascades):
            return None         # the row was taken away (menu rebuilt, submenu closed)
        if len(self.cascades) > level and self.cascades[level].from_row is row:
            c = self.cascades[level]
            self.close_cascades(level + 1)
            if select_first:
                c.select_first()
            return c
        self.close_cascades(level)
        c = Cascade(self, entries_fn(), row, level, anchor=anchor, prefer_up=prefer_up)
        mon = self._monitor or Gdk.Display.get_default().get_primary_monitor() \
            or Gdk.Display.get_default().get_monitor(0)
        if mon is None:
            c.destroy()
            return None
        c.place(mon)
        self.cascades.append(c)
        css(row, "held")
        c.show()
        if select_first:
            c.select_first()
        self.play_sound("menu-popup")
        return c

    def close_cascades(self, level=0):
        self._cancel_hover()        # a pending "open the submenu" would open it from a closed one
        while len(self.cascades) > level:
            c = self.cascades.pop()
            try:
                c.from_row.get_style_context().remove_class("held")
            except Exception:
                pass
            c.destroy()

    def cascade_row_enter(self, c, row, ev):
        if self._pointer_still(ev):
            return
        self._last_crossing = ev.copy()
        if c.selected() is not row:
            c.lb.select_row(row)
        self._cancel_hover()
        child = self.cascades[c.level + 1] if len(self.cascades) > c.level + 1 else None
        if child is not None and child.from_row is row:
            self.close_cascades(c.level + 2)
            return
        delay = self.ctl.settings["hover_delay"]
        if row.entry is not None and row.entry.sub and self.ctl.settings["hover_open"]:
            self._hover_timer = GLib.timeout_add(max(1, delay), self._hover_fire, self.open_cascade,
                                                 row, row.entry.sub, c.level + 1)
        elif child is not None:
            self._hover_timer = GLib.timeout_add(max(1, delay), self._hover_fire,
                                                 self.close_cascades, c.level + 1)

    def cascade_activate(self, c, row):
        if not isinstance(row, Row) or row.kind in ("empty", "header", "sep"):
            return
        e = row.entry
        if e is not None and e.sub and row.kind not in ("app",):
            self._cancel_hover()
            self.open_cascade(row, e.sub, c.level + 1, select_first=Gtk.get_current_event() is not None
                              and Gtk.get_current_event().type == Gdk.EventType.KEY_PRESS)
            return
        self.activate(row)

    def cascade_context(self, c, row, event):
        if self.ctl.settings["context_menus"]:
            self._context_menu(row, event)

    def cascade_key(self, event):
        """Keyboard for the innermost submenu. True if the key was used."""
        c = self.cascades[-1]
        key = event.keyval
        row = c.selected()
        if key in (Gdk.KEY_Down, Gdk.KEY_KP_Down):
            c.move_selection(1)
        elif key in (Gdk.KEY_Up, Gdk.KEY_KP_Up):
            c.move_selection(-1)
        elif key in (Gdk.KEY_Home, Gdk.KEY_KP_Home):
            c.select_first()
        elif key in (Gdk.KEY_End, Gdk.KEY_KP_End):
            rows = c.rows()
            if rows:
                c.select(rows[-1])
        elif key in (Gdk.KEY_Right, Gdk.KEY_KP_Right):
            if isinstance(row, Row) and row.entry is not None and row.entry.sub:
                self.open_cascade(row, row.entry.sub, c.level + 1, select_first=True)
        elif key in (Gdk.KEY_Left, Gdk.KEY_KP_Left, Gdk.KEY_Escape):
            back = c.from_row
            self.close_cascades(c.level)
            if not self.cascades and back is not None and back.get_toplevel() is self:
                back.grab_focus()
        elif key in (Gdk.KEY_Return, Gdk.KEY_KP_Enter, Gdk.KEY_space):
            if isinstance(row, Row):
                if row.entry is not None and row.entry.sub and row.kind != "app":
                    self.open_cascade(row, row.entry.sub, c.level + 1, select_first=True)
                else:
                    self.activate(row)
        elif key == Gdk.KEY_Menu or (key == Gdk.KEY_F10 and event.state & Gdk.ModifierType.SHIFT_MASK):
            if isinstance(row, Row) and self.ctl.settings["context_menus"]:
                self._context_menu(row, None)
        else:
            uni = Gdk.keyval_to_unicode(key)
            if uni and chr(uni).isprintable() and not chr(uni).isspace():
                self._cascade_letter(c, chr(uni).lower())
        return True

    def _cascade_letter(self, c, ch):
        """Like Windows menus: the first letter selects the next matching item; if only
        one item starts with it, that item is opened."""
        rows = c.rows()
        hits = [r for r in rows if r.label.get_text().lower().startswith(ch)]
        if not hits:
            return
        cur = c.selected()
        nxt = hits[0]
        if cur in hits and len(hits) > 1:
            nxt = hits[(hits.index(cur) + 1) % len(hits)]
        c.select(nxt)
        if len(hits) == 1:
            if nxt.entry is not None and nxt.entry.sub and nxt.kind != "app":
                self.open_cascade(nxt, nxt.entry.sub, c.level + 1, select_first=True)
            else:
                self.activate(nxt)

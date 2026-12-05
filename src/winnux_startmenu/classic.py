"""The Classic styles (Windows 2000 / Open-Shell "Classic" and "Classic with two columns").

 +--+---------------------+        +--+------------------+-----------------+
 |  | pinned programs     |        |  | pinned programs  | Your name       |
 |B | ------------------- |        |B | recent programs  | Documents     > |
 |A | Programs          > |        |A | ---------------- | Pictures        |
 |N | Documents         > |        |N | Programs       > | ...             |
 |N | Settings          > |        |N |                  | Computer      > |
 |E | Help and Support    |        |E |                  | Control Panel > |
 |R | Run...              |        |R |                  | Run...          |
 |  | ------------------- |        |  |                  | --------------- |
 |  | Log Off you...      |        |  |                  | Log Off you...  |
 |  | Shut Down...      > |        |  | [Search       ]  | Shut Down...  > |
 |  | [Search           ] |        +--+------------------+-----------------+
 +--+---------------------+

Submenus cascade to the side (cascade.py). What the menu holds and in which order is the
"Customize Start Menu" list in Start Menu Settings; a column break item starts the second
column.
"""

import math

import cairo
import gi

gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
gi.require_version("PangoCairo", "1.0")
from gi.repository import Gdk, GLib, Gtk, Pango, PangoCairo  # noqa: E402

from . import config, entries, places, theme  # noqa: E402
from .menu import StartMenu  # noqa: E402
from .widgets import Row, SepRow  # noqa: E402
from .widgets import css as _css  # noqa: E402

BANNER_W = 28


def os_name():
    """PRETTY_NAME from os-release, e.g. "Ubuntu 24.04 LTS"."""
    for path in ("/etc/os-release", "/usr/lib/os-release"):
        try:
            with open(path, encoding="utf-8") as f:
                for line in f:
                    k, _, v = line.strip().partition("=")
                    if k == "PRETTY_NAME":
                        return v.strip().strip('"').strip("'") or "Linux"
        except OSError:
            continue
    return "Linux"


class ClassicMenu(StartMenu):
    STYLE = "classic"
    TWO_COLUMNS = False

    # ----------------------------------------------------------------- layout

    def _build(self):
        outer = _css(Gtk.EventBox(), "wsm-frame")
        self.add(outer)
        frame = Gtk.Box()
        outer.add(frame)

        self.banner = _css(Gtk.DrawingArea(), "banner")
        self.banner.set_size_request(BANNER_W, -1)
        self.banner.connect("draw", self._draw_banner)
        frame.pack_start(self.banner, False, False, 0)

        # Column 1 sits in the panel the Aero skin draws white; column 2 (two columns)
        # on the glass, like Windows 7's right-hand column.
        col1_bg = _css(Gtk.EventBox(), "left-panel", "classic-col")
        col1 = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        col1_bg.add(col1)
        frame.pack_start(col1_bg, True, True, 0)
        self.left_stack = Gtk.Stack()
        self.main_list, self.main_sw = self._list(scroll=True)
        self.search_list, search_sw = self._list(scroll=True)
        # The menu keeps its size while searching (like Open-Shell): results scroll in
        # the space the items take, instead of the menu shrinking around them.
        for sw in (self.main_sw, search_sw):
            sw.set_propagate_natural_width(True)
            sw.set_max_content_width(340)
        self.main_sw.set_propagate_natural_height(True)
        search_sw.set_min_content_height(120)
        self.left_stack.add_named(self.main_sw, "main")
        self.left_stack.add_named(search_sw, "search")
        self.left_stack.set_vhomogeneous(True)
        self.left_stack.set_hhomogeneous(True)
        self.main_list.set_margin_top(4)
        self.main_list.set_margin_bottom(4)
        col1.pack_start(self.left_stack, True, True, 0)
        self.main_sw.set_min_content_width(210)

        self.entry = Gtk.Entry()
        self.entry.set_placeholder_text("Search")
        self.entry.set_icon_from_icon_name(Gtk.EntryIconPosition.SECONDARY, "system-search-symbolic")
        for side in ("start", "end"):
            getattr(self.entry, "set_margin_" + side)(6)
        self.entry.set_margin_top(4)
        self.entry.set_margin_bottom(6)
        self.entry.connect("changed", self._on_search_changed)
        self.entry.connect("activate", self._on_search_activate)
        self.entry.connect("icon-press", lambda *_: self.entry.set_text(""))
        col1.pack_end(self.entry, False, False, 0)

        if self.TWO_COLUMNS:
            col2_bg = _css(Gtk.EventBox(), "right", "classic-col")
            col2 = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
            col2_bg.add(col2)
            frame.pack_start(col2_bg, False, False, 0)
            self.places_list, self.col2_sw = self._list(scroll=True)
            self.col2_sw.set_propagate_natural_height(True)
            self.col2_sw.set_propagate_natural_width(True)
            self.col2_sw.set_min_content_width(180)
            self.col2_sw.set_max_content_width(300)
            self.places_list.set_margin_top(4)
            self.places_list.set_margin_bottom(4)
            col2.pack_start(self.col2_sw, True, True, 0)
        else:
            self.places_list = Gtk.ListBox()    # (unused: one column)
            self.col2_sw = None

        # Parts of the Windows 7 layout the shared code expects; never shown here.
        self.all_list, self.all_sw = self._list(scroll=True)
        self.right_stack = Gtk.Stack()
        self.jump_list = Gtk.ListBox()
        self.right_stack.add_named(Gtk.Box(), "places")
        self.right_stack.add_named(self.jump_list, "jump")
        self.userpic = Gtk.DrawingArea()
        self.allbtn = Gtk.Button()
        self.allbtn_label = Gtk.Label()
        self.allbtn_arrow = Gtk.Image()
        self.power_btn = Gtk.Button()
        self.power_arrow = Gtk.Button()
        self._left_box = self._right_box = Gtk.Box()
        cols = (self.main_list, self.places_list) if self.TWO_COLUMNS else (self.main_list,)
        for lb in cols + (self.search_list,):
            self.drag_source(lb)
        for lb in cols:
            self.drop_target(lb)
        outer.show_all()

    def apply_settings(self):
        s = self.ctl.settings
        self._load_css()
        self.icon_size = 32 if s["large_icons"] else 24
        self.banner.set_visible(s["banner"])
        self.entry.set_visible(s["search_box"] != "hidden")
        self.entry.set_no_show_all(s["search_box"] == "hidden")
        self.rebuild_main()

    def menu_size(self):
        wa = getattr(self, "workarea", None) or (self._monitor.get_workarea() if self._monitor else None)
        if wa is not None:
            avail = max(200, wa.height - (60 if self.ctl.settings["search_box"] != "hidden" else 16))
            for sw in (self.main_sw, self.col2_sw):
                if sw is not None:
                    sw.set_max_content_height(avail)
        self.resize(1, 1)
        nat = self.get_preferred_size()[1]
        return nat.width, nat.height

    # ----------------------------------------------------------------- items

    def rebuild_main(self):
        self._recent_cache = None
        self.close_cascades(0)
        self._clear(self.main_list)
        if self.TWO_COLUMNS:
            self._clear(self.places_list)
        s, st, cat = self.ctl.settings, self.ctl.state, self.ctl.catalog
        tips = s["tooltips"]
        target = self.main_list
        new_apps = st.new_apps & set(cat.apps) if s["highlight_new"] else set()
        for p, mode in places.build_items(s[config.items_key(self.STYLE)]):
            k = p.key
            if k == "column_break":
                if self.TWO_COLUMNS:
                    target = self.places_list
                continue
            if k == "separator":
                target.add(SepRow())
                continue
            if k in ("pinned", "recent_programs") and mode == "link":
                if k == "pinned":
                    lst = self.pinned_items()
                elif s["track_programs"]:
                    lst = [(a, cat.get(a)) for a in st.frequent(cat.apps, s["recent_count"], s["recent_order"])]
                else:
                    lst = []
                for key, a in lst:
                    if a is None:           # a pinned file or folder
                        target.add(self.file_row(key, self.icon_size, extra="pinned"))
                        continue
                    jump = self._has_jump(a)
                    row = self._app_row(a, self.icon_size, submenu=jump,
                                        extra="pinned" if k == "pinned" else "recent")
                    row.sub_fn = (lambda app=a: entries.jump(self, app)) if jump else None
                    target.add(row)
                continue
            sub = entries.for_place(self, p) if mode == "menu" else None
            row = Row("place", p, p.label, p.icon, size=self.icon_size, submenu=bool(sub),
                      tooltip=p.tip if tips else None,
                      new=(k == "programs" and bool(new_apps)))
            row.sub_fn = sub
            target.add(row)
        for lb in (self.main_list, self.places_list):
            _tidy_separators(lb)
        self.main_list.show_all()
        self.places_list.show_all()
        self.resize(1, 1)

    def rebuild_places(self):
        pass

    def show_main(self):
        self.left_stack.set_visible_child_name("main")

    def show_all_programs(self, expand_key=None, select_first=False):
        """The Programs submenu ("Games" without a Games folder, Controls "All Programs")."""
        for lb in (self.main_list, self.places_list):
            for r in lb.get_children():
                if isinstance(r, Row) and r.kind == "place" and r.obj.key == "programs":
                    lb.select_row(r)
                    self._open_root(r, select_first=select_first)
                    return
        # No Programs item in this menu: open the program tree from the first row.
        rows = [r for r in self.main_list.get_children() if isinstance(r, Row)]
        if rows:
            self.open_cascade(rows[0], lambda: entries.programs(self), 0, select_first=select_first)

    def open_all_programs(self):
        self.show_all_programs(select_first=True)

    def _run_search(self):
        self.close_cascades(0)
        return StartMenu._run_search(self)

    # ----------------------------------------------------------------- pointer

    def _open_root(self, row, select_first=False):
        fn = getattr(row, "sub_fn", None)
        if fn:
            self.open_cascade(row, fn, 0, select_first=select_first)

    def _place_menu(self, row, select_first=False):
        self._open_root(row, select_first or self._key_event())

    def _hover_row(self, lb, row):
        if lb.get_selected_row() is not row:
            lb.select_row(row)
            if lb is self.main_list:
                self.places_list.unselect_all()
            elif lb is self.places_list:
                self.main_list.unselect_all()
        self._cancel_hover()
        if self.cascades and self.cascades[0].from_row is row:
            self.close_cascades(1)
            return
        fn = getattr(row, "sub_fn", None)
        ms = self.hover_ms
        if fn and self.ctl.settings["hover_open"]:
            self._hover_timer = GLib.timeout_add(ms, self._hover_fire, self._open_root, row)
        elif self.cascades:
            self._hover_timer = GLib.timeout_add(ms, self._hover_fire, self.close_cascades, 0)

    def _on_row_activated(self, lb, row):
        if not isinstance(row, Row):
            return
        fn = getattr(row, "sub_fn", None)
        if fn and row.kind != "app":
            self._cancel_hover()
            if self.cascades and self.cascades[0].from_row is row and not self._key_event():
                self.close_cascades(0)
            else:
                self._open_root(row, select_first=self._key_event())
            return
        self.activate(row)

    def _on_list_key(self, lb, event):
        key = event.keyval
        row = lb.get_selected_row()
        if key == Gdk.KEY_Menu or (key == Gdk.KEY_F10 and event.state & Gdk.ModifierType.SHIFT_MASK):
            if isinstance(row, Row) and self.ctl.settings["context_menus"]:
                self._context_menu(row, None)
            return True
        if key in (Gdk.KEY_Right, Gdk.KEY_KP_Right):
            if isinstance(row, Row) and getattr(row, "sub_fn", None):
                self._open_root(row, select_first=True)
                return True
            if self.TWO_COLUMNS and lb is self.main_list:
                self._focus_list(self.places_list)
                return True
        if key in (Gdk.KEY_Left, Gdk.KEY_KP_Left):
            if self.TWO_COLUMNS and lb is self.places_list:
                self._focus_list(self._current_left())
                return True
        return False

    # ----------------------------------------------------------------- banner

    def _draw_banner(self, area, cr):
        s = self.ctl.settings
        w, h = area.get_allocated_width(), area.get_allocated_height()
        top, bottom, fg = theme.banner_colors(s, self.STYLE)
        grad = cairo.LinearGradient(0, 0, 0, h)
        for stop, c in ((0.0, top), (1.0, bottom)):
            r, g, b = (int(c[i:i + 2], 16) / 255.0 for i in (1, 3, 5))
            grad.add_color_stop_rgb(stop, r, g, b)
        cr.set_source(grad)
        cr.rectangle(0, 0, w, h)
        cr.fill()
        text = s["banner_text"] or os_name()
        first, _, rest = text.partition(" ")
        markup = "<b>%s</b>" % GLib.markup_escape_text(first)
        if rest:
            markup += " " + GLib.markup_escape_text(rest)
        layout = PangoCairo.create_layout(cr)
        family = ("Tahoma, Liberation Sans, DejaVu Sans, Sans" if theme.skin_of(s, self.STYLE) == "classic"
                  else "Segoe UI, Selawik, Noto Sans, Sans")
        font = Pango.FontDescription.from_string(family + " 14")
        font.set_absolute_size(int(min(w - 8, 19) * Pango.SCALE))
        layout.set_font_description(font)
        layout.set_markup(markup, -1)
        layout.set_width(int((h - 16) * Pango.SCALE))
        layout.set_ellipsize(Pango.EllipsizeMode.END)
        _iw, ih = layout.get_pixel_size()
        r, g, b = (int(fg[i:i + 2], 16) / 255.0 for i in (1, 3, 5))
        cr.set_source_rgb(r, g, b)
        cr.save()
        cr.translate((w - ih) / 2.0, h - 8)
        cr.rotate(-math.pi / 2)
        cr.move_to(0, 0)
        PangoCairo.show_layout(cr, layout)
        cr.restore()
        return False


class Classic2Menu(ClassicMenu):
    STYLE = "classic2"
    TWO_COLUMNS = True


def _tidy_separators(lb):
    """No separator at the top or bottom of a column, or two in a row (e.g. around an
    empty pinned list)."""
    rows = lb.get_children()
    prev_sep = True
    for r in rows:
        is_sep = isinstance(r, SepRow)
        if is_sep and prev_sep:
            lb.remove(r)
            r.destroy()
            continue
        prev_sep = is_sep
    rows = lb.get_children()
    while rows and isinstance(rows[-1], SepRow):
        lb.remove(rows[-1])
        rows[-1].destroy()
        rows = lb.get_children()


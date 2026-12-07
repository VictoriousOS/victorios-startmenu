"""The Start menu window: Windows 7 layout, Windows 10 look.

 +--------------------------------+----------------+
 | pinned programs                |   (picture)    |
 | ------------------------------ |  User name     |
 | frequently used programs   [>] |  Documents     |
 |   ... or the All Programs tree |  Pictures  ... |
 |   ... or search results        |  Computer      |
 | ------------------------------ |  Control Panel |
 |  All Programs  >               |  Run...        |
 | [Search programs and files  Q] | [Shut down][>] |
 +--------------------------------+----------------+

[>] on a program opens its Jump List (recent documents) in the right-hand column.
"""

import os
import shutil
import time

import gi

gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
from gi.repository import Gdk, GdkPixbuf, Gio, GLib, Gtk  # noqa: E402

from . import apps as apps_mod  # noqa: E402
from . import entries, places, plasma_panels, session, shellactions, theme  # noqa: E402
from .cascade import CascadeHost  # noqa: E402
from .recent import FileIndex, Recent, gicon_for_path  # noqa: E402
from .widgets import HeaderRow, Row, SepRow  # noqa: E402
from .widgets import clear as _clear_list  # noqa: E402
from .widgets import row_at as _row_at  # noqa: E402
from .widgets import css as _css  # noqa: E402
from .widgets import gicon as _gicon  # noqa: E402
from .widgets import icon as _icon  # noqa: E402
from .widgets import label as _label  # noqa: E402

LEFT_W = 300
RIGHT_W = 176

# inside the menu a drag carries a pin key (a program's id or a file's URI); outside, a URI
APP_TARGET = "application/x-winnux-startmenu-item"
TARGETS = [Gtk.TargetEntry.new(APP_TARGET, Gtk.TargetFlags.SAME_APP, 0),
           Gtk.TargetEntry.new("text/uri-list", 0, 1)]
DEST_TARGETS = [Gtk.TargetEntry.new(APP_TARGET, Gtk.TargetFlags.SAME_APP, 0),
                Gtk.TargetEntry.new("text/uri-list", Gtk.TargetFlags.OTHER_APP, 1)]



class StartMenu(CascadeHost, Gtk.Window):
    """The Windows 7 style."""
    STYLE = "win7"

    def __init__(self, ctl):
        Gtk.Window.__init__(self, type=Gtk.WindowType.TOPLEVEL)
        self._init_cascades()
        self._monitor = None
        self.workarea = None
        self._anim = None
        self._edge = "bottom"
        self.ctl = ctl                      # the Application: settings, state, catalog, hide()
        self.recent = Recent()
        self.files = FileIndex()
        self.expanded = set()
        self.jump_app = None
        self._hover_timer = None
        self._search_timer = None
        self._search_gen = 0
        self._popups = 0
        self._open_menus = []
        self._press_row = None
        self._jump_row = None
        self._drag = None
        self._pointer_on_arrow = False
        self._recent_cache = None
        self._power_actions = None
        self._hidden_at = 0.0
        self._user_pixbuf = None
        self._hover_icon = None
        self._css = Gtk.CssProvider()
        Gtk.StyleContext.add_provider_for_screen(Gdk.Screen.get_default(), self._css,
                                                 Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION + 1)

        self.set_title("Start")
        self.set_wmclass("winnux-startmenu", "Winnux-startmenu")
        self.set_role("winnux-startmenu")
        self.set_decorated(False)
        self.set_resizable(False)
        self.set_skip_taskbar_hint(True)
        self.set_skip_pager_hint(True)
        self.set_keep_above(True)
        self.set_type_hint(Gdk.WindowTypeHint.DIALOG)
        self.stick()
        _css(self, "wsm", "wsm-" + self.STYLE)
        screen = self.get_screen()
        visual = screen.get_rgba_visual()
        self.composited = bool(visual and screen.is_composited())
        if self.composited:
            self.set_visual(visual)
            self.set_app_paintable(True)

        self.layer_shell = self._init_layer_shell()
        self._build()
        self.apply_settings()
        self.connect("key-press-event", self._on_key)
        self.connect("focus-out-event", self._on_focus_out)
        self.connect("delete-event", lambda *_: self.ctl.hide_menu() or True)

    # ----------------------------------------------------------------- layout

    def _init_layer_shell(self):
        """On Wayland compositors that support it (KDE, wlroots) use layer-shell so the
        menu can sit at the screen edge; elsewhere the launcher runs us under X11."""
        display = Gdk.Display.get_default()
        if display is None or "Wayland" not in display.__gtype__.name:
            return None
        try:
            gi.require_version("GtkLayerShell", "0.1")
            from gi.repository import GtkLayerShell
        except (ValueError, ImportError):
            return None
        if not GtkLayerShell.is_supported():
            return None
        GtkLayerShell.init_for_window(self)
        GtkLayerShell.set_layer(self, GtkLayerShell.Layer.TOP)
        GtkLayerShell.set_keyboard_mode(self, GtkLayerShell.KeyboardMode.ON_DEMAND)
        GtkLayerShell.set_namespace(self, "winnux-startmenu")
        return GtkLayerShell

    def _build(self):
        # GTK3 boxes don't paint CSS backgrounds; event boxes do.
        outer = _css(Gtk.EventBox(), "wsm-frame")
        self.add(outer)
        frame = Gtk.Box()
        outer.add(frame)

        # Left: programs (in a panel of their own, which the Aero skin draws white),
        # then the search box.
        left = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        self._left_box = left
        left_bg = _css(Gtk.EventBox(), "left")
        left_bg.add(left)
        frame.pack_start(left_bg, True, True, 0)
        panel_bg = _css(Gtk.EventBox(), "left-panel")
        panel = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        panel_bg.add(panel)
        left.pack_start(panel_bg, True, True, 0)

        self.left_stack = Gtk.Stack()
        self.left_stack.set_transition_type(Gtk.StackTransitionType.NONE)
        self.main_list, main_sw = self._list(scroll=True)
        self.all_list, self.all_sw = self._list(scroll=True)
        self.search_list, search_sw = self._list(scroll=True)
        self.left_stack.add_named(main_sw, "main")
        self.left_stack.add_named(self.all_sw, "all")
        self.left_stack.add_named(search_sw, "search")
        self.main_list.set_margin_top(6)
        panel.pack_start(self.left_stack, True, True, 0)

        panel.pack_start(_css(Gtk.Box(), "hline"), False, False, 0)
        self.allbtn = _css(Gtk.Button(), "allprograms")
        self.allbtn.set_relief(Gtk.ReliefStyle.NONE)
        ab = Gtk.Box(spacing=8)
        self.allbtn_arrow = _icon("pan-end-symbolic", 12)
        self.allbtn_label = _label("All Programs")
        ab.pack_start(self.allbtn_arrow, False, False, 0)
        ab.pack_start(self.allbtn_label, True, True, 0)
        self.allbtn.add(ab)
        self.allbtn.connect("clicked", lambda *_: self.toggle_all())
        self.allbtn.connect("enter-notify-event", self._allbtn_enter)
        self.allbtn.connect("leave-notify-event", self._cancel_hover)
        self.allbtn.drag_dest_set(0, DEST_TARGETS, Gdk.DragAction.COPY | Gdk.DragAction.LINK)
        self.allbtn.connect("drag-motion", self._allbtn_drag_motion)
        panel.pack_start(self.allbtn, False, False, 0)

        self.entry = Gtk.Entry()
        self.entry.set_placeholder_text("Search programs and files")
        self.entry.set_icon_from_icon_name(Gtk.EntryIconPosition.SECONDARY, "system-search-symbolic")
        self.entry.set_margin_start(10)
        self.entry.set_margin_end(10)
        self.entry.set_margin_top(8)
        self.entry.set_margin_bottom(10)
        self.entry.connect("changed", self._on_search_changed)
        self.entry.connect("activate", self._on_search_activate)
        self.entry.connect("icon-press", lambda *_: self.entry.set_text(""))
        left.pack_start(self.entry, False, False, 0)

        # Right: user, places, power.
        right = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        self._right_box = right
        right_bg = _css(Gtk.EventBox(), "right")
        right_bg.add(right)
        frame.pack_start(right_bg, False, False, 0)

        self.userpic = _css(Gtk.DrawingArea(), "userpic")
        self.userpic.set_size_request(64, 64)
        self.userpic.set_halign(Gtk.Align.CENTER)
        self.userpic.connect("draw", self._draw_userpic)
        right.pack_start(self.userpic, False, False, 0)

        self.right_stack = Gtk.Stack()
        self.places_list, _ = self._list(scroll=False)
        self.jump_list, jump_sw = self._list(scroll=True)
        self.right_stack.add_named(self.places_list, "places")
        self.right_stack.add_named(jump_sw, "jump")
        right.pack_start(self.right_stack, True, True, 0)

        pw = Gtk.Box()
        pw.set_halign(Gtk.Align.END)
        pw.set_margin_end(12)
        pw.set_margin_bottom(12)
        pw.set_margin_top(4)
        self.power_btn = _css(Gtk.Button(label="Shut down"), "power")
        self.power_btn.connect("clicked", lambda *_: self.power(self.ctl.settings["power_button"]))
        self.power_arrow = _css(Gtk.Button(), "power-arrow")
        self.power_arrow.add(_icon("pan-end-symbolic", 12))
        self.power_arrow.connect("clicked", self._power_menu)
        self.power_arrow.connect("enter-notify-event", self._power_arrow_enter)
        self.power_arrow.connect("leave-notify-event", self._power_arrow_leave)
        pw.pack_start(self.power_btn, False, False, 0)
        pw.pack_start(self.power_arrow, False, False, 0)
        right.pack_end(pw, False, False, 0)

        for lb in (self.main_list, self.all_list, self.search_list, self.places_list, self.jump_list):
            self.drag_source(lb)
        self.drop_target(self.main_list)

        outer.show_all()

    def _list(self, scroll):
        lb = Gtk.ListBox()
        lb.set_selection_mode(Gtk.SelectionMode.SINGLE)
        lb.set_activate_on_single_click(True)
        lb.add_events(Gdk.EventMask.POINTER_MOTION_MASK | Gdk.EventMask.LEAVE_NOTIFY_MASK)
        lb.connect("row-activated", self._on_row_activated)
        lb.connect("add", self._on_row_added)
        lb.connect("leave-notify-event", self._on_list_leave)
        lb.connect("button-press-event", self._on_list_button)
        lb.connect("key-press-event", self._on_list_key)
        if not scroll:
            return lb, lb
        sw = Gtk.ScrolledWindow()
        sw.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        sw.set_overlay_scrolling(True)
        sw.add(lb)
        return lb, sw

    # ----------------------------------------------------------------- settings

    def apply_settings(self):
        s = self.ctl.settings
        self._load_css()
        self.icon_size = 32 if s["large_icons"] else 24
        self.power_btn.set_label(session.LABELS[s["power_button"]])
        self._user_pixbuf = None
        h = s["menu_height"]
        self._left_box.set_size_request(LEFT_W, h)
        self._right_box.set_size_request(RIGHT_W, h)
        self.userpic.set_visible(s["user_picture"])
        self.userpic.set_no_show_all(not s["user_picture"])
        self.entry.set_visible(s["search_box"] != "hidden")
        self.entry.set_no_show_all(s["search_box"] == "hidden")
        self.resize(1, 1)
        self.rebuild_places()
        self.rebuild_main()
        if self.left_stack.get_visible_child_name() == "all":
            self.rebuild_all()

    def _load_css(self):
        s = self.ctl.settings
        self._css.load_from_data(theme.css(s, self.composited, self.STYLE))
        ctx = self.get_style_context()
        for skin in theme.SKIN_LABELS:
            ctx.remove_class("skin-" + skin)
        ctx.add_class("skin-" + theme.skin_of(s, self.STYLE))

    def menu_size(self):
        return LEFT_W + RIGHT_W + 2, self.ctl.settings["menu_height"] + 2

    @property
    def hover_ms(self):
        return max(1, self.ctl.settings["hover_delay"])

    def play_sound(self, event_id):
        """Windows' menu sounds, through the desktop's sound theme (libcanberra)."""
        if self.ctl.settings["sounds"] and shutil.which("canberra-gtk-play"):
            places.spawn(["canberra-gtk-play", "-i", event_id, "-d", "Start menu"])

    # ----------------------------------------------------------------- main list

    def _recent_items(self):
        if self._recent_cache is None:
            self._recent_cache = self.recent.items() if self.ctl.settings["jumplists"] else []
        return self._recent_cache

    def _has_jump(self, app):
        if not self.ctl.settings["jumplists"]:
            return False
        if self.ctl.state.jump_pins.get(app.id):
            return True
        hidden = self.ctl.state.jump_hidden
        return any(self.recent.matches(app, it) for it in self._recent_items() if it.uri not in hidden)

    def _app_row(self, app, size, **kw):
        tip = (app.comment or None) if self.ctl.settings["tooltips"] else None
        return Row("app", app, app.name, app.icon, size=size, tooltip=tip,
                   new=self.ctl.settings["highlight_new"] and app.id in self.ctl.state.new_apps, **kw)

    def rebuild_main(self):
        self._recent_cache = None
        self._clear(self.main_list)
        cat, st = self.ctl.catalog, self.ctl.state
        pinned = self.pinned_items()
        for key, a in pinned:
            self.main_list.add(self._app_row(a, self.icon_size, jump=self._has_jump(a), extra="pinned")
                               if a else self.file_row(key, self.icon_size, extra="pinned"))
        recent = []
        if self.ctl.settings["track_programs"]:
            recent = [cat.get(a) for a in st.frequent(cat.apps, self.ctl.settings["recent_count"],
                                                      self.ctl.settings["recent_order"])]
        if pinned and recent:
            self.main_list.add(SepRow())
        for a in recent:
            self.main_list.add(self._app_row(a, self.icon_size, jump=self._has_jump(a), extra="recent"))
        self.main_list.show_all()
        has_new = self.ctl.settings["highlight_new"] and bool(st.new_apps & set(cat.apps))
        ctx = self.allbtn.get_style_context()
        (ctx.add_class if has_new else ctx.remove_class)("new")

    # ----------------------------------------------------------------- all programs

    def toggle_all(self):
        if self.entry.get_text():
            self.entry.set_text("")
        if self.ctl.settings["all_programs"] == "cascade" and self.left_stack.get_visible_child_name() != "all":
            # Windows XP / Open-Shell "cascading All Programs".
            if self.cascades and self.cascades[0].from_row is self.allbtn:
                self.close_cascades(0)
            else:
                self.open_all_cascade(select_first=self._key_event())
            return
        if self.left_stack.get_visible_child_name() == "all":
            self.show_main()
        else:
            self.show_all_programs()

    def open_all_cascade(self, select_first=False):
        self.close_jump()
        self.open_cascade(self.allbtn, lambda: entries.programs(self), 0, select_first=select_first,
                          anchor=self.allbtn, prefer_up=True)

    @staticmethod
    def _key_event():
        ev = Gtk.get_current_event()
        return ev is not None and ev.type == Gdk.EventType.KEY_PRESS

    def show_main(self):
        self.left_stack.set_visible_child_name("main")
        self.allbtn_label.set_text("All Programs")
        self.allbtn_arrow.set_from_icon_name("pan-end-symbolic", Gtk.IconSize.MENU)
        self.allbtn.show()

    def show_all_programs(self, expand_key=None):
        if expand_key:
            self.expanded.add(expand_key)
        self.rebuild_all(select_key=expand_key)
        self.left_stack.set_visible_child_name("all")
        self.allbtn_label.set_text("Back")
        self.allbtn_arrow.set_from_icon_name("pan-start-symbolic", Gtk.IconSize.MENU)
        self.allbtn.show()

    def rebuild_all(self, select_key=None):
        adj = self.all_sw.get_vadjustment()
        pos = adj.get_value()
        self._clear(self.all_list)
        new = self.ctl.state.new_apps if self.ctl.settings["highlight_new"] else set()
        self.ctl.catalog.mark_new(new)
        target = [None]

        sort = self.ctl.settings["sort"]

        def add(folder, depth):
            for c in entries.sorted_children(folder, sort):
                if isinstance(c, apps_mod.Folder):
                    open_ = c.key in self.expanded
                    icon = Gio.ThemedIcon.new_from_names(["folder-open", "folder"] if open_ else ["folder"])
                    row = Row("folder", c, c.name, icon, size=self.ctl.settings["submenu_icons"],
                              indent=depth * 16, small=True, new=c.has_new, extra=depth)
                    self.all_list.add(row)
                    if c.key == select_key:
                        target[0] = row
                    if open_:
                        add(c, depth + 1)
                else:
                    self.all_list.add(self._app_row(c, self.ctl.settings["submenu_icons"],
                                                    indent=depth * 16, small=True))
        add(self.ctl.catalog.root, 0)
        self.all_list.show_all()
        if target[0]:
            self.all_list.select_row(target[0])
            GLib.idle_add(self._scroll_to, self.all_sw, target[0])
        else:
            GLib.idle_add(adj.set_value, pos)

    @staticmethod
    def _scroll_to(sw, row):
        alloc = row.get_allocation()
        adj = sw.get_vadjustment()
        if alloc.y < adj.get_value() or alloc.y + alloc.height * 6 > adj.get_value() + adj.get_page_size():
            adj.set_value(max(0, alloc.y - alloc.height))
        return False

    def toggle_folder(self, row, expand=None):
        f = row.obj
        is_open = f.key in self.expanded
        if expand is None:
            expand = not is_open
        if expand == is_open:
            return
        if expand:
            self.expanded.add(f.key)
        else:
            self.expanded = {k for k in self.expanded if not (k == f.key or k.startswith(f.key + "/"))}
        self.rebuild_all(select_key=f.key)

    # ----------------------------------------------------------------- places

    def rebuild_places(self):
        self.close_cascades(0)
        self._clear(self.places_list)
        tips = self.ctl.settings["tooltips"]
        for p, mode in places.build(self.ctl.settings):
            if p.key == "separator":
                self.places_list.add(SepRow())
                continue
            sub = entries.for_place(self, p) if mode == "menu" else None
            row = Row("place", p, p.label, None, jump=False, submenu=bool(sub), bold=(p.key == "user"),
                      tooltip=p.tip if tips else None)
            row.sub_fn = sub
            self.places_list.add(row)
        self.places_list.show_all()

    def _place_menu(self, row, select_first=False):
        """A right-column item shown "as a menu": its submenu."""
        fn = getattr(row, "sub_fn", None) or entries.for_place(self, row.obj)
        self.open_cascade(row, fn, 0, select_first=select_first or self._key_event())

    def _trigger(self):
        # Clicks and key presses are the natural popup triggers; a menu opened by resting
        # the pointer (from a timer, with no current event) uses the row's enter event.
        ev = Gtk.get_current_event()
        if ev is not None and ev.type in (Gdk.EventType.BUTTON_PRESS, Gdk.EventType.BUTTON_RELEASE,
                                          Gdk.EventType.KEY_PRESS):
            return ev
        return getattr(self, "_last_crossing", None)

    # ----------------------------------------------------------------- jump lists

    def open_jump(self, row, focus=False):
        app = row.obj
        if self.jump_app is app and self.right_stack.get_visible_child_name() == "jump":
            if focus:
                self._focus_jump()
            return
        self.close_jump(rebuild=False)
        self.jump_app = app
        self._jump_row = row
        _css(row, "held")
        if row.arrow:
            _css(row.arrow, "open")
        self._clear(self.jump_list)
        st = self.ctl.state
        pins = st.jump_pins.get(app.id, [])
        if pins:
            self.jump_list.add(HeaderRow("Pinned"))
            for uri in pins:
                self.jump_list.add(Row("jump", app, _short_name(uri), _gicon_for_uri(uri), size=16,
                                       small=True, extra=(uri, True), tooltip=_tip(uri)))
        items = [it for it in self.recent.for_app(app, self.ctl.settings["jumplist_count"] + len(pins),
                                                  st.jump_hidden) if it.uri not in pins]
        items = items[:self.ctl.settings["jumplist_count"]]
        if items:
            self.jump_list.add(HeaderRow("Recent"))
            for it in items:
                self.jump_list.add(Row("jump", app, it.name, it.gicon, size=16, small=True,
                                       extra=(it.uri, False), tooltip=_tip(it.uri)))
        self.jump_list.show_all()
        self.right_stack.set_visible_child_name("jump")
        self.userpic.hide()
        if focus:
            self._focus_jump()

    def _focus_jump(self):
        for r in self.jump_list.get_children():
            if getattr(r, "kind", "") == "jump":
                self.jump_list.select_row(r)
                r.grab_focus()
                break

    def close_jump(self, rebuild=False):
        if self.jump_app is None:
            return
        row = getattr(self, "_jump_row", None)
        if row is not None:
            row.get_style_context().remove_class("held")
            if row.arrow:
                row.arrow.get_style_context().remove_class("open")
        self.jump_app = None
        self._jump_row = None
        self.right_stack.set_visible_child_name("places")
        self.userpic.show()
        if rebuild:
            self.rebuild_main()

    # ----------------------------------------------------------------- search

    def _on_search_changed(self, entry):
        if self._search_timer:
            GLib.source_remove(self._search_timer)
        self._search_timer = GLib.timeout_add(70, self._run_search)

    def _run_search(self):
        self._search_timer = None
        q = self.entry.get_text().strip()
        self.close_jump()
        if not q:
            # (not when the box was emptied to show something else, e.g. Games in All Programs)
            if self.left_stack.get_visible_child_name() == "search":
                self.show_main()
            return False
        self.left_stack.set_visible_child_name("search")
        self.allbtn.hide()
        self._search_gen += 1
        self._fill_search(q, self._search_gen)
        s = self.ctl.settings
        if s["search_files"]:
            gen = self._search_gen
            self.files.ensure(lambda: self._files_ready(q, gen))
        return False

    def _files_ready(self, q, gen):
        if gen == self._search_gen and self.entry.get_text().strip() == q:
            self._fill_search(q, gen)
        return False

    def _fill_search(self, q, gen):
        s = self.ctl.settings
        lb = self.search_list
        selected = lb.get_selected_row()
        sel_key = (selected.kind, getattr(selected.obj, "id", selected.obj)) if selected else None
        self._clear(lb)
        cat = self.ctl.catalog
        progs = cat.search(q, programs_only=True) if s["search_programs"] else []
        sets = cat.search(q, settings_only=True) if s["search_settings"] else []
        cmd = None
        first = q.split()[0] if q.split() else ""
        if first and not any(a.name.lower() == q.lower() for a in progs) and \
                (shutil.which(os.path.expanduser(first)) and not first.startswith(".")):
            cmd = q
        files = []
        if s["search_files"]:
            ql = q.lower().split()
            seen = set()
            for it in self._recent_items() or self.recent.items():
                if all(w in it.name.lower() for w in ql) and it.uri not in seen:
                    seen.add(it.uri)
                    files.append(("uri", it.uri, it.name, it.gicon))
                if len(files) >= 4:
                    break
            for p in self.files.search(q, 10):
                uri = Gio.File.new_for_path(p.rstrip("/")).get_uri()
                if uri not in seen:
                    seen.add(uri)
                    files.append(("uri", uri, os.path.basename(p.rstrip("/")), gicon_for_path(p)))
                if len(files) >= 10:
                    break
        rows = []
        if progs or cmd:
            rows.append(HeaderRow("Programs (%d)" % (len(progs) + (1 if cmd else 0))))
            if cmd:
                rows.append(Row("command", cmd, cmd, "utilities-terminal", size=self.icon_size,
                                tooltip="Run this command"))
            limit = 6 if (sets or files) else 14
            for a in progs[:limit]:
                rows.append(self._app_row(a, self.icon_size))
        if sets:
            rows.append(HeaderRow("Control Panel (%d)" % len(sets)))
            for a in sets[:5]:
                rows.append(self._app_row(a, 24))
        if files:
            rows.append(HeaderRow("Files"))
            for _k, uri, name, gicon in files:
                rows.append(Row("file", uri, name, gicon, size=24,
                                tooltip=_tip(uri) if s["tooltips"] else None))
        if s["search_internet"]:
            rows.append(HeaderRow("Internet"))
            rows.append(Row("web", q, 'Search the internet for "%s"' % q, "web-browser", size=24))
        if not rows:
            searching = s["search_files"] and self.files.building
            rows.append(HeaderRow("Searching..." if searching else "No items match your search."))
        for r in rows:
            lb.add(r)
        lb.show_all()
        target = None
        for r in rows:
            if isinstance(r, Row):
                key = (r.kind, getattr(r.obj, "id", r.obj))
                if sel_key and key == sel_key:
                    target = r
                    break
                if target is None:
                    target = r
        if target is not None:
            lb.select_row(target)

    def _on_search_activate(self, entry):
        if self._search_timer:
            GLib.source_remove(self._search_timer)
            self._run_search()
        row = self.search_list.get_selected_row()
        if row is None:
            for r in self.search_list.get_children():
                if isinstance(r, Row):
                    row = r
                    break
        if row is not None and self.left_stack.get_visible_child_name() == "search":
            self.activate(row)

    # ----------------------------------------------------------------- activation

    def _on_row_activated(self, lb, row):
        if not isinstance(row, Row):
            return
        ev = Gtk.get_current_event()
        clicked = ev is not None and ev.type in (Gdk.EventType.BUTTON_PRESS, Gdk.EventType.BUTTON_RELEASE)
        if row.has_jump and self._pointer_on_arrow and clicked:
            if self.jump_app is row.obj:
                self.close_jump()
            else:
                self.open_jump(row)
            return
        self.activate(row)

    def activate(self, row):
        k = row.kind
        if k == "app":
            self.launch(row.obj)
        elif k == "folder":
            self.toggle_folder(row)
        elif k == "jump":
            self.ctl.hide_menu()
            apps_mod.launch(row.obj, [row.extra[0]], self._time())
            self.ctl.state.record_launch(row.obj.id)
        elif k == "command":
            self.ctl.hide_menu()
            self.ctl.run_command(row.obj)
        elif k in ("file", "uri"):
            self._open_uri(row.obj)
        elif k == "dir":
            self._open_uri(Gio.File.new_for_path(row.obj).get_uri())
        elif k == "web":
            self._open_uri(web_search_uri(self.ctl.settings["search_engine"], row.obj))
        elif k == "power":
            self.power(row.obj)
        elif k == "place":
            self._activate_place(row)

    def _activate_place(self, row):
        p = row.obj
        no_target = not (p.uri or p.argv or p.app_id) and p.special in (
            None, "pinned", "recent_programs", "programs", "favorites", "shutdown")
        if no_target or (p.special == "settings" and not p.argv):
            # Nothing to open but its submenu.
            if row.has_submenu or (row.entry is not None and row.entry.sub):
                if row.get_toplevel() is self:
                    self._place_menu(row, select_first=self._key_event())
            return
        if p.special == "run":
            self.ctl.hide_menu()
            self.ctl.show_run_dialog()
        elif p.special == "logoff":
            self.power("logoff")
        elif p.special == "start_settings":
            self.ctl.hide_menu()
            self.ctl.open_settings()
        elif p.key == "custom" or p.app_id:
            self.ctl.hide_menu()
            self.play_sound("menu-click")
            places.run_place(p, self._time())
        elif p.special == "games" and not p.uri:
            folder = self._find_folder("Games")
            if folder:
                self.entry.set_text("")
                self.show_all_programs(expand_key=folder.key)
            else:
                self._place_menu(row)
        elif p.argv:
            self.ctl.hide_menu()
            places.spawn(p.argv)
        elif p.uri:
            self._open_uri(p.uri)

    def _find_folder(self, name):
        for c in self.ctl.catalog.root.children:
            if isinstance(c, apps_mod.Folder) and c.name.lower() == name.lower():
                return c
        return None

    def launch(self, app):
        self.ctl.hide_menu()
        self.play_sound("menu-click")
        if apps_mod.launch(app, None, self._time()) and self.ctl.settings["track_programs"]:
            self.ctl.state.record_launch(app.id)

    def _open_uri(self, uri):
        self.ctl.hide_menu()
        places.open_uri(uri, self._time())

    def power(self, action):
        self.ctl.hide_menu()
        GLib.idle_add(lambda: session.do(action) and False)

    @staticmethod
    def _time():
        return Gtk.get_current_event_time()

    # ----------------------------------------------------------------- pointer

    def _on_row_added(self, lb, row):
        if not isinstance(row, Row):
            return
        row.ev.connect("enter-notify-event", self._row_enter, lb, row)
        if row.arrow is not None:
            row.arrow.connect("enter-notify-event", self._arrow_enter, lb, row)
            row.arrow.connect("leave-notify-event", self._arrow_leave)

    def _pointer_still(self, ev):
        """True for crossings caused by the menu appearing under a resting pointer."""
        at = getattr(self, "_opened_at_pointer", None)
        if at is None:
            return False
        if (int(ev.x_root), int(ev.y_root)) == at:
            return True
        self._opened_at_pointer = None   # it moved: hover works from now on
        return False

    def _row_enter(self, _w, ev, lb, row):
        if self._pointer_still(ev):
            return False
        self._last_crossing = ev.copy()
        self._hover_row(lb, row)
        return False

    def _arrow_enter(self, _w, ev, lb, row):
        if self._pointer_still(ev):
            return False
        self._last_crossing = ev.copy()
        self._pointer_on_arrow = True
        self._hover_row(lb, row)
        if lb is self.main_list and row.has_jump and self.jump_app is not row.obj:
            self._cancel_hover()
            self.open_jump(row)
        return False

    def _arrow_leave(self, _w, ev):
        if ev.detail != Gdk.NotifyType.INFERIOR:
            self._pointer_on_arrow = False
        return False

    def _hover_row(self, lb, row):
        """The pointer moved onto `row`: select it, and arm the Windows 7 hover actions."""
        if lb.get_selected_row() is row:
            return
        lb.select_row(row)
        self._cancel_hover()
        ms = self.hover_ms
        sub_open = bool(self.cascades)
        if lb is self.places_list:
            self._hover_icon = _gicon(row.obj.icon) if row.obj.icon else None
            self.userpic.queue_draw()
            if row.has_submenu and self.ctl.settings["hover_open"]:
                self._hover_timer = GLib.timeout_add(ms, self._hover_fire, self._place_menu, row)
            elif sub_open:
                self._hover_timer = GLib.timeout_add(ms, self._hover_fire, self.close_cascades, 0)
        elif lb is self.main_list:
            # Resting on a program opens its Jump List; moving to one without closes it.
            if sub_open:
                self._hover_timer = GLib.timeout_add(ms, self._hover_fire, self.close_cascades, 0)
            elif row.has_jump and self.jump_app is not row.obj:
                self._hover_timer = GLib.timeout_add(ms * 2, self._hover_fire, self.open_jump, row)
            elif not row.has_jump and self.jump_app is not None:
                self._hover_timer = GLib.timeout_add(ms, self._hover_fire, self.close_jump)
        elif sub_open:
            self._hover_timer = GLib.timeout_add(ms, self._hover_fire, self.close_cascades, 0)

    def _on_list_leave(self, lb, event):
        if lb is self.places_list and event.detail != Gdk.NotifyType.INFERIOR:
            self._hover_icon = None
            self.userpic.queue_draw()
        return False

    def _hover_fire(self, fn, *args):
        self._hover_timer = None
        if not self.dragging:       # a drag keeps the submenu it started in open
            fn(*args)
        return False

    def _cancel_hover(self, *_):
        if self._hover_timer:
            GLib.source_remove(self._hover_timer)
            self._hover_timer = None
        return False

    def _allbtn_enter(self, _w, ev):
        if ev.mode != Gdk.CrossingMode.NORMAL:
            return False        # caused by a menu grabbing or releasing the pointer
        if self.ctl.settings["hover_open"] and self.left_stack.get_visible_child_name() == "main":
            self._cancel_hover()
            if self.ctl.settings["all_programs"] == "cascade":
                if not (self.cascades and self.cascades[0].from_row is self.allbtn):
                    self._hover_timer = GLib.timeout_add(self.hover_ms, self._hover_fire, self.open_all_cascade)
            else:
                self._hover_timer = GLib.timeout_add(self.hover_ms * 2, self._hover_fire, self.show_all_programs)
        return False

    def _allbtn_drag_motion(self, widget, ctx, x, y, t):
        # dragging a program from All Programs: resting on "Back" goes back to the
        # pinned list, to drop it there
        if self.left_stack.get_visible_child_name() != "main" and not self._hover_timer:
            self._hover_timer = GLib.timeout_add(self.hover_ms, self._drag_back)
        Gdk.drag_status(ctx, 0, t)
        return True

    def _drag_back(self):
        self._hover_timer = None
        self.show_main()
        return False

    def _power_arrow_enter(self, _w, ev):
        # Opening and closing the power menu grab and release the pointer, which sends
        # the arrow more enter events: after the menu closes, resting on the arrow must
        # not open it again until the pointer has left the arrow.
        if ev.mode != Gdk.CrossingMode.NORMAL or getattr(self, "_power_open", None)                 or getattr(self, "_power_rearm", False):
            return False
        if self.ctl.settings["hover_open"]:
            self._cancel_hover()
            self.close_cascades(0)
            self._hover_timer = GLib.timeout_add(self.hover_ms, self._hover_fire, self._power_menu,
                                                 self.power_arrow)
        return False

    def _on_list_button(self, lb, event):
        row = _row_at(lb, event)
        self.arm_drag(lb, row)
        if event.type == Gdk.EventType.BUTTON_PRESS and event.button == 3 and isinstance(row, Row):
            lb.select_row(row)
            if self.ctl.settings["context_menus"]:
                self._context_menu(row, event)
            return True
        return False

    # ----------------------------------------------------------------- keyboard

    def _on_key(self, _w, event):
        key = event.keyval
        if self.cascades:
            return self.cascade_key(event)
        focus = self.get_focus()
        mode = self.ctl.settings["search_box"]
        if mode != "normal" and focus is not self.entry:
            if key in (Gdk.KEY_Tab, Gdk.KEY_ISO_Left_Tab) and mode == "tab":
                self.entry.grab_focus()
                return True
            uni = Gdk.keyval_to_unicode(key)
            if uni and chr(uni).isprintable() and not chr(uni).isspace() and not (
                    event.state & (Gdk.ModifierType.CONTROL_MASK | Gdk.ModifierType.MOD1_MASK)):
                self._letter_select(chr(uni).lower())
                return True
        if key == Gdk.KEY_Escape:
            if self.jump_app is not None:
                row = self._jump_row
                self.close_jump()
                if row:
                    row.grab_focus()
            elif self.entry.get_text():
                self.entry.set_text("")
                self.entry.grab_focus()
            elif self.left_stack.get_visible_child_name() == "all":
                self.show_main()
                self.entry.grab_focus()
            else:
                self.ctl.hide_menu()
            return True
        if focus is self.entry:
            if key in (Gdk.KEY_Down, Gdk.KEY_Up, Gdk.KEY_Page_Down):
                lb = self._current_left()
                row = lb.get_selected_row() if self.entry.get_text() else None
                rows = [r for r in lb.get_children() if isinstance(r, Row)]
                if rows:
                    if row is None or row not in rows:
                        row = rows[0] if key != Gdk.KEY_Up else rows[-1]
                    elif self.entry.get_text():
                        i = rows.index(row) + (1 if key != Gdk.KEY_Up else -1)
                        row = rows[max(0, min(len(rows) - 1, i))]
                    lb.select_row(row)
                    row.grab_focus()
                return True
            return False
        # Typing anywhere searches, like Windows.
        uni = Gdk.keyval_to_unicode(key)
        if uni and chr(uni).isprintable() and not (event.state & (Gdk.ModifierType.CONTROL_MASK |
                                                                  Gdk.ModifierType.MOD1_MASK)) \
                and key != Gdk.KEY_space:
            self.entry.grab_focus_without_selecting()
            self.entry.set_position(-1)
            return self.entry.event(event)
        if key == Gdk.KEY_BackSpace and self.entry.get_text():
            self.entry.grab_focus_without_selecting()
            self.entry.set_position(-1)
            return self.entry.event(event)
        return False

    def _focus_first_item(self):
        lb = self._current_left()
        rows = [r for r in lb.get_children() if isinstance(r, Row) and r.get_selectable()]
        if rows:
            lb.select_row(rows[0])
            rows[0].grab_focus()
        else:
            self.set_focus(None)

    def _letter_select(self, ch):
        """"Tab to select" / no search box: a letter picks the next item starting with it
        (and opens it if it is the only one), like the classic Start menu."""
        focus = self.get_focus()
        lb = focus.get_parent() if isinstance(focus, Row) else self._current_left()
        lists = [lb] + [x for x in (self.main_list, self.places_list) if x is not lb]
        hits = []
        for l_ in lists:
            hits = [r for r in l_.get_children() if isinstance(r, Row) and r.get_selectable()
                    and r.label.get_text().lower().startswith(ch)]
            if hits:
                lb = l_
                break
        if not hits:
            return
        cur = lb.get_selected_row()
        nxt = hits[(hits.index(cur) + 1) % len(hits)] if cur in hits else hits[0]
        lb.select_row(nxt)
        nxt.grab_focus()
        if len(hits) == 1:
            self._on_row_activated(lb, nxt)

    def open_all_programs(self):
        """Controls action "All Programs": the menu opens straight into it."""
        if self.ctl.settings["all_programs"] == "cascade":
            self.open_all_cascade(select_first=True)
        else:
            self.show_all_programs()
            self._focus_list(self.all_list)

    def _current_left(self):
        return {"main": self.main_list, "all": self.all_list,
                "search": self.search_list}[self.left_stack.get_visible_child_name()]

    def _on_list_key(self, lb, event):
        key = event.keyval
        row = lb.get_selected_row()
        if key in (Gdk.KEY_Menu,) or (key == Gdk.KEY_F10 and event.state & Gdk.ModifierType.SHIFT_MASK):
            if isinstance(row, Row):
                self._context_menu(row, None)
            return True
        if key in (Gdk.KEY_Right, Gdk.KEY_KP_Right):
            if lb is self.all_list and isinstance(row, Row) and row.kind == "folder":
                self.toggle_folder(row, expand=True)
                return True
            if isinstance(row, Row) and row.has_jump:
                self.open_jump(row, focus=True)
                return True
            if lb is self.places_list and isinstance(row, Row) and row.has_submenu:
                self._place_menu(row, select_first=True)
                return True
            if lb is not self.places_list and lb is not self.jump_list:
                self._focus_list(self.places_list)
                return True
        if key in (Gdk.KEY_Left, Gdk.KEY_KP_Left):
            if lb is self.jump_list:
                back = self._jump_row
                self.close_jump()
                if back:
                    back.grab_focus()
                return True
            if lb is self.all_list and isinstance(row, Row):
                if row.kind == "folder" and row.obj.key in self.expanded:
                    self.toggle_folder(row, expand=False)
                    return True
                parent = self._parent_folder_row(row)
                if parent:
                    self.toggle_folder(parent, expand=False)
                    return True
            if lb is self.places_list:
                self._focus_list(self._current_left())
                return True
        return False

    def _focus_list(self, lb):
        row = lb.get_selected_row()
        rows = [r for r in lb.get_children() if isinstance(r, Row)]
        if row is None and rows:
            row = rows[0]
        if row:
            lb.select_row(row)
            row.grab_focus()

    def _parent_folder_row(self, row):
        rows = self.all_list.get_children()
        i = rows.index(row)
        indent = row.indent
        for r in reversed(rows[:i]):
            if isinstance(r, Row) and r.kind == "folder" and r.indent < indent:
                return r
        return None

    # ----------------------------------------------------------------- context menus

    def _popup_menu(self, track=True):
        """A popup menu in the menu's look. track=False: a submenu (its item owns it)."""
        menu = Gtk.Menu()
        _css(menu, "wsm-popup", "wsm-popup-" + self.STYLE)
        if track:
            menu.attach_to_widget(self, None)
            self._popups += 1
            self._open_menus.append(menu)
            menu.connect("deactivate", self._popup_closed)
        return menu

    def _popup_closed(self, menu):
        if menu in self._open_menus:
            self._open_menus.remove(menu)
        self._popups = max(0, self._popups - 1)
        GLib.timeout_add(150, self._check_focus)

    def _menuitem(self, text, icon, cb):
        mi = Gtk.MenuItem()
        box = Gtk.Box(spacing=8)
        if icon is not None:
            box.pack_start(_icon(icon, 16), False, False, 0)
        box.pack_start(_label(text), True, True, 0)
        mi.add(box)
        if cb:
            mi.connect("activate", cb)
        return mi

    def _context_menu(self, row, event):
        # (decide first: a popup made and never shown would keep the menu from closing)
        extended = False
        if event is not None:
            ok, state = event.get_state()
            extended = bool(ok and state & Gdk.ModifierType.SHIFT_MASK)
        entries = self.context_entries(row, extended)
        if not entries:
            return
        menu = self._popup_menu()
        self._fill_menu(menu, entries, row, extended)
        menu.show_all()
        for mi in menu.get_children():
            if getattr(mi, "_slot", False):
                mi.hide()
        self._open_context = menu
        if event is not None:
            menu.popup_at_pointer(event)
        else:
            menu.popup_at_widget(row, Gdk.Gravity.SOUTH_WEST, Gdk.Gravity.NORTH_WEST, None)

    def _row_paths(self, row):
        """The files a row's menu acts on (a program: its .desktop file, its shortcut), or []."""
        k = row.kind
        if k == "app":
            p = row.obj.info.get_filename()
            return [p] if p else []
        uri = None
        if k == "dir":
            return [row.obj] if os.path.exists(row.obj) else []
        if k in ("file", "uri") and isinstance(row.obj, str):
            uri = row.obj
        elif k == "jump":
            uri = row.extra[0]
        elif k == "place":
            p = row.obj
            path = places.folder_for(p.key) or p.folder
            if not path and p.uri and p.uri.startswith("file://"):
                path = Gio.File.new_for_uri(p.uri).get_path()
            return [path] if path and os.path.exists(path) else []
        if uri and uri.startswith("file://"):
            path = Gio.File.new_for_uri(uri).get_path()
            return [path] if path and os.path.exists(path) else []
        return []

    def context_entries(self, row, extended=False):
        """A row's right-click menu, as shellactions.Entry items (None: it has none): what
        Windows 10's Start menu offers for it, and what Winnux Explorer's right-click menu
        has for its file (for a program, its .desktop file: its shortcut)."""
        if not isinstance(row, Row):
            return None
        A, E, st, k = shellactions, shellactions.Entry, self.ctl.state, row.kind
        if not (k in ("app", "jump", "file", "dir", "place", "folder")
                or (k == "uri" and isinstance(row.obj, str) and row.obj.startswith("file://"))):
            return None

        def closing(fn, *a):        # closes the Start menu, then does it
            def go(*_):
                self.ctl.hide_menu()
                fn(*a)
            return go

        def staying(fn, *a):        # the Start menu stays open
            return lambda *_: fn(*a)

        if k == "folder":
            return [E("Collapse" if row.obj.key in self.expanded else "Expand",
                      staying(self.toggle_folder, row))]
        paths = self._row_paths(row)
        es = []
        if k == "app":
            app = row.obj
            es.append(E("Open", closing(self.launch, app), bold=True))
            exe = apps_mod.executable_path(app)
            if exe:
                es.append(E("Open file location", closing(places.show_in_folder, exe)))
            es += [E(slot=True), A.sep()]
            on_taskbar = self._taskbar().pinned(app.id)
            if on_taskbar is not None:
                es.append(E("Unpin from taskbar" if on_taskbar else "Pin to taskbar",
                            staying(self._taskbar().set_pinned, app.id, not on_taskbar)))
            pinned = app.id in st.pinned
            es.append(E("Unpin from Start Menu" if pinned else "Pin to Start Menu",
                        staying(self.toggle_pin, app.id, not pinned)))
            if row.extra == "recent":
                es.append(E("Remove from this list", staying(self._remove_recent, app)))
            if paths:
                es += [A.sep(), self._send_to_entry(paths, app), A.sep()]
                if os.access(os.path.dirname(paths[0]), os.W_OK):
                    es.append(E("Cut", staying(self._to_clipboard, paths, True)))
                es += [E("Copy", staying(self._to_clipboard, paths, False)), A.sep(),
                       E("Delete", closing(self._delete_app, app)),
                       E("Rename", closing(self._rename_app, app))]
            argv = A.uninstall_argv()
            if argv:
                es += [A.sep(), E("Uninstall", closing(places.spawn, argv))]
        elif k == "place":
            es.append(E("Open", staying(self.activate, row), bold=True))
            if paths:
                es += [E(slot=True), A.sep(), self._send_to_entry(paths), A.sep(),
                       E("Copy", staying(self._to_clipboard, paths, False))]
            if paths and A.can_show_properties():
                es += [A.sep(), E("Properties", closing(A.show_properties, paths))]
            return A.tidy(es + [A.sep(), E("Customize...", closing(self.ctl.open_settings))])
        else:   # a file or folder: pinned, recent, a Jump List's or in a folder's submenu
            if k == "jump":
                uri = row.extra[0]
            elif k == "dir":
                uri = Gio.File.new_for_path(row.obj).get_uri()
            else:
                uri = row.obj
            es.append(E("Open", staying(self.activate, row), bold=True))
            if paths and k != "dir":
                es.append(E("Open file location", closing(places.show_in_folder, paths[0])))
            if paths and os.path.isfile(paths[0]):
                es.append(self._open_with_entry(paths[0], closing))
            if paths:
                es.append(E(slot=True))
            es.append(A.sep())
            if k == "jump":
                app, jpinned = row.obj, row.extra[1]
                if jpinned:
                    es.append(E("Unpin from this list", staying(self._jump_pin, app, uri, False)))
                else:
                    es += [E("Pin to this list", staying(self._jump_pin, app, uri, True)),
                           E("Remove from this list", staying(self._jump_remove, app, uri))]
            elif paths or uri in st.pinned:
                pinned = uri in st.pinned
                es.append(E("Unpin from Start Menu" if pinned else "Pin to Start Menu",
                            staying(self.toggle_pin, uri, not pinned)))
            if paths:
                es += [A.sep(), self._send_to_entry(paths), A.sep(),
                       E("Cut", staying(self._to_clipboard, paths, True)),
                       E("Copy", staying(self._to_clipboard, paths, False)), A.sep(),
                       E("Delete", closing(self._delete_file, paths[0], uri)),
                       E("Rename", closing(self._rename_file, paths[0], uri))]
        if paths and A.can_show_properties():
            es += [A.sep(), E("Properties", closing(A.show_properties, paths))]
        return A.tidy(es)

    def _taskbar(self):
        if getattr(self, "_taskbar_obj", None) is None:
            self._taskbar_obj = shellactions.Taskbar()
        return self._taskbar_obj

    def _open_with_entry(self, path, closing):
        A, E = shellactions, shellactions.Entry
        subs = []
        for info in A.open_with_apps(path):
            subs.append(E(info.get_display_name() or info.get_name(),
                          closing(self._open_with, info, path), icon=info.get_icon()))
        if A.explorer():
            if subs:
                subs.append(A.sep())
            subs.append(E("Choose another app", closing(A.choose_app, path)))
        return E("Open with", children=subs)

    def _open_with(self, info, path):
        display = Gdk.Display.get_default()
        ctx = display.get_app_launch_context() if display else None
        try:
            info.launch([Gio.File.new_for_path(path)], ctx)
        except GLib.Error as e:
            print("winnux-startmenu: open with: %s" % e.message)

    def _send_to_entry(self, paths, app=None):
        """Explorer's Send to: Compressed (zipped) folder, Desktop (create shortcut), Mail
        recipient, Documents, and each removable drive."""
        A, E = shellactions, shellactions.Entry

        def bg(fn, *a):
            def go(*_):
                self.ctl.hide_menu()
                A.in_background(fn, *a)
            return go

        def shortcuts():
            for p in paths:
                A.file_shortcut(p, A.desktop_dir())
        subs = [E("Compressed (zipped) folder", bg(A.zip_paths, paths), icon="package-x-generic")]
        if app is not None:
            subs.append(E("Desktop (create shortcut)", bg(A.app_shortcut, paths[0], A.desktop_dir()),
                          icon="user-desktop"))
        else:
            subs.append(E("Desktop (create shortcut)", bg(shortcuts), icon="user-desktop"))
        if app is None and shutil.which("xdg-email"):
            subs.append(E("Mail recipient", bg(A.mail, paths), icon="mail-send"))
        docs = A.documents_dir()
        if docs:
            subs.append(E("Documents", bg(A.copy_into, paths, docs), icon="folder-documents"))
        for name, root in A.removable_drives():
            subs.append(E(name, bg(A.copy_into, paths, root), icon="drive-removable-media"))
        return E("Send to", children=subs)

    def _to_clipboard(self, paths, cut):
        if getattr(self, "_clipboard", None) is None:
            self._clipboard = shellactions.FileClipboard()
        self._clipboard.put(paths, cut, self._time())

    def _fill_menu(self, menu, entries, row, extended):
        for e in entries:
            if e.slot:
                mark = Gtk.SeparatorMenuItem()
                mark._slot = True
                menu.append(mark)
                self._shell_slot(menu, mark, row, extended)
            elif e.sep:
                menu.append(Gtk.SeparatorMenuItem())
            else:
                mi = self._menuitem(e.label, e.icon, e.action if e.children is None else None)
                if e.bold:
                    lbl = [c for c in mi.get_child().get_children() if isinstance(c, Gtk.Label)]
                    if lbl:
                        lbl[0].set_markup("<b>%s</b>" % GLib.markup_escape_text(e.label))
                if e.children is not None:
                    sub = self._popup_menu(track=False)
                    self._fill_menu(sub, e.children, row, extended)
                    mi.set_submenu(sub)
                    mi.set_sensitive(bool(e.children))
                menu.append(mi)

    def _shell_slot(self, menu, mark, row, extended):
        """The entries other programs add (7-Zip, VLC, Wine programs...), from Explorer, after
        `mark`, as they come; the separator `mark` shows once there are some."""
        paths = self._row_paths(row)
        added = []

        def build(items, prefix):
            out = []
            for it in items:
                if not isinstance(it, dict):
                    continue
                if it.get("separator"):
                    out.append(Gtk.SeparatorMenuItem())
                    continue
                title = str(it.get("title", ""))
                titles = prefix + [title]
                kids = it.get("children")
                if isinstance(kids, list):
                    mi = self._menuitem(title, it.get("icon"), None)
                    sub = self._popup_menu(track=False)
                    for c in build(kids, titles):
                        sub.append(c)
                    mi.set_submenu(sub)
                else:
                    def run(_w, t=titles):
                        self.ctl.hide_menu()
                        shellactions.run_shell_item(t, paths, extended)
                    mi = self._menuitem(title, it.get("icon"), run)
                out.append(mi)
            return out

        def update(items):
            if mark.get_parent() is not menu:
                return
            for w in added:
                menu.remove(w)
            added.clear()
            pos = menu.get_children().index(mark)
            for i, w in enumerate(build(items, [])):
                menu.insert(w, pos + 1 + i)
                w.show_all()
                added.append(w)
            mark.set_visible(bool(added))
            menu.reposition()

        stop = shellactions.shell_items(paths, extended, update)
        if stop is not None:
            # (after the menu's own click is handled: an entry's run needs nothing from here)
            menu.connect("deactivate", lambda *_: GLib.timeout_add(500, lambda: stop() and False))

    # ---- Delete and Rename: Windows' boxes (the answer first, Cancel last)

    def _dialog(self, title, text, entry_text=None):
        d = Gtk.Dialog(title=title, modal=True)
        d.set_position(Gtk.WindowPosition.CENTER)
        d.set_keep_above(True)
        box = d.get_content_area()
        box.set_spacing(10)
        box.set_border_width(12)
        box.pack_start(Gtk.Label(label=text, xalign=0, wrap=True, max_width_chars=50), False, False, 0)
        d.entry = None
        if entry_text is not None:
            d.entry = Gtk.Entry(text=entry_text, activates_default=True)
            box.pack_start(d.entry, False, False, 0)
            d.add_button("OK", Gtk.ResponseType.OK)
            d.add_button("Cancel", Gtk.ResponseType.CANCEL)
        else:
            d.add_button("Yes", Gtk.ResponseType.OK)
            d.add_button("No", Gtk.ResponseType.CANCEL)
        d.set_default_response(Gtk.ResponseType.OK)
        self._open_dialog = d
        return d

    def _ask(self, d, on_ok):
        def resp(dlg, r):
            text = dlg.entry.get_text() if dlg.entry is not None else None
            dlg.destroy()
            if self._open_dialog is dlg:
                self._open_dialog = None
            if r == Gtk.ResponseType.OK:
                on_ok(text)
        d.connect("response", resp)
        d.show_all()
        if d.entry is not None:
            name = d.entry.get_text()
            stem = os.path.splitext(name)[0] or name
            d.entry.select_region(0, len(stem))
        d.present()

    def _delete_app(self, app):
        d = self._dialog("Delete Shortcut", "Are you sure you want to remove \"%s\" from the Start menu? "
                         "The program stays installed." % app.name)
        self._ask(d, lambda _t: (shellactions.delete_app(app), self._forget_app(app)))

    def _forget_app(self, app):
        st = self.ctl.state
        if app.id in st.pinned:
            st.unpin(app.id)
        self.rebuild_main()

    def _rename_app(self, app):
        d = self._dialog("Rename", "Type a new name for \"%s\":" % app.name, app.name)
        self._ask(d, lambda t: shellactions.rename_app(app, t))

    def _delete_file(self, path, uri):
        def go(_t):
            if shellactions.trash(path) and uri in self.ctl.state.pinned:
                self.toggle_pin(uri, False)
        name = os.path.basename(path.rstrip("/"))
        d = self._dialog("Delete File" if os.path.isfile(path) else "Delete Folder",
                         "Are you sure you want to move \"%s\" to the Recycle Bin?" % name)
        self._ask(d, go)

    def _rename_file(self, path, uri):
        def go(t):
            new = shellactions.rename_file(path, t)
            st = self.ctl.state
            if new and uri in st.pinned:
                st.pinned[st.pinned.index(uri)] = Gio.File.new_for_path(new).get_uri()
                st.save()
                self.rebuild_main()
        name = os.path.basename(path.rstrip("/"))
        self._ask(self._dialog("Rename", "Type a new name for \"%s\":" % name, name), go)

    def _remove_recent(self, app):
        self.ctl.state.hidden_recent.add(app.id)
        self.ctl.state.usage.pop(app.id, None)
        self.ctl.state.save()
        self.rebuild_main()

    def _jump_pin(self, app, uri, pin):
        st = self.ctl.state
        pins = st.jump_pins.setdefault(app.id, [])
        if pin and uri not in pins:
            pins.insert(0, uri)
        elif not pin and uri in pins:
            pins.remove(uri)
        if not pins:
            st.jump_pins.pop(app.id, None)
        st.save()
        self._refresh_jump(app)

    def _jump_remove(self, app, uri):
        self.ctl.state.jump_hidden.add(uri)
        self.ctl.state.save()
        self._refresh_jump(app)

    def _refresh_jump(self, app):
        row = self._jump_row
        self.jump_app = None
        if row is not None:
            self.open_jump(row)
            return
        # the Classic styles: the Jump List is the innermost submenu; open it again
        if self.cascades:
            c = self.cascades[-1]
            src = c.from_row
            fn = getattr(src, "sub_fn", None) or (src.entry.sub if getattr(src, "entry", None) else None)
            level = c.level
            self.close_cascades(level)
            if fn is not None and isinstance(src, Row) and src.get_parent() is not None:
                self.open_cascade(src, fn, level)

    def _power_menu(self, widget):
        self._cancel_hover()
        if getattr(self, "_power_open", None) is not None and self._power_open.get_visible():
            return
        if self._power_actions is None:
            self._power_actions = session.available()
        menu = self._popup_menu()
        default = self.ctl.settings["power_button"]
        groups = [("switch_user", "logoff", "lock"), ("restart", "sleep", "hibernate", "shutdown")]
        for gi_, group in enumerate(groups):
            items = [a for a in group if a in self._power_actions and a != default]
            if gi_ and items and menu.get_children():
                menu.append(Gtk.SeparatorMenuItem())
            for a in items:
                menu.append(self._menuitem(session.LABELS[a], None, lambda _w, act=a: self.power(act)))
        menu.show_all()
        self._power_open = menu
        menu.connect("deactivate", self._power_closed)
        menu.popup_at_widget(widget, Gdk.Gravity.NORTH_EAST, Gdk.Gravity.NORTH_WEST, self._trigger())

    def _power_closed(self, _menu):
        self._power_open = None
        self._power_rearm = True

    def _power_arrow_leave(self, w, ev):
        self._cancel_hover()
        # When the power menu releases the pointer, X reports a leave and an enter here
        # although the pointer never moved; only a real move off the arrow re-arms it.
        if ev.mode == Gdk.CrossingMode.NORMAL and not _pointer_inside(w):
            self._power_rearm = False
        return False

    # ----------------------------------------------------------------- drag and drop

    # Like Open-Shell: anything that is a program, file or folder can be dragged out of
    # the menu and its submenus (to the desktop, a folder, the taskbar ...), and programs,
    # files and folders dropped on the pinned list are pinned there.

    def drag_source(self, lb):
        """Make a list (of the menu or a submenu) a drag source; _arm_drag picks per row."""
        lb.drag_source_set(Gdk.ModifierType.BUTTON1_MASK, TARGETS, Gdk.DragAction.COPY)
        lb.connect("drag-begin", self._drag_begin)
        lb.connect("drag-data-get", self._drag_data_get)
        lb.connect("drag-end", self._drag_end)

    def drop_target(self, lb):
        # COPY and LINK only: a drop with MOVE would make the program or file manager the
        # drag came from delete its file
        lb.drag_dest_set(Gtk.DestDefaults.ALL, DEST_TARGETS, Gdk.DragAction.COPY | Gdk.DragAction.LINK)
        lb.connect("drag-data-received", self._drop_on_main)

    def drag_item(self, row):
        """(pin key, URI, actions) of what dragging `row` carries, or None. The pin key is a
        program's id or a file's URI (what the pinned list holds)."""
        if not isinstance(row, Row):
            return None
        k, obj = row.kind, row.obj
        if k == "app":
            fn = obj.info.get_filename()
            return (obj.id, Gio.File.new_for_path(fn).get_uri(), Gdk.DragAction.COPY) if fn else None
        uri = None
        if k in ("file", "uri"):
            uri = obj
        elif k == "dir":
            uri = Gio.File.new_for_path(obj).get_uri()
        elif k == "jump":
            uri = row.extra[0]
        elif k == "place":
            if obj.app_id:
                app = self.ctl.catalog.get(obj.app_id)
                return self.drag_item(Row("app", app, "")) if app else None
            if obj.folder:
                uri = Gio.File.new_for_path(obj.folder).get_uri()
            elif obj.uri:
                uri = obj.uri
        if not uri or not uri.startswith("file://"):
            return None                     # recent:///, computer:/// ... aren't files
        path = Gio.File.new_for_uri(uri).get_path()
        if not path or not os.path.exists(path):
            return None
        # a folder makes a shortcut (copying Documents to the desktop isn't what anyone means)
        acts = Gdk.DragAction.LINK if os.path.isdir(path) else Gdk.DragAction.COPY | Gdk.DragAction.LINK
        return (uri, uri, acts)

    def arm_drag(self, lb, row):
        """On a button press: what a drag starting now carries (and how it may be dropped)."""
        self._press_row = row
        item = self.drag_item(row) if self.ctl.settings["drag_drop"] else None
        if item is not None:
            lb.drag_source_set(Gdk.ModifierType.BUTTON1_MASK, TARGETS, item[2])

    def _drag_begin(self, lb, ctx):
        row = self._press_row
        item = self.drag_item(row) if self.ctl.settings["drag_drop"] and row is not None \
            and row.get_parent() is lb else None
        if item is None:
            self._drag = None
            Gtk.drag_cancel(ctx)
            return
        self._drag = item
        self._popups += 1        # don't vanish while the pointer is grabbed
        self._cancel_hover()     # and keep the submenu the drag started in open
        g = _gicon(row.entry.icon if row.entry is not None else None) or self._row_gicon(row)
        if g is not None:
            Gtk.drag_set_icon_gicon(ctx, g, 16, 16)

    def _row_gicon(self, row):
        if row.kind == "app":
            return row.obj.icon
        uri = self._drag[1] if self._drag else None
        return _gicon_for_uri(uri) if uri else None

    def _drag_data_get(self, lb, ctx, data, info, t):
        item = getattr(self, "_drag", None)
        if item is None:
            return
        if info == 0:
            data.set(data.get_target(), 8, item[0].encode())
        else:
            data.set_uris([item[1]])

    def _drag_end(self, lb, ctx):
        if getattr(self, "_drag", None) is not None:
            self._popups = max(0, self._popups - 1)
        self._drag = None
        GLib.timeout_add(200, self._check_focus)

    @property
    def dragging(self):
        return getattr(self, "_drag", None) is not None

    def _drop_on_main(self, lb, ctx, x, y, data, info, t):
        keys = []
        if info == 0:
            raw = data.get_data()
            keys = [raw.decode(errors="replace")] if raw else []
        else:
            keys = [k for k in (self.pin_key_for_uri(u) for u in (data.get_uris() or [])) if k]
        st = self.ctl.state
        keys = [k for k in keys if (self.ctl.catalog.get(k) if "://" not in k else True)]
        if not keys:
            return
        pinned = [r for r in lb.get_children() if isinstance(r, Row) and r.extra == "pinned"]
        index = len(pinned)
        for i, r in enumerate(pinned):
            a = r.get_allocation()
            if y < a.y + a.height / 2:
                index = i
                break
        # the pinned rows of this list come in the order of st.pinned (some may be hidden)
        if index < len(pinned):
            key = pin_key(pinned[index])
            index = st.pinned.index(key) if key in st.pinned else len(st.pinned)
        else:
            index = len(st.pinned)
        for key in keys:
            if key in st.pinned and st.pinned.index(key) < index:
                index -= 1
            st.pin(key, index)
            index += 1
        self.rebuild_main()

    def pin_key_for_uri(self, uri):
        """What a URI dropped on the menu pins: the program of a .desktop file the menu
        knows, else a local file or folder."""
        f = Gio.File.new_for_uri(uri)
        path = f.get_path()
        if not path or not os.path.exists(path):
            return None
        if path.endswith(".desktop"):
            for a in self.ctl.catalog.apps.values():
                if a.info.get_filename() == path:
                    return a.id
            app = self.ctl.catalog.get(os.path.basename(path))
            if app is not None:
                return app.id
        return f.get_uri()

    def pinned_items(self):
        """(key, program) for each pinned program, (URI, None) for each pinned file or
        folder that is there (not on a drive that isn't plugged in, or deleted)."""
        out = []
        for key in self.ctl.state.pinned:
            if "://" in key:
                path = Gio.File.new_for_uri(key).get_path()
                if path and os.path.exists(path):
                    out.append((key, None))
            else:
                app = self.ctl.catalog.get(key)
                if app is not None:
                    out.append((key, app))
        return out

    def file_row(self, uri, size, extra=None):
        path = Gio.File.new_for_uri(uri).get_path()
        return Row("file", uri, _short_name(uri), _gicon_for_uri(uri), size=size, extra=extra,
                   tooltip=(path or uri) if self.ctl.settings["tooltips"] else None)

    def toggle_pin(self, key, pin):
        st = self.ctl.state
        st.pin(key) if pin else st.unpin(key)
        self.rebuild_main()

    # ----------------------------------------------------------------- user picture

    def _draw_userpic(self, area, cr):
        import math
        w, h = area.get_allocated_width(), area.get_allocated_height()
        size = min(w, h)
        cx, cy, r = w / 2, h / 2, size / 2
        cr.arc(cx, cy, r, 0, 2 * math.pi)
        cr.clip()
        if self._hover_icon is not None:
            acc = self.ctl.settings["accent"].lstrip("#")
            cr.set_source_rgba(int(acc[0:2], 16) / 255, int(acc[2:4], 16) / 255, int(acc[4:6], 16) / 255, 0.9)
            cr.paint()
            pix = _load_icon(self._hover_icon, 36)
            if pix:
                Gdk.cairo_set_source_pixbuf(cr, pix, cx - pix.get_width() / 2, cy - pix.get_height() / 2)
                cr.paint()
            return False
        if self._user_pixbuf is None:
            path = places.user_picture()
            pix = None
            if path:
                try:
                    pix = GdkPixbuf.Pixbuf.new_from_file(path)
                except GLib.Error:
                    pix = None
            self._user_pixbuf = _cover(pix, size) if pix else False
        if self._user_pixbuf:
            Gdk.cairo_set_source_pixbuf(cr, self._user_pixbuf, cx - size / 2, cy - size / 2)
            cr.paint()
        else:
            dark = self.ctl.settings["theme"] == "dark"
            cr.set_source_rgba(1, 1, 1, 0.16) if dark else cr.set_source_rgba(0, 0, 0, 0.12)
            cr.paint()
            pix = _load_icon(Gio.ThemedIcon.new("avatar-default-symbolic"), 34, dark)
            if pix:
                Gdk.cairo_set_source_pixbuf(cr, pix, cx - pix.get_width() / 2, cy - pix.get_height() / 2)
                cr.paint()
        return False

    # ----------------------------------------------------------------- show / hide

    def popup(self, anchor=None):
        self._recent_cache = None
        self.reset_view()
        self.rebuild_main()
        self._place(anchor)
        self._opened_at_pointer = self._pointer_position()
        self._start_animation()
        self.show()
        self.main_list.unselect_all()
        self.present_with_time(self._server_time())
        self.play_sound("menu-popup")
        if self.ctl.settings["search_box"] == "normal":
            self.entry.grab_focus()
        else:
            self._focus_first_item()      # Tab to select / no search box: keys pick items
        gdkwin = self.get_window()
        if gdkwin is not None:
            gdkwin.focus(self._server_time())
        if self.ctl.settings["search_files"]:
            self.files.ensure()

    @staticmethod
    def _pointer_position():
        try:
            seat = Gdk.Display.get_default().get_default_seat()
            _scr, x, y = seat.get_pointer().get_position()
            return (int(x), int(y))
        except Exception:
            return None

    def _server_time(self):
        t = Gtk.get_current_event_time()
        if t:
            return t
        win = self.get_window()
        try:
            gi.require_version("GdkX11", "3.0")
            from gi.repository import GdkX11
            if win is not None and isinstance(win, GdkX11.X11Window):
                return GdkX11.x11_get_server_time(win)
        except (ValueError, ImportError):
            pass
        return 0

    def reset_view(self):
        self._cancel_hover()
        self._pointer_on_arrow = False
        self.close_jump()
        if self.entry.get_text():
            self.entry.set_text("")
        if self._search_timer:
            GLib.source_remove(self._search_timer)
            self._search_timer = None
        self.show_main()
        self._hover_icon = None
        for lb in (self.main_list, self.places_list, self.all_list, self.search_list):
            lb.unselect_all()

    def _start_animation(self):
        """Fade in, or slide in from the panel edge (Open-Shell's menu animation)."""
        s = self.ctl.settings
        if self._anim:
            GLib.source_remove(self._anim)
            self._anim = None
        kind, ms = s["animation"], s["animation_ms"]
        if kind == "random":
            import random
            kind = random.choice(("fade", "slide"))
        if kind == "none" or ms <= 0 or not self.composited:
            self.set_opacity(1.0)
            return
        self.set_opacity(0.0)
        x, y = self._win_pos
        dx, dy = {"bottom": (0, 18), "top": (0, -18), "left": (-18, 0), "right": (18, 0)}.get(self._edge, (0, 18))
        if kind != "slide" or self.layer_shell:
            dx = dy = 0
        start = time.monotonic()
        if dx or dy:
            self.move(x + dx, y + dy)

        def step():
            t = min(1.0, (time.monotonic() - start) * 1000.0 / ms)
            e = 1 - (1 - t) ** 3            # ease out
            self.set_opacity(e)
            if dx or dy:
                self.move(int(x + dx * (1 - e)), int(y + dy * (1 - e)))
            if t >= 1.0:
                self._anim = None
                return False
            return True
        self._anim = GLib.timeout_add(12, step)

    def recover(self):
        """After an error in some handler (service._recover): recount what keeps the menu
        open, so it closes when it loses the focus again."""
        self._cancel_hover()
        self._open_menus = [m for m in self._open_menus if m.get_visible()]
        self._popups = len(self._open_menus) + (1 if self.dragging else 0)
        if self.get_visible():
            GLib.timeout_add(150, self._check_focus)

    def conceal(self):
        self.close_cascades(0)
        if self._anim:
            GLib.source_remove(self._anim)
            self._anim = None
        for m in list(self._open_menus):
            m.deactivate()          # (deactivate, unlike popdown, tells _popup_closed)
            m.popdown()
        self._open_menus = []
        self._popups = 1 if self.dragging else 0
        self._hidden_at = time.monotonic()
        self.hide()
        self.reset_view()

    @property
    def recently_hidden(self):
        return time.monotonic() - self._hidden_at < 0.35

    def _on_focus_out(self, *_):
        GLib.timeout_add(120, self._check_focus)
        return False

    def _check_focus(self):
        if self.get_visible() and not self.is_active() and self._popups == 0 \
                and not self.ctl.dialog_open():
            self.ctl.hide_menu()
        return False

    def _place(self, anchor):
        display = Gdk.Display.get_default()
        mon = None
        if anchor:
            mon = display.get_monitor_at_point(int(anchor.get("x", 0)), int(anchor.get("y", 0)))
        if mon is None:
            mon = display.get_primary_monitor() or display.get_monitor(0)
        if mon is None:
            raise RuntimeError("no monitor to show the menu on")
        geo, wa = mon.get_geometry(), mon.get_workarea()
        self._monitor = mon
        edge = (anchor or {}).get("edge")
        if _rect(wa) == _rect(geo) and plasma_panels.is_plasma():
            # Wayland: GTK can't see the work area, so ask Plasma where its panels are
            area, panel_edge = plasma_panels.workarea(_rect(geo))
            wa = Gdk.Rectangle()
            wa.x, wa.y, wa.width, wa.height = area
            edge = edge or panel_edge
        self.workarea = wa                  # for menu_size and the submenus
        w, h = self.menu_size()
        if edge not in ("top", "bottom", "left", "right"):
            if wa.y + wa.height < geo.y + geo.height:
                edge = "bottom"
            elif wa.y > geo.y:
                edge = "top"
            elif wa.x > geo.x:
                edge = "left"
            elif wa.x + wa.width < geo.x + geo.width:
                edge = "right"
            else:
                edge = "bottom"
        ax = anchor.get("x", wa.x) if anchor else None
        ay = anchor.get("y", wa.y) if anchor else None
        aw = anchor.get("w", 0) if anchor else 0
        ah = anchor.get("h", 0) if anchor else 0
        if anchor:
            ax, ay, aw, ah = _snap(edge, (ax, ay, aw, ah), _rect(wa))
        if edge == "bottom":
            x = ax if anchor else wa.x
            y = (ay if anchor else wa.y + wa.height) - h
        elif edge == "top":
            x = ax if anchor else wa.x
            y = (ay + ah) if anchor else wa.y
        elif edge == "left":
            x = (ax + aw) if anchor else wa.x
            y = ay if anchor else wa.y + wa.height - h
        else:
            x = (ax - w) if anchor else wa.x + wa.width - w
            y = ay if anchor else wa.y + wa.height - h
        # Keep it inside the usable area (never under a panel).
        bx0, by0 = (wa.x, wa.y) if not anchor else (geo.x, geo.y)
        bx1, by1 = (wa.x + wa.width, wa.y + wa.height) if not anchor else (geo.x + geo.width, geo.y + geo.height)
        x = int(max(bx0, min(x, bx1 - w)))
        y = int(max(by0, min(y, by1 - h)))
        self._win_pos, self._edge = (x, y), edge
        if self.layer_shell:
            LS = self.layer_shell
            LS.set_monitor(self, mon)
            # margins from the monitor's corner, not from beside the panels' exclusive zones
            LS.set_exclusive_zone(self, -1)
            LS.set_anchor(self, LS.Edge.LEFT, True)
            LS.set_anchor(self, LS.Edge.TOP, True)
            LS.set_margin(self, LS.Edge.LEFT, x - geo.x)
            LS.set_margin(self, LS.Edge.TOP, y - geo.y)
        else:
            self.move(x, y)

    @staticmethod
    def _clear(lb):
        _clear_list(lb)


# ---------------------------------------------------------------------- helpers

def pin_key(row):
    """What the pinned list holds for a row: a program's id or a file's URI."""
    return row.obj.id if row.kind == "app" else row.obj


def _rect(r):
    return (r.x, r.y, r.width, r.height)


SNAP = 16   # px: how far in from an edge Plasma's panel padding can put the Start button


def _snap(edge, button, area):
    """The Start button's rectangle, stretched to the taskbar's inner edge and to the
    screen's corner, so the menu hugs them like Windows' does. Plasma pads the applets
    inside a panel, so the button itself sits a few pixels in from both. `area` is the
    work area: where it ends inside the button, a panel reserves that strip; where it
    doesn't (an auto-hiding panel), the menu still opens beside the button."""
    ax, ay, aw, ah = button
    x0, y0, w, h = area
    x1, y1 = x0 + w, y0 + h
    if edge == "bottom" and ay - SNAP <= y1 < ay + ah:
        ay = y1                                 # the menu's bottom on the taskbar's top
    elif edge == "top" and ay < y0 <= ay + ah + SNAP:
        ah = y0 - ay
    elif edge == "left" and ax < x0 <= ax + aw + SNAP:
        aw = x0 - ax
    elif edge == "right" and ax - SNAP <= x1 < ax + aw:
        ax = x1
    if edge in ("bottom", "top") and 0 < ax - x0 <= SNAP:
        ax = x0                                 # into the screen's corner
    if edge in ("left", "right") and 0 < ay - y0 <= SNAP:
        ay = y0
    return ax, ay, aw, ah


def _pointer_inside(widget):
    """Whether the pointer really is over `widget` (crossing events can say otherwise)."""
    win = widget.get_window()
    seat = Gdk.Display.get_default().get_default_seat() if Gdk.Display.get_default() else None
    if win is None or seat is None:
        return False
    _w, x, y, _m = win.get_device_position(seat.get_pointer())
    a = widget.get_allocation()
    return a.x <= x < a.x + a.width and a.y <= y < a.y + a.height


def web_search_uri(template, query):
    q = GLib.uri_escape_string(query, None, False)
    return template.replace("%s", q) if "%s" in template else template + q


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


def _load_icon(gicon, size, light_symbolic=True):
    theme_ = Gtk.IconTheme.get_default()
    info = theme_.lookup_by_gicon(gicon, size, Gtk.IconLookupFlags.FORCE_SIZE)
    if info is None:
        return None
    try:
        if info.is_symbolic():
            fg = Gdk.RGBA()
            fg.parse("#ffffff" if light_symbolic else "#303030")
            pix, _ = info.load_symbolic(fg, None, None, None)
            return pix
        return info.load_icon()
    except GLib.Error:
        return None


def _cover(pix, size):
    w, h = pix.get_width(), pix.get_height()
    scale = size / min(w, h)
    nw, nh = max(1, int(w * scale)), max(1, int(h * scale))
    scaled = pix.scale_simple(nw, nh, GdkPixbuf.InterpType.BILINEAR)
    x, y = (nw - size) // 2, (nh - size) // 2
    return scaled.new_subpixbuf(x, y, min(size, nw), min(size, nh))

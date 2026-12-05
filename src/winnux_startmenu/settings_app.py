"""Start Menu Settings: the Linux counterpart of Open-Shell's settings dialog.

Basic pages are always shown; "Show all settings" adds the advanced ones. The search box
finds any setting by name. Every widget edits a working copy (self.s); OK / Apply save
it, Cancel throws it away. Backup saves or loads all settings as a file.
"""

import os
import sys

import gi

gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
from gi.repository import Gdk, Gio, GLib, GObject, Gtk, Pango  # noqa: E402

from . import BUS_NAME, DATA_DIR, INTERFACE, OBJECT_PATH, VERSION  # noqa: E402
from . import config, integrate, places, session, theme  # noqa: E402

STYLE_INFO = (
    ("classic", "Classic style", "One column with cascading submenus, like Windows 2000."),
    ("classic2", "Classic with two columns",
     "Your programs in the first column, folders and settings in the second."),
    ("win7", "Windows 7 style", "Pinned and frequent programs with Jump Lists, an expanding All Programs "
                                "list and a column of your folders."),
)
BUTTON_INFO = (("winnux", "Winnux"), ("aero", "Aero orb"), ("classic", "Classic"), ("metro", "Metro"),
               ("custom", "Custom image"))
ACTION_LABELS = (("menu", "The Winnux Start menu (the chosen style)"), ("win7", "Windows 7 style"),
                 ("classic", "Classic style"), ("classic2", "Classic with two columns"),
                 ("all_programs", "All Programs"), ("desktop", "The desktop's own menu"), ("nothing", "Nothing"))
INPUT_LABELS = (("click", "Left click opens"), ("shift_click", "Shift + click opens"),
                ("middle_click", "Middle click opens"), ("super", "Windows key opens"),
                ("shift_super", "Shift + Windows key opens"))
MODE_LABELS = {"link": "Display as a link", "menu": "Display as a menu", "hidden": "Don't display this item"}
LIST_MODE_LABELS = {"link": "Show the programs here", "menu": "Display as a menu", "hidden": "Don't display this item"}

# Pages built from rows: (id, title, advanced, rows). A row is (kind, key, label, extra).
PAGES = [
    ("basic", "Basic Settings", False, [
        ("combo", "controls.click", "Left click on the Start button opens:", ACTION_LABELS),
        ("combo", "controls.super", "Windows key opens:", ACTION_LABELS),
        ("combo", "power_button", "Power button action:", [(a, session.LABELS[a]) for a in config.POWER_ACTIONS]),
        ("check", "track_programs", "Store and display recently opened programs", None),
        ("combo", "recent_order", "Show recent programs:", (("frequent", "Most frequently used first"),
                                                            ("recent", "Most recently used first"))),
        ("spin", "recent_count", "Number of recent programs to display:", (0, 30, 1)),
        ("check", "jumplists", "Show recently opened items in Jump Lists", None),
        ("spin", "jumplist_count", "Number of recent items to display in Jump Lists:", (0, 30, 1)),
        ("check", "highlight_new", "Highlight newly installed programs", None),
        ("check", "hover_open", "Open submenus when I pause on them with the mouse pointer", None),
    ]),
    ("search", "Search", False, [
        ("combo", "search_box", "Search box:", (("normal", "Show (typing searches)"),
                                                 ("tab", "Tab to select (letters pick menu items)"),
                                                 ("hidden", "Hide"))),
        ("check", "search_programs", "Search programs", None),
        ("check", "search_settings", "Search Control Panel (settings)", None),
        ("check", "search_files", "Search files in your home folder", None),
        ("check", "search_internet", "Offer to search the internet", None),
        ("entry", "search_engine", "Internet search address (%s is the search text):", None),
    ]),
    ("controls", "Controls", True, [
        ("combo", "controls.click", "Left click opens:", ACTION_LABELS),
        ("combo", "controls.shift_click", "Shift + click opens:", ACTION_LABELS),
        ("combo", "controls.middle_click", "Middle click opens:", ACTION_LABELS),
        ("combo", "controls.super", "Windows key opens:", ACTION_LABELS),
        ("combo", "controls.shift_super", "Shift + Windows key opens:", ACTION_LABELS),
        ("combo", "controls.hover", "Resting the pointer on the Start button opens:", ACTION_LABELS),
        ("combo", "controls.hot_corner", "Moving the pointer into the Start button's corner opens:", ACTION_LABELS),
        ("combo", "super_key", "The Windows key belongs to:", (("startmenu", "Winnux Start Menu"),
                                                               ("desktop", "The desktop (don't take it over)"))),
        ("check", "start_button", "Show the Start button in the GNOME top bar", None),
    ]),
    ("look", "Menu Look", True, [
        ("check", "large_icons", "Large icons in the main menu", None),
        ("combo", "submenu_icons", "Icons in submenus and All Programs:", ((16, "Small (16 px)"), (24, "Medium (24 px)"))),
        ("spin", "font_size", "Font size in points (0 = the desktop's):", (0, 24, 1)),
        ("spin", "menu_height", "Height of the Windows 7 style menu (pixels):", (400, 1000, 10)),
        ("check", "user_picture", "Show the user picture (Windows 7 style)", None),
        ("check", "banner", "Show the banner (Classic styles)", None),
        ("entry", "banner_text", "Banner text (empty = the operating system's name):", None),
        ("check", "tooltips", "Show info tips", None),
        ("combo", "all_programs", "All Programs (Windows 7 style):",
         (("inline", "Expands inside the menu (Windows 7)"), ("cascade", "Opens as a cascading menu (Windows XP)"))),
        ("combo", "sort", "Sort All Programs:", (("folders_last", "Programs first, then folders"),
                                                 ("folders_first", "Folders first, then programs"),
                                                 ("mixed", "Alphabetically, folders and programs mixed"))),
    ]),
    ("behaviour", "Behaviour", True, [
        ("check", "hover_open", "Open submenus when I pause on them with the mouse pointer", None),
        ("spin", "hover_delay", "Submenu delay (milliseconds):", (0, 2000, 50)),
        ("check", "context_menus", "Enable context menus (right click)", None),
        ("check", "drag_drop", "Enable drag and drop", None),
    ]),
    ("sounds", "Sounds and Animation", True, [
        ("combo", "animation", "Menu animation:", (("none", "None"), ("fade", "Fade"), ("slide", "Slide"),
                                                  ("random", "Random"))),
        ("spin", "animation_ms", "Animation speed (milliseconds):", (0, 1000, 10)),
        ("check", "sounds", "Play sounds (from the desktop's sound theme)", None),
    ]),
]
# Pages with their own layout, in the order they appear (with the row pages above).
ORDER = ("style", "basic", "skin", "items", "controls", "look", "behaviour", "search", "sounds", "reset")
CUSTOM_PAGES = {"style": ("Start Menu Style", False, "style classic two columns windows 7 button start orb image"),
                "skin": ("Skin", False, "skin colour color accent dark light transparency opacity aero metro"),
                "items": ("Customize Start Menu", False, "customize items order add remove custom command "
                                                         "separator column break submenu display link menu"),
                "reset": ("Reset", False, "reset clear recent pinned jump lists defaults")}


def _frame(title, child):
    f = Gtk.Frame(label=title)
    f.set_shadow_type(Gtk.ShadowType.ETCHED_IN)
    child.set_margin_start(12)
    child.set_margin_end(12)
    child.set_margin_top(8)
    child.set_margin_bottom(10)
    f.add(child)
    return f


def _note(text):
    n = Gtk.Label(label=text, xalign=0)
    n.set_line_wrap(True)
    n.set_max_width_chars(70)
    n.get_style_context().add_class("dim-label")
    return n


def buttons_dir():
    d = os.path.join(DATA_DIR, "buttons")
    if os.path.isdir(d):
        return d
    return os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "data", "buttons")


def button_image(style, custom=""):
    if style == "custom":
        return custom or None
    if style == "winnux":
        for p in ("/usr/share/icons/hicolor/scalable/apps/winnux-start.svg",
                  os.path.join(buttons_dir(), "..", "icons", "winnux-start.svg")):
            if os.path.isfile(p):
                return p
        return None
    p = os.path.join(buttons_dir(), style + ".svg")
    return p if os.path.isfile(p) else None


class SettingsWindow(Gtk.ApplicationWindow):
    def __init__(self, app):
        super().__init__(application=app, title="Settings for Winnux Start Menu")
        self.set_icon_name("winnux-start")
        self.set_default_size(700, 640)
        self.set_position(Gtk.WindowPosition.CENTER)
        self.s = config.load()
        self.items_style = self.s["style"]

        outer = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        for side in ("start", "end", "top", "bottom"):
            getattr(outer, "set_margin_" + side)(10)
        self.add(outer)

        top = Gtk.Box(spacing=10)
        self.search = Gtk.SearchEntry()
        self.search.set_placeholder_text("Search Settings")
        self.search.set_size_request(260, -1)
        self.search.connect("search-changed", self._on_search)
        top.pack_start(self.search, False, False, 0)
        self.show_all_btn = Gtk.CheckButton(label="Show all settings")
        self.show_all_btn.set_active(self.s["show_all_settings"])
        self.show_all_btn.connect("toggled", self._on_show_all)
        top.pack_end(self.show_all_btn, False, False, 0)
        outer.pack_start(top, False, False, 0)

        self.stack = Gtk.Stack()
        self.nb = Gtk.Notebook()
        self.nb.set_scrollable(True)
        self.results_sw, self.results = self._page()
        self.stack.add_named(self.nb, "pages")
        self.stack.add_named(self.results_sw, "search")
        outer.pack_start(self.stack, True, True, 0)

        bottom = Gtk.Box(spacing=8)
        backup = Gtk.MenuButton(label="Backup")
        bm = Gtk.Menu()
        for label, cb in (("Save to file...", self._backup_save), ("Load from file...", self._backup_load),
                          ("Reset all settings", self._reset_all)):
            mi = Gtk.MenuItem(label=label)
            mi.connect("activate", cb)
            bm.append(mi)
        bm.show_all()
        backup.set_popup(bm)
        bottom.pack_start(backup, False, False, 0)
        self.status = Gtk.Label(xalign=0)
        self.status.set_ellipsize(Pango.EllipsizeMode.END)
        bottom.pack_start(self.status, True, True, 0)
        for label, cb in (("Apply", self._apply), ("Cancel", lambda *_: self.close()), ("OK", self._ok)):
            b = Gtk.Button(label=label)
            b.set_size_request(86, -1)
            b.connect("clicked", cb)
            bottom.pack_end(b, False, False, 0)
            if label == "OK":
                b.get_style_context().add_class("suggested-action")
        outer.pack_start(bottom, False, False, 0)
        about = Gtk.Label(xalign=0)
        about.set_markup("<small>Winnux Start Menu %s</small>" % VERSION)
        about.get_style_context().add_class("dim-label")
        outer.pack_start(about, False, False, 0)
        self._build_pages()

    # --------------------------------------------------------------- values

    def _get(self, key):
        v = self.s
        for part in key.split("."):
            v = v[part]
        return v

    def _set(self, key, value):
        parts = key.split(".")
        d = self.s
        for part in parts[:-1]:
            d = d[part]
        d[parts[-1]] = value
        if key == "controls.super":
            # "The desktop's own menu" for the Windows key means: leave the key alone.
            self.s["super_key"] = "desktop" if value == "desktop" else "startmenu"

    # --------------------------------------------------------------- pages

    def _page(self):
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        for side in ("start", "end", "top", "bottom"):
            getattr(box, "set_margin_" + side)(12)
        sw = Gtk.ScrolledWindow()
        sw.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        sw.add(box)
        return sw, box

    def _build_pages(self, keep=None):
        keep = keep if keep is not None else self._current_page_id()
        for child in self.nb.get_children():
            self.nb.remove(child)
            child.destroy()
        show_all = self.s["show_all_settings"]
        row_pages = {p[0]: p for p in PAGES}
        self._page_ids = []
        for pid in ORDER:
            if pid in CUSTOM_PAGES:
                title, advanced, _kw = CUSTOM_PAGES[pid]
                if advanced and not show_all:
                    continue
                sw, box = self._page()
                getattr(self, "_page_" + pid)(box)
            else:
                _pid, title, advanced, rows = row_pages[pid]
                if advanced and not show_all:
                    continue
                sw, box = self._page()
                grid = Gtk.Grid(column_spacing=12, row_spacing=8)
                for i, row in enumerate(rows):
                    self._row(grid, i, row)
                box.pack_start(grid, False, False, 0)
                extra = getattr(self, "_extra_" + pid, None)
                if extra:
                    extra(box)
            self.nb.append_page(sw, Gtk.Label(label=title))
            self._page_ids.append(pid)
        self.nb.show_all()
        if keep in self._page_ids:
            self.nb.set_current_page(self._page_ids.index(keep))

    def _current_page_id(self):
        n = self.nb.get_current_page()
        ids = getattr(self, "_page_ids", [])
        return ids[n] if 0 <= n < len(ids) else None

    def _row(self, grid, i, row):
        kind, key, label, extra = row
        if kind == "check":
            c = Gtk.CheckButton(label=label)
            c.set_active(bool(self._get(key)))
            c.connect("toggled", lambda w, k=key: self._set(k, w.get_active()))
            grid.attach(c, 0, i, 2, 1)
            return c
        grid.attach(Gtk.Label(label=label, xalign=0), 0, i, 1, 1)
        if kind == "spin":
            lo, hi, step = extra
            w = Gtk.SpinButton.new_with_range(lo, hi, step)
            w.set_value(self._get(key))
            w.connect("value-changed", lambda w, k=key: self._set(k, int(w.get_value())))
        elif kind == "combo":
            w = Gtk.ComboBoxText()
            for value, text in extra:
                w.append(str(value), text)
            w.set_active_id(str(self._get(key)))
            conv = int if isinstance(extra[0][0], int) else str
            w.connect("changed", lambda w, k=key, c=conv: w.get_active_id() and self._set(k, c(w.get_active_id())))
        elif kind == "entry":
            w = Gtk.Entry()
            w.set_text(self._get(key))
            w.set_hexpand(True)
            w.connect("changed", lambda w, k=key: self._set(k, w.get_text()))
        else:
            raise ValueError(kind)
        grid.attach(w, 1, i, 1, 1)
        return w

    def _extra_controls(self, box):
        de = integrate.desktop()
        note = {
            "gnome": "GNOME: clicks and resting the pointer come from the Start button in the top bar. "
                     "The hot corner is the top-left corner (GNOME's own hot corner is switched off while it "
                     "is in use). Shift + Windows key can't be taken over on GNOME. \"The desktop's own menu\" "
                     "opens the Activities overview.",
            "cinnamon": "Cinnamon: clicks and resting the pointer come from the Start button on your panel. "
                        "For the hot corner, set a Cinnamon hot corner to run the command  "
                        "winnux-startmenu --toggle --input hot_corner.",
            "kde": "KDE Plasma: the Meta key opens this menu; for clicks, add a launcher for "
                   "winnux-startmenu --toggle --input click to your panel.",
            "xfce": "XFCE: the Windows key and Shift + Windows key are keyboard shortcuts; for clicks, "
                    "add a launcher for  winnux-startmenu --toggle --input click.",
        }.get(de, "On this desktop, add shortcuts or launchers for  winnux-startmenu --toggle --input <name>  "
                  "with click, shift_click, middle_click, super, shift_super, hover or hot_corner.")
        box.pack_start(_note(note), False, False, 0)

    def _extra_sounds(self, box):
        import shutil
        if not shutil.which("canberra-gtk-play"):
            box.pack_start(_note("Sounds need the canberra-gtk-play program (package "
                                 "gnome-session-canberra or libcanberra-gtk3-module)."), False, False, 0)

    # --- Start Menu Style

    def _page_style(self, box):
        grid = Gtk.Grid(column_spacing=14, row_spacing=12)
        group = None
        for i, (style, title, desc) in enumerate(STYLE_INFO):
            rb = Gtk.RadioButton.new_with_label_from_widget(group, "")
            group = group or rb
            lbl = rb.get_child()
            lbl.set_markup("<b>%s</b>\n%s" % (GLib.markup_escape_text(title), GLib.markup_escape_text(desc)))
            lbl.set_line_wrap(True)
            lbl.set_max_width_chars(46)
            rb.set_active(self.s["style"] == style)
            rb.connect("toggled", self._style_toggled, style)
            prev = Gtk.DrawingArea()
            prev.set_size_request(120, 92)
            prev.connect("draw", self._draw_preview, style)
            grid.attach(prev, 0, i, 1, 1)
            grid.attach(rb, 1, i, 1, 1)
        box.pack_start(_frame("Choose the style of the Start menu", grid), False, False, 0)

        g = Gtk.Grid(column_spacing=12, row_spacing=8)
        group = None
        self._btn_radios = {}
        for i, (style, title) in enumerate(BUTTON_INFO):
            rb = Gtk.RadioButton.new_with_label_from_widget(group, title)
            group = group or rb
            rb.set_active(self.s["button_style"] == style)
            rb.connect("toggled", lambda w, st=style: w.get_active() and self._set("button_style", st))
            img = Gtk.Image()
            path = button_image(style, self.s["button_image"])
            if path:
                try:
                    from gi.repository import GdkPixbuf
                    img.set_from_pixbuf(GdkPixbuf.Pixbuf.new_from_file_at_scale(path, 28, 28, True))
                except GLib.Error:
                    pass
            hb = Gtk.Box(spacing=6)
            hb.pack_start(img, False, False, 0)
            hb.pack_start(rb, False, False, 0)
            g.attach(hb, i % 3, i // 3, 1, 1)
        chooser = Gtk.FileChooserButton(title="Choose a button image")
        flt = Gtk.FileFilter()
        flt.set_name("Images")
        flt.add_pixbuf_formats()
        chooser.add_filter(flt)
        if self.s["button_image"]:
            chooser.set_filename(self.s["button_image"])
        chooser.connect("file-set", lambda w: (self._set("button_image", w.get_filename() or ""),
                                               self._set("button_style", "custom")))
        g.attach(Gtk.Label(label="Custom image:", xalign=0), 0, 2, 1, 1)
        g.attach(chooser, 1, 2, 2, 1)
        txt = Gtk.Entry()
        txt.set_text(self.s["button_text"])
        txt.set_max_length(20)
        txt.connect("changed", lambda w: self._set("button_text", w.get_text()))
        g.attach(Gtk.Label(label="Text on the Classic button:", xalign=0), 0, 3, 1, 1)
        g.attach(txt, 1, 3, 2, 1)
        sb = Gtk.CheckButton(label="Show the Start button in the GNOME top bar")
        sb.set_active(self.s["start_button"])
        sb.connect("toggled", lambda w: self._set("start_button", w.get_active()))
        g.attach(sb, 0, 4, 3, 1)
        box.pack_start(_frame("Start button", g), False, False, 0)
        box.pack_start(_note("The Start button is drawn by the GNOME Shell extension or the Cinnamon "
                             "applet; on other desktops add a launcher for  winnux-startmenu --toggle."),
                       False, False, 0)

    def _style_toggled(self, rb, style):
        if rb.get_active() and self.s["style"] != style:
            self._set("style", style)
            self.items_style = style
            GLib.idle_add(self._build_pages)     # the Skin and Customize pages follow the style

    def _draw_preview(self, area, cr, style):
        w, h = area.get_allocated_width(), area.get_allocated_height()
        acc = theme._rgb(self.s["accent"])
        acc = tuple(c / 255.0 for c in acc)
        cr.set_source_rgb(0.18, 0.18, 0.18)
        cr.rectangle(0, 0, w, h)
        cr.fill()
        if style == "win7":
            cr.set_source_rgb(0.12, 0.12, 0.12)
            cr.rectangle(2, 2, w * 0.62, h - 4)
            cr.fill()
            for i in range(6):
                cr.set_source_rgb(0.75, 0.75, 0.75)
                cr.rectangle(8, 8 + i * 11, w * 0.62 - 20 - (i % 3) * 8, 4)
                cr.fill()
            cr.set_source_rgb(0.95, 0.95, 0.95)
            cr.rectangle(6, h - 16, w * 0.62 - 10, 10)
            cr.fill()
            for i in range(6):
                cr.set_source_rgb(0.85, 0.85, 0.85)
                cr.rectangle(w * 0.66, 10 + i * 11, w * 0.28, 4)
                cr.fill()
            cr.set_source_rgb(*acc)
            cr.rectangle(w * 0.70, h - 16, w * 0.26, 10)
            cr.fill()
            return False
        cr.set_source_rgb(*acc)
        cr.rectangle(0, 0, 14, h)
        cr.fill()
        cols = 2 if style == "classic2" else 1
        cw = (w - 18) / cols
        for c in range(cols):
            x0 = 18 + c * cw
            if c:
                cr.set_source_rgb(0.26, 0.26, 0.26)
                cr.rectangle(x0 - 3, 0, cw + 3, h)
                cr.fill()
            for i in range(7):
                cr.set_source_rgb(0.85, 0.85, 0.85)
                cr.rectangle(x0 + 2, 6 + i * 11, 7, 7)
                cr.fill()
                cr.rectangle(x0 + 12, 8 + i * 11, cw - 26 - (i % 2) * 6, 3)
                cr.fill()
                if i in (0, 1, 2) and c == cols - 1 or (cols == 2 and c == 0 and i == 3):
                    cr.move_to(x0 + cw - 8, 7 + i * 11)
                    cr.line_to(x0 + cw - 4, 9.5 + i * 11)
                    cr.line_to(x0 + cw - 8, 12 + i * 11)
                    cr.fill()
        cr.set_source_rgb(0.95, 0.95, 0.95)
        cr.rectangle(20, h - 13, cw - 6, 9)
        cr.fill()
        return False

    # --- Skin

    def _page_skin(self, box):
        style = self.s["style"]
        key = config.skin_key(style)
        which = "Windows 7 style" if style == "win7" else "Classic styles"
        g = Gtk.Grid(column_spacing=12, row_spacing=8)
        g.attach(Gtk.Label(label="Skin for the %s:" % which, xalign=0), 0, 0, 1, 1)
        combo = Gtk.ComboBoxText()
        for sk in config.SKINS:
            combo.append(sk, theme.SKIN_LABELS[sk])
        combo.set_active_id(self.s[key])
        g.attach(combo, 1, 0, 1, 1)
        self._skin_opts = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        g.attach(self._skin_opts, 0, 1, 2, 1)
        combo.connect("changed", lambda w: (self._set(key, w.get_active_id()), self._fill_skin_opts(w.get_active_id())))
        self._fill_skin_opts(self.s[key])
        box.pack_start(_frame("Skin", g), False, False, 0)
        other = "classic_skin" if key == "skin" else "skin"
        box.pack_start(_note("The %s use the %s skin; choose that style first to change it." % (
            "Classic styles" if other == "classic_skin" else "Windows 7 style",
            theme.SKIN_LABELS[self.s[other]])), False, False, 0)

        g = Gtk.Grid(column_spacing=12, row_spacing=8)
        self._row(g, 0, ("combo", "theme", "Colour (Windows 10 skin):", (("dark", "Dark"), ("light", "Light"))))
        g.attach(Gtk.Label(label="Accent colour:", xalign=0), 0, 1, 1, 1)
        acc = Gtk.ColorButton()
        rgba = Gdk.RGBA()
        rgba.parse(self.s["accent"])
        acc.set_rgba(rgba)
        acc.connect("color-set", self._accent_set)
        g.attach(acc, 1, 1, 1, 1)
        self._row(g, 2, ("check", "transparency", "Transparency effects", None))
        self._row(g, 3, ("spin", "opacity", "Opacity when transparent (percent):", (50, 100, 1)))
        box.pack_start(_frame("Colours", g), False, False, 0)

    def _fill_skin_opts(self, skin):
        for c in self._skin_opts.get_children():
            c.destroy()
        opts = config.SKIN_OPTIONS.get(skin, {})
        if not opts:
            self._skin_opts.pack_start(_note("This skin has no options of its own."), False, False, 0)
        for o in opts:
            c = Gtk.CheckButton(label=theme.SKIN_OPTION_LABELS.get(o, o))
            c.set_active(self.s["skin_options"][skin][o])
            c.connect("toggled", lambda w, k="skin_options.%s.%s" % (skin, o): self._set(k, w.get_active()))
            self._skin_opts.pack_start(c, False, False, 0)
        self._skin_opts.show_all()

    def _accent_set(self, btn):
        c = btn.get_rgba()
        self._set("accent", "#%02x%02x%02x" % (int(c.red * 255), int(c.green * 255), int(c.blue * 255)))

    # --- Customize Start Menu

    def _page_items(self, box):
        head = Gtk.Box(spacing=8)
        head.pack_start(Gtk.Label(label="Menu items of the", xalign=0), False, False, 0)
        which = Gtk.ComboBoxText()
        for style, title, _d in STYLE_INFO:
            which.append(style, title)
        which.set_active_id(self.items_style)
        which.connect("changed", lambda w: self._load_items(w.get_active_id()))
        head.pack_start(which, False, False, 0)
        box.pack_start(head, False, False, 0)

        self.store = Gtk.TreeStore(GObject.TYPE_PYOBJECT, str, str, Gio.Icon)
        self.tree = Gtk.TreeView(model=self.store)
        self.tree.set_headers_visible(True)
        col = Gtk.TreeViewColumn("Item")
        pix = Gtk.CellRendererPixbuf()
        txt = Gtk.CellRendererText()
        col.pack_start(pix, False)
        col.pack_start(txt, True)
        col.add_attribute(pix, "gicon", 3)
        col.add_attribute(txt, "text", 1)
        col.set_expand(True)
        self.tree.append_column(col)
        self.tree.append_column(Gtk.TreeViewColumn("Display", Gtk.CellRendererText(), text=2))
        self.tree.connect("row-activated", lambda *_: self._edit_item())
        sw = Gtk.ScrolledWindow()
        sw.set_shadow_type(Gtk.ShadowType.IN)
        sw.set_min_content_height(330)
        sw.add(self.tree)

        body = Gtk.Box(spacing=8)
        body.pack_start(sw, True, True, 0)
        side = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        self.add_btn = Gtk.MenuButton(label="Add")
        side.pack_start(self.add_btn, False, False, 0)
        for label, cb in (("Edit...", self._edit_item), ("Remove", self._remove_item),
                          ("Move Up", lambda *_: self._move_item(-1)),
                          ("Move Down", lambda *_: self._move_item(1)),
                          ("Reset List", self._reset_items)):
            b = Gtk.Button(label=label)
            b.connect("clicked", lambda _b, f=cb: f())
            side.pack_start(b, False, False, 0)
        body.pack_start(side, False, False, 0)
        box.pack_start(body, True, True, 0)
        box.pack_start(_note("Double-click an item to change how it is displayed, its name or icon. "
                             "Custom items run a command, open a file, folder or web address, or start a "
                             "program by its .desktop name; shown as a menu, they hold the items you add "
                             "inside them (or list their folder). A column break starts the second "
                             "column of \"Classic with two columns\"."), False, False, 0)
        self._load_items(self.items_style)

    def _load_items(self, style):
        self.items_style = style
        self.store.clear()

        def add(parent, items):
            for it in items:
                itr = self.store.append(parent, self._item_row(it))
                if it.get("children"):
                    add(itr, it["children"])
        add(None, self.s[config.items_key(style)])
        self.tree.expand_all()
        self._fill_add_menu()

    def _item_row(self, it):
        id_ = it["id"]
        if id_ == "separator":
            name, icon = "--------  Separator  --------", None
        elif id_ == "column_break":
            name, icon = "========  Column break  ========", None
        elif id_ == "custom":
            name, icon = it.get("label", "New item"), it.get("icon") or (
                "folder" if it.get("children") else "application-x-executable")
        else:
            p = places.place_for(id_)
            name = it.get("label") or places.builtin_label(id_)
            icon = it.get("icon") or (p.icon if p else "image-missing")
            if p is None:
                name += "  (not on this computer)"
        if id_ in ("separator", "column_break"):
            mode = "Don't display this item" if it["mode"] == "hidden" else ""
        else:
            labels = LIST_MODE_LABELS if id_ in ("pinned", "recent_programs") else MODE_LABELS
            mode = labels[it["mode"]]
        from .widgets import gicon
        return [dict(it), name, mode, gicon(icon) if icon else None]

    def _serialize(self, parent=None):
        out = []
        itr = self.store.iter_children(parent)
        while itr is not None:
            it = dict(self.store[itr][0])
            it.pop("children", None)
            kids = self._serialize(itr)
            if kids:
                it["children"] = kids
            out.append(it)
            itr = self.store.iter_next(itr)
        return out

    def _items_changed(self, select_path=None):
        items = config.validate_items(self._serialize(), self.items_style)
        self.s[config.items_key(self.items_style)] = items
        self._load_items(self.items_style)
        if select_path is not None:
            try:
                self.tree.get_selection().select_path(select_path)
                self.tree.scroll_to_cell(select_path, None, False, 0, 0)
            except (TypeError, ValueError):
                pass

    def _selected(self):
        model, itr = self.tree.get_selection().get_selected()
        return itr

    def _fill_add_menu(self):
        menu = Gtk.Menu()
        present = {it["id"] for it in self.s[config.items_key(self.items_style)]}
        allowed = list(config.PLACES)
        if self.items_style != "win7":
            allowed += list(config.CLASSIC_ONLY)
        for label, kind in (("Custom item", "custom"), ("Custom submenu", "custom_menu"),
                            ("Separator", "separator")):
            mi = Gtk.MenuItem(label=label)
            mi.connect("activate", lambda _m, k=kind: self._add_item(k))
            menu.append(mi)
        if self.items_style == "classic2":
            mi = Gtk.MenuItem(label="Column break")
            mi.connect("activate", lambda _m: self._add_item("column_break"))
            menu.append(mi)
        missing = [k for k in allowed if k not in present]
        if missing:
            menu.append(Gtk.SeparatorMenuItem())
            for k in missing:
                mi = Gtk.MenuItem(label=places.builtin_label(k))
                mi.connect("activate", lambda _m, k=k: self._add_item(k))
                menu.append(mi)
        menu.show_all()
        self.add_btn.set_popup(menu)

    def _add_item(self, kind):
        if kind == "custom":
            it = {"id": "custom", "mode": "link", "label": "New item", "command": ""}
        elif kind == "custom_menu":
            it = {"id": "custom", "mode": "menu", "label": "New submenu"}
        elif kind in ("separator", "column_break"):
            it = {"id": kind, "mode": "link"}
        else:
            it = {"id": kind, "mode": "menu" if kind in config.MENU_ONLY else "link"}
        sel = self._selected()
        if sel is not None and self.store[sel][0]["id"] == "custom" and self.store[sel][0]["mode"] == "menu" \
                and kind in ("custom", "custom_menu", "separator"):
            itr = self.store.append(sel, self._item_row(it))       # into the selected submenu
        elif sel is not None:
            itr = self.store.insert_after(self.store.iter_parent(sel), sel, self._item_row(it))
        else:
            itr = self.store.append(None, self._item_row(it))
        path = self.store.get_path(itr)
        self._items_changed(path)
        if kind in ("custom", "custom_menu"):
            self._edit_item()

    def _remove_item(self):
        sel = self._selected()
        if sel is None:
            return
        path = self.store.get_path(sel)
        self.store.remove(sel)
        self._items_changed(path if self.store.get_iter_first() else None)

    def _move_item(self, delta):
        sel = self._selected()
        if sel is None:
            return
        other = self.store.iter_previous(sel) if delta < 0 else self.store.iter_next(sel)
        if other is None:
            return
        self.store.swap(sel, other)
        self._items_changed(self.store.get_path(sel))

    def _reset_items(self):
        self.s[config.items_key(self.items_style)] = [dict(i) for i in config.DEFAULT_ITEMS[self.items_style]]
        self._load_items(self.items_style)

    def _edit_item(self):
        sel = self._selected()
        if sel is None:
            return
        it = dict(self.store[sel][0])
        id_ = it["id"]
        if id_ in ("separator", "column_break"):
            it["mode"] = "hidden" if it["mode"] != "hidden" else "link"
            self.store[sel][0] = it
            self._items_changed(self.store.get_path(sel))
            return
        d = Gtk.Dialog(title="Edit Menu Item", transient_for=self, modal=True)
        d.add_buttons("Cancel", Gtk.ResponseType.CANCEL, "OK", Gtk.ResponseType.OK)
        d.set_default_response(Gtk.ResponseType.OK)
        g = Gtk.Grid(column_spacing=10, row_spacing=8)
        for side in ("start", "end", "top", "bottom"):
            getattr(g, "set_margin_" + side)(12)
        d.get_content_area().add(g)
        r = 0
        g.attach(Gtk.Label(label="Display:", xalign=0), 0, r, 1, 1)
        mode = Gtk.ComboBoxText()
        labels = LIST_MODE_LABELS if id_ in ("pinned", "recent_programs") else MODE_LABELS
        for m in ("link", "menu", "hidden"):
            if m == "menu" and id_ != "custom" and id_ not in config.MENU_CAPABLE:
                continue
            if m == "link" and id_ in config.MENU_ONLY:
                continue
            mode.append(m, labels[m])
        mode.set_active_id(it["mode"])
        g.attach(mode, 1, r, 2, 1)
        r += 1
        fields = {}
        rows = [("label", "Name:"), ("icon", "Icon (name or file):"), ("tip", "Info tip:")]
        if id_ == "custom":
            rows.insert(1, ("command", "Command, file, folder or address:"))
        for key, text in rows:
            g.attach(Gtk.Label(label=text, xalign=0), 0, r, 1, 1)
            e = Gtk.Entry()
            e.set_text(it.get(key, ""))
            e.set_width_chars(40)
            e.set_activates_default(True)
            if key == "label" and id_ != "custom":
                e.set_placeholder_text(places.builtin_label(id_))
            g.attach(e, 1, r, 1, 1)
            if key in ("command", "icon"):
                b = Gtk.Button(label="Browse...")
                b.connect("clicked", self._browse, e, key == "command")
                g.attach(b, 2, r, 1, 1)
            fields[key] = e
            r += 1
        d.show_all()
        resp = d.run()
        if resp == Gtk.ResponseType.OK:
            it["mode"] = mode.get_active_id() or it["mode"]
            for key, e in fields.items():
                v = e.get_text().strip()
                if v:
                    it[key] = v
                else:
                    it.pop(key, None)
            if id_ == "custom" and not it.get("label"):
                it["label"] = "New item"
            self.store[sel][0] = it
            self._items_changed(self.store.get_path(sel))
        d.destroy()

    def _browse(self, _b, entry, folders):
        dlg = Gtk.FileChooserNative.new("Choose a file", self, Gtk.FileChooserAction.OPEN, None, None)
        if dlg.run() == Gtk.ResponseType.ACCEPT:
            entry.set_text(dlg.get_filename() or "")
        dlg.destroy()

    # --- Reset

    def _page_reset(self, box):
        for label, desc, cb in (
                ("Clear recent programs", "Empties the list of frequently used programs.", self._clear_recent),
                ("Reset pinned programs", "Removes every program pinned to the Start menu.", self._clear_pins),
                ("Clear Jump Lists", "Removes pinned and hidden Jump List items.", self._clear_jump),
                ("Restore default settings", "Puts every setting back to its default.", self._reset_all)):
            row = Gtk.Box(spacing=12)
            b = Gtk.Button(label=label)
            b.set_size_request(200, -1)
            b.connect("clicked", lambda _b, f=cb: f())
            row.pack_start(b, False, False, 0)
            d = Gtk.Label(label=desc, xalign=0)
            d.set_line_wrap(True)
            row.pack_start(d, True, True, 0)
            box.pack_start(row, False, False, 0)

    # --------------------------------------------------------------- search

    def _on_search(self, entry):
        q = entry.get_text().strip().lower()
        if not q:
            self.stack.set_visible_child_name("pages")
            self._build_pages()
            return
        for c in self.results.get_children():
            c.destroy()
        words = q.split()
        found = 0
        titles = {p[0]: p[1] for p in PAGES}
        titles.update({k: v[0] for k, v in CUSTOM_PAGES.items()})
        for pid, title, advanced, rows in PAGES:
            hits = [r for r in rows if all(w in (r[2] + " " + title).lower() for w in words)]
            if not hits:
                continue
            grid = Gtk.Grid(column_spacing=12, row_spacing=8)
            for i, r in enumerate(hits):
                self._row(grid, i, r)
            self.results.pack_start(_frame(title, grid), False, False, 0)
            found += len(hits)
        for pid, (title, advanced, kw) in CUSTOM_PAGES.items():
            if all(w in (title + " " + kw).lower() for w in words):
                b = Gtk.Button(label="Open the \"%s\" page" % title)
                b.set_halign(Gtk.Align.START)
                b.connect("clicked", self._goto_page, pid)
                self.results.pack_start(b, False, False, 0)
                found += 1
        if not found:
            self.results.pack_start(_note("No settings match \"%s\"." % q), False, False, 0)
        self.results.show_all()
        self.stack.set_visible_child_name("search")

    def _goto_page(self, _b, pid):
        self.search.set_text("")          # rebuilds the pages
        if pid in self._page_ids:
            self.nb.set_current_page(self._page_ids.index(pid))

    def _on_show_all(self, btn):
        self.s["show_all_settings"] = btn.get_active()
        if not self.search.get_text():
            self._build_pages()

    # --------------------------------------------------------------- actions

    def _apply(self, *_):
        self.s = config.validate(self.s, config.base_defaults())
        try:
            config.save(self.s)
        except OSError as e:
            self.status.set_text("Couldn't save the settings: %s" % (e.strerror or e))
            return False
        _notify_menu()
        self.status.set_text("Settings saved.")
        return True

    def _ok(self, *_):
        if self._apply():       # (stays open to show why it couldn't save)
            self.close()

    def _confirm(self, text):
        d = Gtk.MessageDialog(transient_for=self, modal=True, message_type=Gtk.MessageType.QUESTION,
                              buttons=Gtk.ButtonsType.YES_NO, text=text)
        r = d.run()
        d.destroy()
        return r == Gtk.ResponseType.YES

    def _clear_recent(self):
        if self._confirm("Clear the list of recently opened programs?"):
            config.State().clear_recent()
            self.status.set_text("Recent programs cleared.")
            _notify_menu()

    def _clear_pins(self):
        if self._confirm("Unpin every program from the Start menu?"):
            st = config.State()
            st.pinned = []
            st.save()
            self.status.set_text("Pinned programs removed.")
            _notify_menu()

    def _clear_jump(self):
        st = config.State()
        st.jump_pins, st.jump_hidden = {}, set()
        st.save()
        self.status.set_text("Jump Lists cleared.")
        _notify_menu()

    def _reset_all(self, *_):
        if self._confirm("Put every Start menu setting back to its default?\n"
                         "(Nothing changes until you press OK or Apply.)"):
            keep = self.s["show_all_settings"]
            self.s = config.base_defaults()
            self.s["show_all_settings"] = keep
            self.items_style = self.s["style"]
            self._build_pages()
            self.status.set_text("Default settings restored. Press OK to keep them.")

    def _backup_save(self, *_):
        dlg = Gtk.FileChooserNative.new("Save Start Menu Settings", self, Gtk.FileChooserAction.SAVE, None, None)
        dlg.set_current_name("winnux-startmenu-settings.json")
        dlg.set_do_overwrite_confirmation(True)
        if dlg.run() == Gtk.ResponseType.ACCEPT:
            path = dlg.get_filename()
            try:
                config.export_to(path, self.s)
                self.status.set_text("Settings saved to %s." % os.path.basename(path))
            except OSError as e:
                self.status.set_text("Could not save: %s" % (e.strerror or e))
        dlg.destroy()

    def _backup_load(self, *_):
        dlg = Gtk.FileChooserNative.new("Load Start Menu Settings", self, Gtk.FileChooserAction.OPEN, None, None)
        flt = Gtk.FileFilter()
        flt.set_name("Settings files")
        flt.add_pattern("*.json")
        dlg.add_filter(flt)
        if dlg.run() == Gtk.ResponseType.ACCEPT:
            try:
                self.s = config.import_from(dlg.get_filename())
                self.items_style = self.s["style"]
                self.show_all_btn.set_active(self.s["show_all_settings"])
                self._build_pages()
                self.status.set_text("Settings loaded. Press OK to use them.")
            except ValueError as e:
                self.status.set_text(str(e))
        dlg.destroy()


def _notify_menu():
    """The menu watches settings.json; state.json changes need an explicit reload."""
    try:
        bus = Gio.bus_get_sync(Gio.BusType.SESSION, None)
        bus.call_sync(BUS_NAME, OBJECT_PATH, INTERFACE, "Reload", None, None,
                      Gio.DBusCallFlags.NO_AUTO_START, 1500, None)
    except GLib.Error:
        pass


class SettingsApp(Gtk.Application):
    def __init__(self, page=None, search=None):
        super().__init__(application_id="org.winnux.StartMenu.Settings")
        self.page, self.search = page, search

    def do_activate(self):
        win = self.get_active_window() or SettingsWindow(self)
        win.show_all()
        if self.page:
            if self.page in CUSTOM_PAGES or any(p[0] == self.page and p[2] for p in PAGES):
                win.show_all_btn.set_active(True) if self.page not in win._page_ids else None
            if self.page in win._page_ids:
                win.nb.set_current_page(win._page_ids.index(self.page))
        if self.search:
            win.search.set_text(self.search)
        win.present()


def main():
    """winnux-startmenu-settings [--page style|basic|skin|items|controls|look|behaviour|search|sounds|reset]
                                 [--search TEXT]"""
    page = search = None
    args = sys.argv[1:]
    for i, a in enumerate(args):
        if a == "--page" and i + 1 < len(args):
            page = args[i + 1]
        elif a == "--search" and i + 1 < len(args):
            search = args[i + 1]
    return SettingsApp(page, search).run(sys.argv[:1])

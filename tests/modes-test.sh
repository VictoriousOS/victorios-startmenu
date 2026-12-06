#!/bin/sh
# Every operation mode, exercised: each style in each skin (with every skin option),
# every menu item in every display mode, custom items of every kind, every input with
# every action, the search box modes, recent-program orders, animations, sort orders,
# power button actions and every screen edge. Runs the menu service in-process on a
# virtual X display. Needs root and apt (throwaway container).
#   sh tests/modes-test.sh dist/winnux-startmenu_*_all.deb
set -eu
DEB=$1
case "$DEB" in /*|./*) ;; *) DEB=./$DEB ;; esac
export DEBIAN_FRONTEND=noninteractive
fail() { echo "FAIL: $*" >&2; exit 1; }

if ! command -v Xvfb >/dev/null 2>&1 || ! command -v xdotool >/dev/null 2>&1; then
    apt-get update -qq >/dev/null
    apt-get install -y -qq xvfb xdotool dbus-x11 fonts-dejavu-core adwaita-icon-theme gnome-calculator xterm \
        gnome-menus gir1.2-gmenu-3.0 python3-gi-cairo libgtk-3-bin >/tmp/apt-extra.log 2>&1 \
        || { tail -30 /tmp/apt-extra.log; fail "extra packages"; }
fi
apt-get install -y -qq --reinstall "$DEB" >/tmp/apt.log 2>&1 || { tail -40 /tmp/apt.log; fail "apt install"; }

id modes >/dev/null 2>&1 || useradd -m -c "Mode Tester" modes
H=/home/modes
mkdir -p "$H/Documents/Sub" "$H/Pictures" "$H/Music" "$H/Downloads" "$H/Videos" "$H/.config/gtk-3.0"
printf 'x\n' > "$H/Documents/a.txt"
printf 'file://%s/Documents Docs\n' "$H" > "$H/.config/gtk-3.0/bookmarks"
printf 'XDG_DOCUMENTS_DIR="$HOME/Documents"\nXDG_PICTURES_DIR="$HOME/Pictures"\nXDG_MUSIC_DIR="$HOME/Music"\nXDG_VIDEOS_DIR="$HOME/Videos"\nXDG_DOWNLOAD_DIR="$HOME/Downloads"\n' \
    > "$H/.config/user-dirs.dirs"
chown -R modes:modes "$H"

cat > /tmp/modes.py <<'PY'
import sys, time
sys.path.insert(0, "/usr/lib/winnux-startmenu")
import gi
gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
from gi.repository import Gdk, GLib, Gtk
from winnux_startmenu import config, entries, places, service
from winnux_startmenu.widgets import Row

checks, failures = [0], []


def check(name, cond, info=""):
    checks[0] += 1
    if not cond:
        failures.append("%s %s" % (name, info))


def pump(t=0.05):
    end = time.monotonic() + t
    while time.monotonic() < end or Gtk.events_pending():
        Gtk.main_iteration_do(False)
        if not Gtk.events_pending():
            time.sleep(0.005)


app = service.StartMenuApp({"action": "background"})
app.register(None)
cat = app.catalog
calc = cat.resolve(["org.gnome.Calculator", "gnome-calculator"])
xterm = cat.resolve(["debian-xterm", "xterm"])
assert calc and xterm, sorted(cat.apps)[:10]
app.state.pinned = [calc.id]
app.state.usage = {}
app.state.save()


def use(**kw):
    app.hide_menu()
    pump(0.4)          # past "recently hidden"
    app.settings = config.validate(kw)
    for m in app.menus.values():
        m.apply_settings()


def show(style, anchor=None):
    app.show_menu(anchor, style)
    pump(0.25)
    return app.menus[style]


def rows(lb):
    return [r for r in lb.get_children() if isinstance(r, Row)]


def root_rows(m):
    return rows(m.main_list) + (rows(m.places_list) if m.places_list is not m.main_list else [])


# 1. Every style in every skin, skin option and colour.
for style in config.STYLES:
    for skin in config.SKINS:
        for opt in (True, False):
            for colour in ("dark", "light"):
                use(style=style, skin=skin, classic_skin=skin, theme=colour, font_size=0 if opt else 11,
                    skin_options={k: {o: opt for o in v} for k, v in config.SKIN_OPTIONS.items()})
                m = show(style)
                check("visible %s/%s" % (style, skin), m.get_visible())
                check("only one menu %s" % style, sum(x.get_visible() for x in app.menus.values()) == 1)
                check("skin class %s/%s" % (style, skin), m.get_style_context().has_class("skin-" + skin))

# 2. Every built-in item in every display mode, in each style.
for style in config.STYLES:
    allowed = list(config.PLACES) + ([] if style == "win7" else list(config.CLASSIC_ONLY))
    for key in allowed:
        for mode in ("link", "menu", "hidden"):
            raw = [{"id": key, "mode": mode}]
            items = config.validate_items(raw, style)
            use(style=style, **{config.items_key(style): items})
            m = show(style)
            real_mode = items[0]["mode"]
            p = places.place_for(key)
            if style == "win7":
                got = [r for r in rows(m.places_list) if r.obj.key == key]
            else:
                got = [r for r in root_rows(m) if r.kind == "place" and r.obj.key == key]
                if key in ("pinned", "recent_programs") and real_mode == "link":
                    got = [r for r in root_rows(m) if r.kind == "app"]
            if real_mode == "hidden" or p is None or (key == "recent_programs" and real_mode == "link"):
                if real_mode == "hidden":
                    check("hidden %s/%s" % (style, key), not got)
                continue
            check("shown %s/%s/%s" % (style, key, real_mode), bool(got), [r.obj for r in root_rows(m)])
            if not got:
                continue
            r = got[0]
            fn = getattr(r, "sub_fn", None)
            if real_mode == "menu" and r.kind == "place":
                check("submenu %s/%s" % (style, key), fn is not None)
                if fn:
                    c = m.open_cascade(r, fn, 0)
                    pump()
                    check("cascade opens %s/%s" % (style, key), c is not None and c.get_visible())
                    kids = [x for x in c.rows() if x.entry is not None and x.entry.sub][:3] if c else []
                    for k in kids:
                        c2 = m.open_cascade(k, k.entry.sub, 1)
                        pump()
                        check("nested %s/%s/%s" % (style, key, k.entry.label), c2 is not None and c2.get_visible())
                    m.close_cascades(0)
            elif real_mode == "link" and r.kind == "place":
                check("link has no submenu %s/%s" % (style, key), not r.has_submenu)

# 3. Custom items of every kind, as links and menus, nested.
home = GLib.get_home_dir()
customs = [
    {"id": "custom", "label": "Prog", "command": "xterm -e true"},
    {"id": "custom", "label": "App", "command": calc.id},
    {"id": "custom", "label": "Folder", "command": home + "/Documents", "mode": "menu"},
    {"id": "custom", "label": "File", "command": home + "/Documents/a.txt"},
    {"id": "custom", "label": "Web", "command": "https://example.org"},
    {"id": "custom", "label": "Sub", "mode": "menu", "children": [
        {"id": "custom", "label": "Inner", "command": "true"}, {"id": "separator"},
        {"id": "custom", "label": "Inner menu", "mode": "menu", "children": [{"id": "custom", "label": "Deep", "command": "true"}]}]},
    {"id": "separator"}, {"id": "column_break"}, {"id": "run"},
]
for style in config.STYLES:
    use(style=style, **{config.items_key(style): customs})
    m = show(style)
    labels = [r.obj.label for r in root_rows(m) if r.kind == "place"]
    for want in ("Prog", "App", "Folder", "File", "Web", "Sub", "Run..."):
        check("custom %s/%s" % (style, want), want in labels, labels)
    for r in root_rows(m):
        if r.kind == "place" and r.obj.label in ("Folder", "Sub"):
            c = m.open_cascade(r, r.sub_fn, 0)
            pump()
            check("custom submenu %s/%s" % (style, r.obj.label), c is not None and len(c.rows()) > 0)
            if r.obj.label == "Sub":
                deep = [x for x in c.rows() if x.entry.label == "Inner menu"]
                check("nested custom %s" % style, bool(deep))
                if deep:
                    check("nested custom opens %s" % style, m.open_cascade(deep[0], deep[0].entry.sub, 1) is not None)
            m.close_cascades(0)
    if style == "classic2":
        check("column break", any(r.obj.label == "Run..." for r in rows(m.places_list)))

# 4. Every input with every action, from every style.
for base in config.STYLES:
    for input_ in config.INPUTS:
        for action in config.ACTIONS:
            for ap in (("inline", "cascade") if action == "all_programs" and base == "win7" else ("inline",)):
                use(style=base, all_programs=ap, controls={input_: action})
                res = app.activate(None, input_)
                pump(0.3)
                vis = app.visible_menu()
                tag = "%s/%s/%s/%s" % (base, input_, action, ap)
                if action == "nothing":
                    check("nothing " + tag, res == "nothing" and vis is None, res)
                elif action == "desktop":
                    check("desktop " + tag, res in ("desktop", "desktop-done") and vis is None, res)
                else:
                    want = base if action in ("menu", "all_programs") else action
                    check("shown " + tag, res == "shown" and vis is app.menus.get(want), (res, vis))
                    if action == "all_programs" and vis is not None:
                        if want == "win7" and ap == "inline":
                            check("all programs view " + tag, vis.left_stack.get_visible_child_name() == "all")
                        else:
                            check("programs submenu " + tag, len(vis.cascades) == 1)
                    res2 = app.activate(None, input_)
                    pump(0.1)
                    check("toggle closes " + tag, res2 == "hidden" and app.visible_menu() is None, res2)

# 5. Search box modes.
def key(m, keyval):
    ev = Gdk.Event.new(Gdk.EventType.KEY_PRESS)
    ev.keyval, ev.state, ev.window = keyval, 0, m.get_window()
    return m._on_key(m, ev)

for style in config.STYLES:
    for mode in ("normal", "tab", "hidden"):
        use(style=style, search_box=mode)
        m = show(style)
        check("entry visible %s/%s" % (style, mode), m.entry.get_visible() == (mode != "hidden"))
        focus = m.get_focus()
        check("focus %s/%s" % (style, mode), (focus is m.entry) == (mode == "normal"), focus)
        if mode == "tab":
            key(m, Gdk.KEY_Tab)
            check("tab to search %s" % style, m.get_focus() is m.entry)
        if mode != "normal":
            m.set_focus(None)
            first = [r for r in root_rows(m) if r.label.get_text()][-1]
            ch = first.label.get_text()[0].lower()
            key(m, Gdk.keyval_from_name(ch) if ch.isalpha() else Gdk.KEY_r)
            pump(0.2)
            sel = [lb.get_selected_row() for lb in (m.main_list, m.places_list)]
            ok_sel = any(r is not None and r.label.get_text().lower().startswith(ch) for r in sel) \
                or m.cascades or not m.get_visible()
            check("letter selects %s/%s/%s" % (style, mode, ch), ok_sel, [r and r.label.get_text() for r in sel])

# 6. Recent programs: most used first, or last used first.
now = time.time()
for order, first_id in (("frequent", xterm.id), ("recent", calc.id)):
    app.state.pinned = []
    app.state.usage = {xterm.id: {"score": 9.0, "last": now - 3600}, calc.id: {"score": 1.0, "last": now}}
    for style in ("win7", "classic2"):        # (the default Classic menu has no recent list)
        use(style=style, recent_order=order)
        m = show(style)
        apps_ = [r.obj.id for r in root_rows(m) if r.kind == "app"]
        check("recent order %s/%s" % (style, order), apps_[:1] == [first_id], apps_)

# 7. Animations end fully shown.
for anim in ("none", "fade", "slide", "random"):
    for style in config.STYLES:
        use(style=style, animation=anim, animation_ms=120)
        m = show(style)
        pump(0.35)
        check("animation %s/%s" % (anim, style), m.get_visible() and Gtk.Widget.get_opacity(m) > 0.99, Gtk.Widget.get_opacity(m))

# 8. Sort orders of All Programs.
for sort in ("folders_last", "folders_first", "mixed"):
    use(style="win7", sort=sort)
    m = show("win7")
    es = entries.programs(m)
    kinds = [e.kind for e in es if e.kind in ("app", "cfolder")]
    if sort == "folders_last":
        check("sort " + sort, kinds == sorted(kinds, key=lambda k: k == "cfolder"), kinds)
    elif sort == "folders_first":
        check("sort " + sort, kinds == sorted(kinds, key=lambda k: k != "cfolder"), kinds)
    else:
        names = [e.label.lower() for e in es if e.kind in ("app", "cfolder")]
        check("sort " + sort, names == sorted(names), names)

# 9. Power button actions, looks and sizes.
from winnux_startmenu import session
for act in config.POWER_ACTIONS:
    use(style="win7", power_button=act)
    m = show("win7")
    check("power label " + act, m.power_btn.get_label() == session.LABELS[act])
for h in (400, 700):
    use(style="win7", menu_height=h)
    check("height %d" % h, show("win7").menu_size()[1] == h + 2)
for flag in (True, False):
    use(style="win7", user_picture=flag, large_icons=flag, submenu_icons=24 if flag else 16, tooltips=flag,
        hover_open=flag, context_menus=flag, drag_drop=flag, highlight_new=flag, jumplists=flag)
    check("user picture %s" % flag, show("win7").userpic.get_visible() == flag)
    use(style="classic", banner=flag, banner_text="Test" if flag else "")
    check("banner %s" % flag, show("classic").banner.get_visible() == flag)

# 10. Every screen edge (the Start button can sit on any of them).
scr = Gdk.Screen.get_default()
geo = Gdk.Display.get_default().get_monitor(0).get_geometry()
W, H = geo.width, geo.height
anchors = {"bottom": {"x": 0, "y": H - 40, "w": 48, "h": 40, "edge": "bottom"},
           "top": {"x": 0, "y": 0, "w": 48, "h": 32, "edge": "top"},
           "left": {"x": 0, "y": 200, "w": 48, "h": 48, "edge": "left"},
           "right": {"x": W - 48, "y": 200, "w": 48, "h": 48, "edge": "right"}}
for style in config.STYLES:
    for edge, a in anchors.items():
        use(style=style, animation="none")
        m = show(style, a)
        x, y = m._win_pos
        w, h = m.menu_size()
        inside = 0 <= x and 0 <= y and x + w <= W and y + h <= H
        beside = {"bottom": y + h <= a["y"], "top": y >= a["y"] + a["h"],
                  "left": x >= a["x"] + a["w"], "right": x + w <= a["x"]}[edge]
        check("edge %s/%s" % (style, edge), inside and beside, (x, y, w, h))

# 11. The menu hugs the taskbar and the screen's corner although Plasma pads the Start
#     button a few pixels in from both (a 1280x800 screen with a 40 px taskbar).
from winnux_startmenu.menu import _snap
for edge, button, area, want in (
        ("bottom", (3, 763, 48, 34), (0, 0, 1280, 760), (0, 760, 48, 34)),
        ("bottom", (0, 760, 48, 40), (0, 0, 1280, 760), (0, 760, 48, 40)),      # flush already
        ("bottom", (0, 760, 48, 40), (0, 0, 1280, 800), (0, 760, 48, 40)),      # auto-hiding panel
        ("bottom", (600, 763, 48, 34), (0, 0, 1280, 760), (600, 760, 48, 34)),  # a centred button
        ("top", (2, 3, 48, 30), (0, 36, 1280, 764), (0, 3, 48, 33)),
        ("left", (4, 2, 40, 48), (48, 0, 1232, 800), (4, 0, 44, 48)),
        ("right", (1236, 2, 40, 48), (0, 0, 1232, 800), (1232, 0, 40, 48))):
    check("snap %s %s" % (edge, button), _snap(edge, button, area) == want, _snap(edge, button, area))

app.hide_menu()
print("MODES: %d checks, %d failed" % (checks[0], len(failures)))
for f in failures[:40]:
    print("  FAILED:", f)
sys.exit(1 if failures else 0)
PY
cat > /tmp/run-modes.sh <<'SH'
Xvfb :11 -screen 0 1280x800x24 >/dev/null 2>&1 &
sleep 1
export DISPLAY=:11
python3 -I /tmp/modes.py 2>/tmp/modes.err
rc=$?
grep -E "Traceback|Error|Warning: |CRITICAL" -A3 /tmp/modes.err | grep -v "portal\|dbus\|GVFS\|atk-bridge" | head -30
exit $rc
SH
su modes -s /bin/sh -c "dbus-run-session -- sh /tmp/run-modes.sh" || fail "modes"
printf '\nALL MODES PASSED\n'

#!/bin/sh
# Drag and drop, and recovering from errors. Real drags on a virtual X display, driven
# with xdotool: out of the menu (a pinned program, a folder of the right-hand column, a
# program in a Classic submenu) into another program's window; a file from another
# program onto the pinned list; reordering the pinned list. Then: damaged state.json,
# context menus that must not keep the menu open, an error in a handler, a D-Bus call
# that fails, a hover that outlives its submenu, file names that aren't UTF-8.
# Needs root and apt (throwaway container).
#   sh tests/dnd-test.sh dist/winnux-startmenu_*_all.deb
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

id dnd >/dev/null 2>&1 || useradd -m -c "Drag Tester" dnd
H=/home/dnd
mkdir -p "$H/Documents" "$H/Pictures" "$H/.config"
printf 'x\n' > "$H/Documents/report.txt"
printf 'y\n' > "$H/Documents/$(printf 'caf\351.txt')"      # Latin-1, not UTF-8
printf 'XDG_DOCUMENTS_DIR="$HOME/Documents"\nXDG_PICTURES_DIR="$HOME/Pictures"\n' > "$H/.config/user-dirs.dirs"
chown -R dnd:dnd "$H"

# Another program's window: takes drops (and says what it got), or gives a file to drag.
cat > /tmp/peer.py <<'PY'
import sys
import gi
gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
from gi.repository import Gdk, Gtk

role, out = sys.argv[1], sys.argv[2]
w = Gtk.Window(title="peer-" + role)
w.set_default_size(260, 200)
w.move(*( (900, 80) if role == "target" else (900, 420) ))
area = Gtk.EventBox()
area.add(Gtk.Label(label=role))
w.add(area)
uri_list = [Gtk.TargetEntry.new("text/uri-list", 0, 0)]


def write(text):
    with open(out, "a") as f:
        f.write(text + "\n")


if role == "target":
    area.drag_dest_set(Gtk.DestDefaults.ALL, uri_list,
                       Gdk.DragAction.COPY | Gdk.DragAction.MOVE | Gdk.DragAction.LINK)
    area.connect("drag-data-received",
                 lambda _w, ctx, x, y, data, info, t: write("%s %s" % (
                     ctx.get_selected_action().value_nicks[0], " ".join(data.get_uris() or []))))
else:
    src = sys.argv[3]
    area.drag_source_set(Gdk.ModifierType.BUTTON1_MASK, uri_list, Gdk.DragAction.COPY | Gdk.DragAction.MOVE)
    area.connect("drag-data-get", lambda _w, ctx, data, info, t: data.set_uris([src]))
    area.connect("drag-data-delete", lambda *_: write("deleted"))
    area.connect("drag-end", lambda *_: write("end"))
w.connect("destroy", Gtk.main_quit)
w.show_all()
write("ready")
Gtk.main()
PY

cat > /tmp/dnd.py <<'PY'
import os, subprocess, sys, time
sys.path.insert(0, "/usr/lib/winnux-startmenu")
import gi
gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
from gi.repository import Gdk, Gio, GLib, Gtk
from winnux_startmenu import config, entries, places, service
from winnux_startmenu.cascade import widget_rect
from winnux_startmenu.widgets import Row

checks, failures = [0], []
H = os.path.expanduser("~")
DOCS = os.path.join(H, "Documents")
REPORT = os.path.join(DOCS, "report.txt")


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


def xdo(*args):
    """xdotool in the background while this process keeps handling its events (the menu
    runs here, so it has to answer the drag while the pointer moves)."""
    p = subprocess.Popen(["xdotool"] + [str(a) for a in args])
    while p.poll() is None:
        pump(0.02)
    pump(0.1)


def drag(x0, y0, x1, y1):
    xdo("mousemove", x0, y0)
    xdo("mousedown", 1)
    for i in range(1, 13):           # past the drag threshold, then on in steps
        xdo("mousemove", int(x0 + (x1 - x0) * i / 12), int(y0 + (y1 - y0) * i / 12))
        pump(0.04)
    pump(0.3)
    xdo("mouseup", 1)
    pump(0.8)


def centre(widget, m):
    x, y, w, h = widget_rect(widget, m.window_origin)
    return x + w // 2, y + h // 2


def peer(role, out, *extra):
    open(out, "w").close()
    p = subprocess.Popen(["python3", "/tmp/peer.py", role, out] + list(extra))
    for _ in range(100):
        pump(0.05)
        if "ready" in open(out).read():
            break
    pump(0.3)
    return p


def lines(out):
    return [l for l in open(out).read().split("\n") if l and l != "ready"]


app = service.StartMenuApp({"action": "background"})
app.register(None)
cat = app.catalog
calc = cat.resolve(["org.gnome.Calculator", "gnome-calculator"])
xterm = cat.resolve(["debian-xterm", "xterm"])
assert calc and xterm
app.state.pinned = [calc.id]
app.state.usage = {}
app.state.save()


def use(**kw):
    app.hide_menu()
    pump(0.4)
    app.settings = config.validate(dict({"animation": "none", "hover_delay": 150}, **kw))
    for m in app.menus.values():
        m.apply_settings()


def show(style):
    app.show_menu({"x": 0, "y": 760, "w": 48, "h": 40, "edge": "bottom"}, style)
    pump(0.3)
    return app.menus[style]


def rows(lb):
    return [r for r in lb.get_children() if isinstance(r, Row)]


# ---- what a drag carries
use(style="win7")
m = show("win7")
pinned = [r for r in rows(m.main_list) if r.extra == "pinned"]
item = m.drag_item(pinned[0])
check("app drag", item and item[0] == calc.id and item[1].endswith(".desktop")
      and item[2] == Gdk.DragAction.COPY, item)
docs_row = [r for r in rows(m.places_list) if r.obj.key == "documents"]
check("documents row", docs_row)
item = m.drag_item(docs_row[0]) if docs_row else None
check("folder drag is a link", item and item[1] == Gio.File.new_for_path(DOCS).get_uri()
      and item[2] == Gdk.DragAction.LINK, item)
check("file drag", m.drag_item(Row("file", Gio.File.new_for_path(REPORT).get_uri(), "r"))[2]
      == Gdk.DragAction.COPY | Gdk.DragAction.LINK)
check("no drag for recent:///", m.drag_item(Row("uri", "recent:///", "Recent")) is None)
check("no drag for a missing file", m.drag_item(Row("file", "file:///nope/x.txt", "x")) is None)
check("no drag for a command", m.drag_item(Row("command", "ls", "ls")) is None)

# ---- out of the menu, for real
out = "/tmp/target.out"
target = peer("target", out)

m = show("win7")
row = [r for r in rows(m.main_list) if r.extra == "pinned"][0]
drag(*centre(row, m), 1030, 180)
got = lines(out)
check("pinned program dropped elsewhere", got and got[-1].startswith("copy ") and got[-1].endswith(".desktop"), got)
check("menu kept the program", calc.id in app.state.pinned)
check("drag finished", not m.dragging and m._popups == 0, (m.dragging, m._popups))

m = show("win7")
row = [r for r in rows(m.places_list) if r.obj.key == "documents"][0]
drag(*centre(row, m), 1030, 180)
got = lines(out)
check("folder dropped elsewhere as a link", got and got[-1] == "link " + Gio.File.new_for_path(DOCS).get_uri(), got)

use(style="classic")
m = show("classic")
prog = [r for r in rows(m.main_list) if r.kind == "place" and r.obj.key == "programs"][0]
c = m.open_cascade(prog, prog.sub_fn, 0)
pump(0.3)
sub = [r for r in c.rows() if r.kind == "app"] if c else []
if not sub and c:       # programs are in folders: open the first one
    f = [r for r in c.rows() if r.entry is not None and r.entry.sub][0]
    c = m.open_cascade(f, f.entry.sub, 1)
    pump(0.3)
    sub = [r for r in c.rows() if r.kind == "app"]
check("classic submenu has programs", sub)
if sub:
    before = len(lines(out))
    drag(*centre(sub[0], m), 1030, 180)
    got = lines(out)
    check("program from a submenu dropped elsewhere", len(got) > before and got[-1].startswith("copy ")
          and got[-1].endswith(".desktop"), got)
target.terminate()

# ---- into the menu: a file from another program pins it, and isn't moved
use(style="win7")
srcout = "/tmp/source.out"
source = peer("source", srcout, Gio.File.new_for_path(REPORT).get_uri())
m = show("win7")
row = [r for r in rows(m.main_list) if r.extra == "pinned"][0]
x, y = centre(row, m)
drag(1030, 520, x, y + 6)
check("dropped file pinned", Gio.File.new_for_path(REPORT).get_uri() in app.state.pinned, app.state.pinned)
check("dropped file not deleted", os.path.exists(REPORT) and "deleted" not in lines(srcout), lines(srcout))
files = [r for r in rows(m.main_list) if r.kind == "file" and r.extra == "pinned"]
check("pinned file shown", files)
source.terminate()

# ---- reordering the pinned list by dragging
app.state.pinned = [calc.id, xterm.id]
app.state.save()
m = show("win7")
r_calc, r_xterm = [r for r in rows(m.main_list) if r.extra == "pinned"][:2]
x0, y0 = centre(r_xterm, m)
_x, cy = centre(r_calc, m)
drag(x0, y0, x0, cy - r_calc.get_allocated_height() // 3)
check("reordered", app.state.pinned[:2] == [xterm.id, calc.id], app.state.pinned)

# ---- pinned files in the Classic menus and the cascades
uri = Gio.File.new_for_path(REPORT).get_uri()
app.state.pinned = [calc.id, uri]
app.state.save()
use(style="classic")
m = show("classic")
check("classic shows pinned file", [r for r in rows(m.main_list) if r.kind == "file" and r.obj == uri])
check("pinned submenu lists the file", any(e.kind == "file" and e.obj == uri for e in entries.pinned(m)))
check("--pin", app.pin_uris([Gio.File.new_for_path(DOCS).get_uri(), "file://" + calc.info.get_filename()])
      == [Gio.File.new_for_path(DOCS).get_uri(), calc.id])
check("--pin added the folder", Gio.File.new_for_path(DOCS).get_uri() in app.state.pinned)
from winnux_startmenu.app import _file_uri
for given in ("file:///tmp/drop me's.txt", "file:///tmp/drop%20me%27s.txt", "/tmp/drop me's.txt"):
    check("--pin %s" % given, _file_uri(given) == Gio.File.new_for_path("/tmp/drop me's.txt").get_uri(),
          _file_uri(given))
check("--pin keeps %25", _file_uri("file:///tmp/100%25.txt") == Gio.File.new_for_path("/tmp/100%.txt").get_uri())

# ---- context menus never keep the menu from closing
use(style="win7")
m = show("win7")
for kind, obj in (("power", "lock"), ("command", "ls"), ("web", "x"), ("empty", None),
                  ("uri", "recent:///"), ("cfolder", None)):
    m._context_menu(Row(kind, obj, kind), None)
    pump(0.05)
    check("no stuck popup for %s" % kind, m._popups == 0, m._popups)
r = Row("file", uri, "report", extra="pinned")
m.main_list.add(r)
r.show_all()
m._context_menu(r, None)
pump(0.2)
labels = [mi.get_child().get_children()[-1].get_text() for mi in m._open_menus[-1].get_children()
          if isinstance(mi.get_child(), Gtk.Box)] if m._open_menus else []
check("file context menu", "Unpin from Start Menu" in labels and "Open file location" in labels, labels)
for mm in list(m._open_menus):
    mm.deactivate()             # (what clicking elsewhere does)
pump(0.3)
check("context menu closed", m._popups == 0, m._popups)

# ---- an error in a handler: logged, and the menu recovers
m = show("win7")
m._popups = 3                    # as if an error left it believing popups were open
GLib.idle_add(lambda: 1 / 0)
pump(0.5)
check("recovered after an error", m._popups == 0, m._popups)
pump(0.5)


class Invocation:
    value = "unset"

    def return_value(self, v):
        self.value = v


real = app.activate
app.activate = lambda *a: 1 / 0
inv = Invocation()
app._on_call(None, None, None, None, "Activate", GLib.Variant("(ss)", ("", "super")), inv)
app.activate = real
check("D-Bus call answered despite an error", inv.value != "unset" and inv.value.unpack() == ("hidden",), inv.value)
inv = Invocation()
app._on_call(None, None, None, None, "ShowAt", GLib.Variant("(s)", ('{"x":0,"y":760,"edge":"bottom"}',)), inv)
pump(0.3)
check("ShowAt opens", app.visible_menu() is not None)
app._on_call(None, None, None, None, "ShowAt", GLib.Variant("(s)", ("",)), inv)
pump(0.3)
check("ShowAt never closes", app.visible_menu() is not None)
check("anchor with Infinity", service._anchor('{"x": 1e400, "y": 0}') is None)

# ---- a hover that outlives its submenu opens nothing
use(style="classic", hover_delay=200)
m = show("classic")
prog = [r for r in rows(m.main_list) if r.kind == "place" and r.obj.key == "programs"][0]
c = m.open_cascade(prog, prog.sub_fn, 0)
pump(0.2)
f = [r for r in c.rows() if r.entry is not None and r.entry.sub]
if f:
    m._hover_timer = GLib.timeout_add(200, m._hover_fire, m.open_cascade, f[0], f[0].entry.sub, 1)
    m.close_cascades(0)          # Escape before the hover delay
    pump(0.5)
    check("no stray submenu", not m.cascades, len(m.cascades))
check("stale row opens nothing", m.open_cascade(Row("app", calc, "x"), lambda: [], 0) is None)

# ---- file names that aren't UTF-8
use(style="classic")
m = show("classic")
ents = entries.folder(DOCS)
try:
    from winnux_startmenu.cascade import Cascade
    cc = Cascade(m, ents, prog, 0)
    names = [r.label.get_text() for r in cc.rows()]
    cc.destroy()
    check("non-UTF-8 name shown", any("caf" in n for n in names), names)
except Exception as e:
    check("non-UTF-8 name shown", False, repr(e))

# ---- a damaged state.json
for bad in ('{"usage": [], "jump_pins": []}', '{"known_apps": [[1]], "pinned": 5}',
            '{"usage": {"a.desktop": {"score": 1, "last": null}}}', '[]', 'not json'):
    with open(config.state_path(), "w") as fh:
        fh.write(bad)
    try:
        st = config.State()
        st.frequent({"a.desktop": None}, 5)
        check("state %s" % bad, True)
    except Exception as e:
        check("state %s" % bad, False, repr(e))

app.hide_menu()
print("DND: %d checks, %d failed" % (checks[0], len(failures)))
for f in failures[:40]:
    print("  FAILED:", f)
sys.exit(1 if failures else 0)
PY
cat > /tmp/run-dnd.sh <<'SH'
Xvfb :12 -screen 0 1280x800x24 >/dev/null 2>&1 &
sleep 1
export DISPLAY=:12
python3 -I /tmp/dnd.py 2>/tmp/dnd.err
rc=$?
grep -E "Traceback|Error|Warning: |CRITICAL" -A3 /tmp/dnd.err | grep -v "portal\|dbus\|GVFS\|atk-bridge\|ZeroDivision\|the menu carries on\|1 / 0\|Activate failed\|lambda\|activate = " | head -30
exit $rc
SH
su dnd -s /bin/sh -c "dbus-run-session -- sh /tmp/run-dnd.sh" || fail "dnd"
printf '\nALL DRAG AND DROP TESTS PASSED\n'

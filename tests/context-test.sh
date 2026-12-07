#!/bin/sh
# Right-click menus: what Windows 10's Start menu offers (Pin to Start, Pin to taskbar, Open
# file location, Uninstall) and what Winnux Explorer's right-click menu has for the same file
# (Open with, the entries other programs add, Send to, Cut, Copy, Delete, Rename, Properties),
# each one done. Stand-ins record how Winnux Explorer (winnuxexplorer), Plasma's scripting
# (org.kde.plasmashell, for the taskbar's pinned programs) and the Control Panel are called.
# Runs the menu service in-process on a virtual X display. Needs root and apt (container).
#   sh tests/context-test.sh dist/winnux-startmenu_*_all.deb
set -eu
DEB=$1
case "$DEB" in /*|./*) ;; *) DEB=./$DEB ;; esac
export DEBIAN_FRONTEND=noninteractive
fail() { echo "FAIL: $*" >&2; exit 1; }

if ! command -v Xvfb >/dev/null 2>&1 || ! command -v xdotool >/dev/null 2>&1; then
    apt-get update -qq >/dev/null
    apt-get install -y -qq xvfb xdotool dbus-x11 fonts-dejavu-core adwaita-icon-theme gnome-calculator xterm \
        gnome-menus gir1.2-gmenu-3.0 python3-gi-cairo libgtk-3-bin desktop-file-utils >/tmp/apt-extra.log 2>&1 \
        || { tail -30 /tmp/apt-extra.log; fail "extra packages"; }
fi
apt-get install -y -qq --reinstall "$DEB" >/tmp/apt.log 2>&1 || { tail -40 /tmp/apt.log; fail "apt install"; }

# ---- stand-ins
cat > /usr/local/bin/winnuxexplorer <<'EOF'
#!/bin/sh
for a in "$@"; do printf '[%s]' "$a"; done >> /tmp/explorer.calls
echo >> /tmp/explorer.calls
if [ "$1" = --shell-menu ]; then
    echo $$ > /tmp/explorer-menu.pid
    echo '[]'
    sleep 0.3
    echo '[{"title":"7-Zip","icon":"7zip","children":[{"title":"Extract Here"},{"title":"Add to \"a.7z\""}]},{"separator":true},{"title":"Open with Code","icon":"vscode"}]'
    exec sleep 60
fi
EOF
cat > /usr/local/bin/victorios-control <<'EOF'
#!/bin/sh
echo "$*" >> /tmp/control.calls
EOF
chmod +x /usr/local/bin/winnuxexplorer /usr/local/bin/victorios-control
cat > /usr/share/applications/test-editor.desktop <<'EOF'
[Desktop Entry]
Type=Application
Name=Test Editor
Exec=true %f
MimeType=text/plain;
Icon=accessories-text-editor
EOF
update-desktop-database -q /usr/share/applications 2>/dev/null || true

id ctx >/dev/null 2>&1 || useradd -m -c "Context Tester" ctx
H=/home/ctx
mkdir -p "$H/Documents" "$H/Desktop" "$H/.config"
printf 'x\n' > "$H/Documents/report.txt"
printf 'y\n' > "$H/Documents/old name.txt"
printf 'z\n' > "$H/Documents/bin me.txt"
printf 'XDG_DOCUMENTS_DIR="$HOME/Documents"\nXDG_DESKTOP_DIR="$HOME/Desktop"\n' > "$H/.config/user-dirs.dirs"
chown -R ctx:ctx "$H"
: > /tmp/explorer.calls; : > /tmp/control.calls
chmod 666 /tmp/explorer.calls /tmp/control.calls

# Plasma's scripting, as far as the taskbar's pinned programs go: the script that reads every
# taskbar's launchers prints them; the one that writes them sets them.
cat > /tmp/fake-plasma.py <<'PY'
import json, re
from gi.repository import Gio, GLib
state = {"lists": [["applications:org.kde.dolphin.desktop"]]}
XML = """<node><interface name="org.kde.PlasmaShell"><method name="evaluateScript">
<arg type="s" direction="in"/><arg type="s" direction="out"/></method></interface></node>"""
def call(conn, sender, path, iface, method, params, inv):
    js = params.unpack()[0]
    if "readConfig('launchers'" in js:
        inv.return_value(GLib.Variant("(s)", (json.dumps(state["lists"]) + "\n",)))
    elif "writeConfig('launchers'" in js:
        state["lists"] = json.loads(re.match(r"var lists = (.*?); var i = 0;", js).group(1))
        with open("/tmp/plasma.lists", "w") as f:
            json.dump(state["lists"], f)
        inv.return_value(GLib.Variant("(s)", ("",)))
    else:
        inv.return_value(GLib.Variant("(s)", ("",)))
node = Gio.DBusNodeInfo.new_for_xml(XML)
def acquired(conn, name):
    conn.register_object("/PlasmaShell", node.interfaces[0], call, None, None)
Gio.bus_own_name(Gio.BusType.SESSION, "org.kde.plasmashell", 0, acquired, None, None)
GLib.MainLoop().run()
PY

cat > /tmp/ctx.py <<'PY'
import json, os, sys, time
sys.path.insert(0, "/usr/lib/winnux-startmenu")
import gi
gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
from gi.repository import Gdk, Gio, GLib, Gtk
from winnux_startmenu import config, service, shellactions
from winnux_startmenu.widgets import Row

H = os.path.expanduser("~")
DOCS = H + "/Documents"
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


def calls(name):
    with open("/tmp/%s.calls" % name) as f:
        return f.read()


def wait_for(cond, t=5):
    end = time.monotonic() + t
    while time.monotonic() < end:
        pump(0.05)
        if cond():
            return True
    return False


app = service.StartMenuApp({"action": "background"})
app.register(None)
cat = app.catalog
calc = cat.resolve(["org.gnome.Calculator", "gnome-calculator"])
assert calc, sorted(cat.apps)[:10]
report = Gio.File.new_for_path(DOCS + "/report.txt").get_uri()
app.state.pinned = [calc.id, report]
app.state.save()
app.settings = config.validate({"style": "win7"})
for m in app.menus.values():
    m.apply_settings()
app.show_menu(None, "win7")
pump(0.3)
m = app.menus["win7"]
L = shellactions.labels


def entries_for(row):
    return m.context_entries(row)


def do(entries, *path):
    e = shellactions.find(entries, *path)
    if e is None or e.action is None:
        failures.append("no entry %s in %s" % (" > ".join(path), L(entries)))
        return
    e.action(None)
    pump(0.2)


def answer(text=None, ok=True):
    d = m._open_dialog
    if d is None:
        failures.append("no dialog")
        return
    if text is not None:
        d.entry.set_text(text)
    d.response(Gtk.ResponseType.OK if ok else Gtk.ResponseType.CANCEL)
    pump(0.3)


def buttons(d):
    return [b.get_label() for b in d.get_widget_for_response(Gtk.ResponseType.OK).get_parent().get_children()]


# ---- a program (pinned)
row = Row("app", calc, calc.name)
es = entries_for(row)
want = ["Open", "Open file location", "<slot>", "---", "Pin to taskbar", "Unpin from Start Menu", "---",
        "Send to >", "---", "Copy", "---", "Delete", "Rename", "---", "Uninstall", "---", "Properties"]
check("program menu", L(es) == want, L(es))
check("Open is bold", es[0].bold)
send = shellactions.find(es, "Send to")
check("program Send to", L(send.children) == ["Compressed (zipped) folder", "Desktop (create shortcut)", "Documents"],
      L(send.children))
# a program in another style: the same menu
cm = app.menu_for("classic")
check("Classic's program menu", L(cm.context_entries(Row("app", calc, calc.name))) == want)

# Pin to taskbar / Unpin from taskbar
do(es, "Pin to taskbar")
lists = json.load(open("/tmp/plasma.lists"))
check("pinned to the taskbar", lists == [["applications:org.kde.dolphin.desktop", "applications:" + calc.id]], lists)
es = entries_for(row)
check("now Unpin from taskbar", shellactions.find(es, "Unpin from taskbar") is not None, L(es))
do(es, "Unpin from taskbar")
check("unpinned from the taskbar", json.load(open("/tmp/plasma.lists")) == [["applications:org.kde.dolphin.desktop"]])

# Unpin from Start Menu / Pin to Start Menu
do(entries_for(row), "Unpin from Start Menu")
check("unpinned from Start", calc.id not in app.state.pinned)
do(entries_for(row), "Pin to Start Menu")
check("pinned to Start", calc.id in app.state.pinned)

# Copy: the program's shortcut on the clipboard, as file managers paste it
do(entries_for(row), "Copy")
clip = Gtk.Clipboard.get(Gdk.Atom.intern("CLIPBOARD", False))
def contents(t):
    d = clip.wait_for_contents(Gdk.Atom.intern(t, False))
    return d.get_data().decode() if d is not None else None
desk_file = calc.info.get_filename()
desk_uri = Gio.File.new_for_path(desk_file).get_uri()
check("copied: GNOME's format", contents("x-special/gnome-copied-files") == "copy\n" + desk_uri,
      contents("x-special/gnome-copied-files"))
check("copied: uri-list", contents("text/uri-list") == desk_uri + "\r\n")
check("copied: KDE's cut mark", contents("application/x-kde-cutselection") == "0")
check("no Cut for a system program's shortcut", shellactions.find(entries_for(row), "Cut") is None)

# Send to
do(entries_for(row), "Send to", "Desktop (create shortcut)")
check("Send to Desktop", wait_for(lambda: os.path.exists(H + "/Desktop/" + calc.id)), os.listdir(H + "/Desktop"))
do(entries_for(row), "Send to", "Documents")
check("Send to Documents", wait_for(lambda: os.path.exists(DOCS + "/" + calc.id)))
do(entries_for(row), "Send to", "Compressed (zipped) folder")
zipname = H + "/Desktop/" + calc.id[:-len(".desktop")] + ".zip"
check("Send to Compressed folder (on the desktop: the program's folder isn't writable)",
      wait_for(lambda: os.path.exists(zipname)), os.listdir(H + "/Desktop"))

# Properties, Uninstall
do(entries_for(row), "Properties")
check("Properties: Explorer's sheet", "[--properties][%s]" % desk_file in calls("explorer"), calls("explorer"))
do(entries_for(row), "Uninstall")
check("Uninstall: Programs and Features", "--applet programs" in calls("control"), calls("control"))

# Rename: OK first, Cancel last; the name changes for this user
do(entries_for(row), "Rename")
check("Rename box: OK, Cancel", m._open_dialog is not None and buttons(m._open_dialog) == ["OK", "Cancel"],
      m._open_dialog and buttons(m._open_dialog))
answer("My Calculator")
own = os.path.join(H, ".local/share/applications", calc.id)
check("renamed for this user", shellactions.desktop_name(own) == "My Calculator", shellactions.desktop_name(own))
check("the system's file untouched", shellactions.desktop_name(desk_file) != "My Calculator")

# Delete: Yes first, No last; Cancel (No) keeps it, Yes hides the shortcut, the program stays
do(entries_for(row), "Delete")
check("Delete box: Yes, No", m._open_dialog is not None and buttons(m._open_dialog) == ["Yes", "No"])
answer(ok=False)
check("No keeps it", "NoDisplay=true" not in open(own).read())
do(entries_for(row), "Delete")
answer()
check("deleted: hidden for this user", "NoDisplay=true" in open(own).read())
check("deleted: unpinned", calc.id not in app.state.pinned)
check("the program stays", os.path.exists(desk_file))
os.remove(own)
pump(1.5)
app.state.pin(calc.id)

# A recent program has "Remove from this list"
check("recent program", "Remove from this list" in L(entries_for(Row("app", calc, calc.name, extra="recent"))))

# ---- a file (pinned)
frow = Row("file", report, "report")
es = entries_for(frow)
want = ["Open", "Open file location", "Open with >", "<slot>", "---", "Unpin from Start Menu", "---",
        "Send to >", "---", "Cut", "Copy", "---", "Delete", "Rename", "---", "Properties"]
check("file menu", L(es) == want, L(es))
ow = shellactions.find(es, "Open with")
check("Open with: the file's programs, then Choose another app",
      "Test Editor" in L(ow.children) and L(ow.children)[-1] == "Choose another app", L(ow.children))
do(es, "Open with", "Choose another app")
check("Choose another app: Explorer's dialog", "[--open-with][%s/report.txt]" % DOCS in calls("explorer"))
do(entries_for(frow), "Cut")
check("cut: GNOME's format", contents("x-special/gnome-copied-files") == "cut\n" + report)
check("cut: KDE's cut mark", contents("application/x-kde-cutselection") == "1")
do(entries_for(frow), "Send to", "Desktop (create shortcut)")
check("Send to Desktop: a link, as Explorer makes",
      wait_for(lambda: os.path.islink(H + "/Desktop/report - link.txt")), os.listdir(H + "/Desktop"))
do(entries_for(frow), "Send to", "Compressed (zipped) folder")
check("Send to Compressed folder: beside the file", wait_for(lambda: os.path.exists(DOCS + "/report.zip")))

# The entries other programs add come from Explorer, after Open with, as they come; a click
# runs one through Explorer; closing the menu stops Explorer's answer.
m._context_menu(frow, None)
pump(1.0)
menu = m._open_context
def item_labels(mn):
    out = []
    for mi in mn.get_children():
        if isinstance(mi, Gtk.SeparatorMenuItem):
            out.append("---" if mi.get_visible() else "")
        else:
            lbl = [c for c in mi.get_child().get_children() if isinstance(c, Gtk.Label)]
            out.append(lbl[0].get_text() if lbl else "?")
    return [x for x in out if x]
shown = item_labels(menu)
check("other programs' entries shown after Open with",
      shown[:7] == ["Open", "Open file location", "Open with", "---", "7-Zip", "---", "Open with Code"], shown)
check("--shell-menu asked for the file", "[--shell-menu][%s/report.txt]" % DOCS in calls("explorer"))
seven = None
for mi in menu.get_children():
    if isinstance(mi, Gtk.MenuItem) and not isinstance(mi, Gtk.SeparatorMenuItem) and mi.get_submenu() is not None:
        lbl = [c for c in mi.get_child().get_children() if isinstance(c, Gtk.Label)]
        if lbl and lbl[0].get_text() == "7-Zip":
            seven = mi
check("7-Zip is a submenu", seven is not None and item_labels(seven.get_submenu()) == ["Extract Here", "Add to \"a.7z\""])
if seven is not None:
    seven.get_submenu().get_children()[0].activate()
    pump(0.3)
check("running an entry: --shell-menu-run", '[--shell-menu-run][["7-Zip", "Extract Here"]][%s/report.txt]' % DOCS
      in calls("explorer"), calls("explorer"))
pid = int(open("/tmp/explorer-menu.pid").read())
for mm in list(m._open_menus):
    mm.deactivate()
pump(1.0)
check("closing the menu stops Explorer's answer", not os.path.exists("/proc/%d" % pid) or
      open("/proc/%d/stat" % pid).read().split()[2] == "Z")
check("menu closed", m._popups == 0, m._popups)
app.show_menu(None, "win7")
pump(0.3)

# Rename a pinned file: the pin follows
old = Gio.File.new_for_path(DOCS + "/old name.txt").get_uri()
app.state.pin(old)
orow = Row("file", old, "old name")
do(entries_for(orow), "Rename")
check("Rename box selects the name without the extension", m._open_dialog.entry.get_selection_bounds() == (0, 8),
      m._open_dialog.entry.get_selection_bounds())
answer("new name.txt")
new = Gio.File.new_for_path(DOCS + "/new name.txt").get_uri()
check("file renamed", os.path.exists(DOCS + "/new name.txt") and not os.path.exists(DOCS + "/old name.txt"))
check("the pin follows the rename", new in app.state.pinned and old not in app.state.pinned, app.state.pinned)

# Delete a pinned file: Recycle Bin, unpinned
binned = Gio.File.new_for_path(DOCS + "/bin me.txt").get_uri()
app.state.pin(binned)
do(entries_for(Row("file", binned, "bin me")), "Delete")
answer()
check("file in the Recycle Bin", os.path.exists(H + "/.local/share/Trash/files/bin me.txt"))
check("deleted file unpinned", binned not in app.state.pinned)

# A missing pinned file: just Open and Unpin
gone = Gio.File.new_for_path(DOCS + "/gone.txt").get_uri()
app.state.pin(gone)
check("missing file", L(entries_for(Row("file", gone, "gone"))) == ["Open", "---", "Unpin from Start Menu"],
      L(entries_for(Row("file", gone, "gone"))))

# A Jump List's file
jes = entries_for(Row("jump", calc, "report", extra=(report, False)))
check("Jump List file", "Pin to this list" in L(jes) and "Remove from this list" in L(jes)
      and "Properties" in L(jes) and "Pin to Start Menu" not in L(jes), L(jes))

# A folder in a folder's submenu (Classic): no "Open file location", no "Open with"
dres = entries_for(Row("dir", DOCS, "Documents"))
check("folder", L(dres)[:3] == ["Open", "<slot>", "---"] and "Open with >" not in L(dres)
      and "Delete" in L(dres) and "Properties" in L(dres), L(dres))

# ---- a place of the right-hand column
from winnux_startmenu import places
p = places.place_for("documents")
pes = entries_for(Row("place", p, p.label))
check("Documents place", L(pes) == ["Open", "<slot>", "---", "Send to >", "---", "Copy", "---", "Properties",
                                    "---", "Customize..."], L(pes))

app.hide_menu()
print("CONTEXT: %d checks, %d failed" % (checks[0], len(failures)))
for f in failures[:40]:
    print("  FAILED:", f)
sys.exit(1 if failures else 0)
PY
cat > /tmp/run-ctx.sh <<'SH'
Xvfb :12 -screen 0 1280x800x24 >/dev/null 2>&1 &
sleep 1
export DISPLAY=:12 XDG_CURRENT_DESKTOP=KDE
python3 -I /tmp/fake-plasma.py &
sleep 1
python3 -I /tmp/ctx.py 2>/tmp/ctx.err
rc=$?
grep -E "Traceback|Error|Warning: |CRITICAL" -A3 /tmp/ctx.err | grep -v "portal\|dbus\|GVFS\|atk-bridge" | head -30
exit $rc
SH
su ctx -s /bin/sh -c "dbus-run-session -- sh /tmp/run-ctx.sh" || fail "context menus"
printf '\nALL CONTEXT MENU CHECKS PASSED\n'

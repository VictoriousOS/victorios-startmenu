#!/bin/sh
# Install-level test for the built package. Needs root and apt (CI container).
#   sh tests/ci-test.sh dist/winnux-startmenu_*_all.deb
set -eu
DEB=$1
case "$DEB" in /*|./*) ;; *) DEB=./$DEB ;; esac   # apt needs a path, not "dir/name"
export DEBIAN_FRONTEND=noninteractive
LIB='import sys; sys.path.insert(0, "/usr/lib/winnux-startmenu");'

step() { printf '\n== %s\n' "$*"; }
fail() { echo "FAIL: $*" >&2; exit 1; }

step "install"
apt-get update -qq >/dev/null
apt-get install -y -qq --reinstall "$DEB" desktop-file-utils gnome-calculator gnome-menus \
    gir1.2-gmenu-3.0 >/tmp/apt.log 2>&1 || { tail -40 /tmp/apt.log; fail "apt install"; }
[ -x /usr/bin/winnux-startmenu ] || fail "launcher missing"
[ -f /etc/xdg/autostart/winnux-startmenu.desktop ] || fail "autostart entry missing"
winnux-startmenu --version | grep -q "Winnux Start Menu" || fail "--version"

step "files"
for f in /usr/share/applications/winnux-*.desktop /etc/xdg/autostart/winnux-startmenu.desktop; do
    desktop-file-validate "$f" || fail "invalid desktop file $f"
done
for f in /usr/share/gnome-shell/extensions/*@winnux/metadata.json \
         /usr/share/cinnamon/applets/winnux-start@winnux/metadata.json /etc/winnux-startmenu/defaults.json; do
    python3 -I -c 'import json, sys; json.load(open(sys.argv[1]))' "$f" || fail "bad JSON $f"
done
grep -q '^export default class' /usr/share/gnome-shell/extensions/winnux-startmenu@winnux/extension.js \
    || fail "GNOME 45+ extension is not an ES module"
grep -q '^function init' /usr/share/gnome-shell/extensions/winnux-startmenu-legacy@winnux/extension.js \
    || fail "legacy extension has no init()"
grep -q 'class WinnuxStartCore' /usr/share/gnome-shell/extensions/winnux-startmenu@winnux/extension.js \
    || fail "extension core not concatenated"
for b in aero classic metro; do
    [ -f /usr/share/winnux-startmenu/buttons/$b.svg ] || fail "button image $b missing"
done
python3 -m py_compile /usr/lib/winnux-startmenu/winnux_startmenu/*.py
echo ok

step "settings, state, catalog, search"
id ci-bob >/dev/null 2>&1 || useradd -m ci-bob
su ci-bob -s /bin/sh -c "cd /tmp && python3 -I -c '$LIB"'
import json, os, time
from winnux_startmenu import config
s = config.validate({"theme": "purple", "accent": "#12AB34", "recent_count": 99, "jumplists": "yes",
                     "places": {"music": "menu", "run": "bogus", "nope": "link"}})
assert s["theme"] == "dark" and s["accent"] == "#12ab34" and s["recent_count"] == 30, s
modes = {i["id"]: i["mode"] for i in s["win7_items"]}
assert s["jumplists"] is True and modes["music"] == "menu" and modes["run"] == "link", modes
s["theme"] = "light"
config.save(s)
saved = json.load(open(config.settings_path()))
assert saved.get("theme") == "light" and "recent_count" in saved and "power_button" not in saved, saved
assert config.load()["theme"] == "light"
config.reset()
assert config.load()["theme"] == "dark"

# Styles, skins, controls and menu items.
s = config.validate({"style": "classic2", "skin": "aero", "classic_skin": "nope", "hover_delay": 99999,
                     "submenu_icons": 20, "controls": {"click": "classic", "super": "bogus", "x": "menu"},
                     "skin_options": {"aero": {"tint": False, "bogus": True}, "classic": {"flat": "yes"}}})
assert s["style"] == "classic2" and s["skin"] == "aero" and s["classic_skin"] == "win10", s
assert s["hover_delay"] == 2000 and s["submenu_icons"] == 16, s
assert s["controls"] == dict(config.DEFAULTS["controls"], click="classic"), s["controls"]
assert s["skin_options"]["aero"] == {"tint": False, "rounded": True, "dark_glass": False}, s["skin_options"]
assert s["skin_options"]["classic"]["flat"] is False
items = config.validate_items([
    {"id": "programs", "mode": "link"},                     # menu only
    {"id": "run", "mode": "menu"},                          # cannot be a menu
    {"id": "run"},                                          # duplicate
    {"id": "evil"}, "junk",
    {"id": "custom", "mode": "menu", "label": "Tools", "children": [
        {"id": "custom", "label": "Top", "command": "top"}, {"id": "programs"}, {"id": "separator"}]},
    {"id": "column_break"}], "classic2")
assert [i["id"] for i in items] == ["programs", "run", "custom", "column_break"], items
assert items[0]["mode"] == "menu" and items[1]["mode"] == "link", items
assert [c["id"] for c in items[2]["children"]] == ["custom", "separator"], items[2]
w7 = config.validate_items([{"id": "programs"}, {"id": "column_break"}, {"id": "music"}], "win7")
assert [i["id"] for i in w7] == ["music"], w7
s["classic_items"] = items
config.save(s)
saved = json.load(open(config.settings_path()))
assert saved["controls"] == {"click": "classic"} and saved["skin_options"] == {"aero": {"tint": False}}, saved
assert config.load()["classic_items"] == items
backup = os.path.expanduser("~/backup.json")
config.export_to(backup, config.load())
config.reset()
assert config.import_from(backup)["classic_items"] == items
open(backup, "w").write("not json")
try:
    config.import_from(backup)
    raise SystemExit("import accepted garbage")
except ValueError:
    pass
config.reset()

from winnux_startmenu import places
os.makedirs(os.path.expanduser("~/Docs"), exist_ok=True)
built = places.build_items([
    {"id": "separator"}, {"id": "custom", "label": "Web", "command": "https://example.org"},
    {"id": "custom", "label": "Docs", "command": "~/Docs", "mode": "menu"},
    {"id": "custom", "label": "Edit", "command": "nano \"my file.txt\""},
    {"id": "custom", "label": "Calc", "command": "org.gnome.Calculator.desktop"},
    {"id": "separator"}, {"id": "separator"}, {"id": "run", "mode": "hidden"}, {"id": "separator"}])
kinds = [(p.label, bool(p.uri), bool(p.argv), bool(p.app_id), p.folder) for p, _m in built]
assert [k[0] for k in kinds] == ["Web", "Docs", "Edit", "Calc"], kinds
assert kinds[0][1] and kinds[1][4] == os.path.expanduser("~/Docs") and kinds[3][3], kinds
assert [p.argv for p, _m in built][2] == ["nano", "my file.txt"]

# Every skin compiles to CSS that GTK accepts.
import gi
gi.require_version("Gtk", "3.0")
from gi.repository import Gtk
from winnux_startmenu import theme
errors = []
for skin in config.SKINS:
    for style in config.STYLES:
        for opts in (True, False):
            st = config.validate({"skin": skin, "classic_skin": skin, "font_size": 10,
                                  "skin_options": {k: {o: opts for o in v} for k, v in config.SKIN_OPTIONS.items()}})
            prov = Gtk.CssProvider()
            prov.connect("parsing-error", lambda p, sec, err, sk=skin: errors.append((sk, err.message)))
            prov.load_from_data(theme.css(st, True, style))
assert not errors, errors[:5]

st = config.State()
st.usage = {}
st.record_launch("a.desktop"); st.record_launch("a.desktop"); st.record_launch("b.desktop")
st.usage["c.desktop"] = {"score": 50.0, "last": time.time() - 365 * 86400}   # long ago
avail = {"a.desktop": 1, "b.desktop": 1, "c.desktop": 1}
assert st.frequent(avail, 10)[:2] == ["a.desktop", "b.desktop"], st.frequent(avail, 10)
st.pin("b.desktop"); st.pin("c.desktop", 0)
assert st.pinned == ["c.desktop", "b.desktop"] and "b.desktop" not in st.frequent(avail, 10)
st.update_known(["a.desktop"]); st.update_known(["a.desktop", "n.desktop"])
assert st.new_apps == {"n.desktop"}, st.new_apps
st.record_launch("n.desktop")
assert not st.new_apps
for i in range(30):
    st.add_run_history("cmd%d" % i)
st.add_run_history("cmd5")
assert st.run_history[0] == "cmd5" and len(st.run_history) == 26

from winnux_startmenu import apps
cat = apps.Catalog()
calc = cat.resolve(["org.gnome.Calculator", "gnome-calculator"])
assert calc is not None, sorted(cat.apps)[:20]
assert cat.search("calc")[0] is calc, [a.id for a in cat.search("calc")]
assert cat.search("calculator")[0] is calc
assert calc.id in cat.seed_ids()
def walk(f):
    for c in f.children:
        yield from (walk(c) if isinstance(c, apps.Folder) else [c])
assert calc in list(walk(cat.root)), "calculator not in the All Programs tree"
apps.GMenu = None
cat.reload()
names = [c.name for c in cat.root.children if isinstance(c, apps.Folder)]
assert names, "category fallback tree is empty"
assert calc.id in [a.id for a in walk(cat.root)], "calculator missing from the category tree"
print("ok")
'"'" || fail "settings/state/catalog"

step "Winnux Setup Start Menu folders appear as folders"
mkdir -p /usr/local/share/applications /usr/local/share/desktop-directories
printf '[Desktop Entry]\nType=Application\nName=Widget Tool\nExec=true\nCategories=X-Winnux-Folder-acme-tools;\n' \
    > /usr/local/share/applications/winnux-acme-widget.desktop
printf '[Desktop Entry]\nType=Directory\nName=Acme Tools\nIcon=folder\n' \
    > /usr/local/share/desktop-directories/winnux-acme-tools.directory
su ci-bob -s /bin/sh -c "cd /tmp && python3 -I -c '$LIB"'
from winnux_startmenu import apps
apps.GMenu = None
cat = apps.Catalog()
f = [c for c in cat.root.children if isinstance(c, apps.Folder) and c.name == "Acme Tools"]
assert f and f[0].children[0].name == "Widget Tool", [c.name for c in cat.root.children]
print("ok")
'"'" || fail "winnux folder"
rm -f /usr/local/share/applications/winnux-acme-widget.desktop \
      /usr/local/share/desktop-directories/winnux-acme-tools.directory

step "Run box"
su ci-bob -s /bin/sh -c "cd /tmp && python3 -I -c '$LIB"'
from winnux_startmenu.rundialog import resolve_and_run
assert "cannot find" in resolve_and_run("no-such-program-xyz")
assert resolve_and_run("true --flag") is None
assert resolve_and_run("") is not None
assert "cannot find" not in (resolve_and_run("\"unterminated") or "cannot find")
print("ok")
'"'" || fail "run box"

step "Plasma panels (where the menu opens on Wayland)"
su ci-bob -s /bin/sh -c "cd /tmp && python3 -I -c '$LIB"'
from winnux_startmenu import plasma_panels as pp
# a 40 px taskbar at the bottom of the first of two 1920x1080 screens, a floating one on top
# of the second, and an auto-hiding one that takes no space
found = pp.parse("bottom,40,0,0,0,1920,1080,none;top,30,1,1920,0,1920,1080,none;left,44,0,0,0,1920,1080,autohide")
assert len(found) == 2, found
assert pp.workarea((0, 0, 1920, 1080), found) == ((0, 0, 1920, 1040), "bottom")
assert pp.workarea((1920, 0, 1920, 1080), found) == ((1920, 46, 1920, 1034), "top")
assert pp.workarea((1921, 0, 1919, 1080), found)[1] == "top"      # rounding on scaled screens
assert pp.workarea((0, 1080, 800, 600), found) == ((0, 1080, 800, 600), None)
assert pp.parse("") == [] and pp.parse("garbage") == []
assert pp.panels() == []          # no Plasma here: nothing, and no error
print("ok")
'"'" || fail "plasma panels"

step "Setup defaults (all users)"
/usr/libexec/winnux-startmenu/set-defaults --theme light --super no
/usr/libexec/winnux-startmenu/set-defaults --bogus x && fail "set-defaults accepted a bad option"
su ci-bob -s /bin/sh -c "cd /tmp && python3 -I -c '$LIB"'
from winnux_startmenu import config
s = config.load()
assert s["theme"] == "light" and s["super_key"] == "desktop", s
print("ok")
'"'" || fail "defaults"
printf '{}\n' > /etc/winnux-startmenu/defaults.json

step "the global theme's Start menu style (Victorious 95/98 ask for Classic)"
mkdir -p /usr/share/plasma/look-and-feel/test.classic /usr/share/plasma/look-and-feel/test.bad
printf '{"KPlugin": {"Id": "test.classic"}, "X-VictoriOS-StartMenu": {"style": "classic", "classic_skin": "classic"}}\n' \
    > /usr/share/plasma/look-and-feel/test.classic/metadata.json
printf '{"KPlugin": {"Id": "test.bad"}, "X-VictoriOS-StartMenu": "classic"}\n' \
    > /usr/share/plasma/look-and-feel/test.bad/metadata.json
su ci-bob -s /bin/sh -c "cd /tmp && python3 -I -c '$LIB"'
import os, json
from winnux_startmenu import config
kg = config.kdeglobals_path()
os.makedirs(os.path.dirname(kg), exist_ok=True)
def theme(pkg):
    with open(kg, "w") as f:
        f.write("[General]\nColorScheme=Win98\n\n[KDE]\nLookAndFeelPackage=%s\nwidgetStyle=Windows\n" % pkg)
config.reset()
theme("test.classic")
s = config.load()
assert s["style"] == "classic" and s["classic_skin"] == "classic", s
# saving another change does not pin the style of the theme...
s["theme"] = "light"
config.save(s)
saved = json.load(open(config.settings_path()))
assert "style" not in saved and saved["theme"] == "light", saved
# ...so another theme brings the default style back, and the change stays
theme("org.victorios.ten")
s = config.load()
assert s["style"] == "win7" and s["theme"] == "light", s
# a style someone chose wins over the theme
s["style"] = "classic2"
config.save(s)
theme("test.classic")
assert config.load()["style"] == "classic2"
config.reset()
# a bad request, or no kdeglobals at all: the usual defaults
theme("test.bad")
assert config.load()["style"] == "win7"
os.unlink(kg)
assert config.theme_defaults() == {} and config.load()["style"] == "win7"
print("ok")
'"'" || fail "theme style"
rm -rf /usr/share/plasma/look-and-feel/test.classic /usr/share/plasma/look-and-feel/test.bad

step "desktop integration (KDE, Cinnamon, XFCE) and revert"
mkdir -p /tmp/shims
# Fake configuration tools: each key is a file under $HOME/.fake
cat > /tmp/shims/kwriteconfig6 <<'SH'
#!/bin/sh
key=; val=; del=
while [ $# -gt 0 ]; do case "$1" in --file|--group) shift 2 ;; --key) key=$2; shift 2 ;; --delete) del=1; shift ;; *) val=$1; shift ;; esac; done
mkdir -p "$HOME/.fake"; if [ -n "$del" ]; then rm -f "$HOME/.fake/kde-$key"; else printf '%s' "$val" > "$HOME/.fake/kde-$key"; fi
SH
cat > /tmp/shims/kreadconfig6 <<'SH'
#!/bin/sh
key=; while [ $# -gt 0 ]; do case "$1" in --key) key=$2; shift 2 ;; *) shift ;; esac; done
cat "$HOME/.fake/kde-$key" 2>/dev/null; exit 0
SH
cat > /tmp/shims/gsettings <<'SH'
#!/bin/sh
f="$HOME/.fake/gs-$2-$3"; mkdir -p "$HOME/.fake"
if [ "$1" = get ]; then cat "$f" 2>/dev/null || echo "['panel1:left:0:menu@cinnamon.org:0', 'panel1:right:2:sound@cinnamon.org:4']"; else printf '%s' "$4" > "$f"; fi
SH
cat > /tmp/shims/xfconf-query <<'SH'
#!/bin/sh
prop=; val=; rm=
while [ $# -gt 0 ]; do case "$1" in -p) prop=$2; shift 2 ;; -s) val=$2; shift 2 ;; -r) rm=1; shift ;; *) shift ;; esac; done
f="$HOME/.fake/xfconf$(printf '%s' "$prop" | tr '/<>' '___')"; mkdir -p "$HOME/.fake"
if [ -n "$rm" ]; then rm -f "$f"; elif [ -n "$val" ]; then printf '%s' "$val" > "$f"; else [ -f "$f" ] && cat "$f" || exit 1; fi
SH
chmod +x /tmp/shims/*
su ci-bob -s /bin/sh -c "cd /tmp && PATH=/tmp/shims:\$PATH python3 -I -c '$LIB"'
import os
from winnux_startmenu import config, integrate
s = config.load()
fake = os.path.expanduser("~/.fake/")
os.makedirs(fake, exist_ok=True)
open(fake + "kde-Meta", "w").write("org.kde.plasmashell,/PlasmaShell,org.kde.PlasmaShell,activateLauncherMenu")
os.environ["XDG_CURRENT_DESKTOP"] = "KDE"
print(integrate.apply(s))
assert open(fake + "kde-Meta").read() == integrate.KDE_META
assert integrate.apply(s) == ""          # applied once; not again at the next login
os.environ["XDG_CURRENT_DESKTOP"] = "X-Cinnamon"
print(integrate.apply(s))
cur = open(fake + "gs-org.cinnamon-enabled-applets").read()
assert "panel1:left:0:winnux-start@winnux:0" in cur and "menu@cinnamon.org" not in cur, cur
os.environ["XDG_CURRENT_DESKTOP"] = "XFCE"
open(fake + "xfconf_commands_custom__Shift_Super_L", "w").write("xfce4-popup-whiskermenu")
print(integrate.apply(s))
assert open(fake + "xfconf_commands_custom_Super_L").read() == integrate.XFCE_CMD
assert open(fake + "xfconf_commands_custom__Shift_Super_L").read() == integrate.XFCE_SHIFT_CMD
assert os.path.exists(integrate.record_path())
print(integrate.revert())
assert open(fake + "kde-Meta").read().startswith("org.kde.plasmashell"), open(fake + "kde-Meta").read()
cur = open(fake + "gs-org.cinnamon-enabled-applets").read()
assert "panel1:left:0:menu@cinnamon.org:0" in cur and "winnux-start" not in cur, cur
assert not os.path.exists(fake + "xfconf_commands_custom_Super_L")
assert open(fake + "xfconf_commands_custom__Shift_Super_L").read() == "xfce4-popup-whiskermenu"
assert not os.path.exists(integrate.record_path())
# Turning the Super key over to the desktop in Settings works the same way.
os.environ["XDG_CURRENT_DESKTOP"] = "KDE"
integrate.apply(s)
s["super_key"] = "desktop"
integrate.apply(s)
assert open(fake + "kde-Meta").read().startswith("org.kde.plasmashell")
print("ok")
'"'" || fail "integration"

step "removal reverts every user's desktop"
su ci-bob -s /bin/sh -c "cd /tmp && PATH=/tmp/shims:\$PATH XDG_CURRENT_DESKTOP=KDE winnux-startmenu --integrate" >/dev/null
[ "$(cat /home/ci-bob/.fake/kde-Meta)" = "org.winnux.StartMenu,/org/winnux/StartMenu,org.winnux.StartMenu,Toggle" ] \
    || fail "integrate CLI"
cp /tmp/shims/kwriteconfig6 /tmp/shims/kreadconfig6 /usr/local/bin/
apt-get purge -y -qq winnux-startmenu >/dev/null 2>&1 || fail "purge"
rm -f /usr/local/bin/kwriteconfig6 /usr/local/bin/kreadconfig6
case "$(cat /home/ci-bob/.fake/kde-Meta)" in
    org.kde.plasmashell*) ;;
    *) fail "Meta key not given back on removal: $(cat /home/ci-bob/.fake/kde-Meta)" ;;
esac
[ -e /home/ci-bob/.config/winnux-startmenu/integration.json ] && fail "integration record left behind"
[ -e /etc/winnux-startmenu ] && fail "/etc/winnux-startmenu left after purge"
[ -e /usr/share/gnome-shell/extensions/winnux-startmenu@winnux ] && fail "extension left behind"
echo ok

printf '\nALL TESTS PASSED\n'

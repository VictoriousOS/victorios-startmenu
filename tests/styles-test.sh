#!/bin/sh
# Visual test of the menu styles and skins: Classic, Classic with two columns and
# Windows 7, each with a few skins, cascading submenus by mouse and keyboard, the
# cascading All Programs option and Controls (which input opens what). Screenshots go
# to ./build/shots/styles. Needs root and apt (throwaway container).
#   sh tests/styles-test.sh dist/winnux-startmenu_*_all.deb
set -eu
DEB=$1
case "$DEB" in /*|./*) ;; *) DEB=./$DEB ;; esac
export DEBIAN_FRONTEND=noninteractive
OUT=$(pwd)/build/shots/styles
mkdir -p "$OUT" && chmod 777 "$OUT"
fail() { echo "FAIL: $*" >&2; exit 1; }

if ! command -v Xvfb >/dev/null 2>&1 || ! command -v xdotool >/dev/null 2>&1; then
    apt-get update -qq >/dev/null
    apt-get install -y -qq xvfb xdotool dbus-x11 fonts-noto-core fonts-dejavu-core adwaita-icon-theme \
        gnome-calculator mousepad xterm gnome-menus gir1.2-gmenu-3.0 python3-gi-cairo \
        libgtk-3-bin >/tmp/apt-extra.log 2>&1 || { tail -30 /tmp/apt-extra.log; fail "extra packages"; }
fi
apt-get install -y -qq --reinstall "$DEB" >/tmp/apt.log 2>&1 || { tail -40 /tmp/apt.log; fail "apt install"; }

id shot >/dev/null 2>&1 || useradd -m -c "Alex Example" shot
H=/home/shot
mkdir -p "$H/Documents/Projects" "$H/Pictures" "$H/Music" "$H/Downloads" \
         "$H/.config/winnux-startmenu" "$H/.config/gtk-3.0" "$H/.local/share"
printf 'notes\n' > "$H/Documents/Quarterly report.txt"
printf 'x\n' > "$H/Documents/Budget 2026.ods"
printf 'file://%s/Documents/Projects Projects\nfile://%s/Downloads\n' "$H" "$H" > "$H/.config/gtk-3.0/bookmarks"
printf 'XDG_DOCUMENTS_DIR="$HOME/Documents"\nXDG_PICTURES_DIR="$HOME/Pictures"\nXDG_MUSIC_DIR="$HOME/Music"\nXDG_DOWNLOAD_DIR="$HOME/Downloads"\n' \
    > "$H/.config/user-dirs.dirs"
chown -R shot:shot "$H"

cat > /tmp/drive-styles.sh <<'DRIVE'
set -eu
OUT=$1
CFG=$HOME/.config/winnux-startmenu/settings.json
Xvfb :8 -screen 0 1280x800x24 >/tmp/xvfb.log 2>&1 &
sleep 1
export DISPLAY=:8 XDG_CURRENT_DESKTOP=XFCE XDG_MENU_PREFIX=
shot() {
    python3 -I -c '
import sys, gi
gi.require_version("Gdk", "3.0")
from gi.repository import Gdk
w = Gdk.get_default_root_window()
pb = Gdk.pixbuf_get_from_window(w, 0, 140, 900, 660)
pb.savev(sys.argv[1], "png", [], [])' "$OUT/$1.png"
}
settings() { printf '%s\n' "$1" > "$CFG"; sleep 0.8; }
menu_win() { xdotool search --onlyvisible --classname winnux-startmenu | head -1; }
open_style() {
    winnux-startmenu --hide
    sleep 0.3
    winnux-startmenu --show --style "$1"
    sleep 1.2
    WID=$(menu_win)
    [ -n "$WID" ] || { cat /tmp/menu.log; echo "no menu window for $1"; exit 1; }
    xdotool windowfocus --sync "$WID" 2>/dev/null || true
    eval "$(xdotool getwindowgeometry --shell "$WID")"
}
winnux-startmenu --background >/tmp/menu.log 2>&1 &
sleep 3

# 1. Classic, Windows 10 skin; rest on Programs, then on a folder inside it.
settings '{"style": "classic"}'
open_style classic
shot 1-classic
xdotool mousemove $((X + 120)) $((Y + 20))
sleep 0.2
# Find "Programs" by walking down the column until a submenu window appears.
found=0
for dy in 20 60 100 140 180 220 260; do
    xdotool mousemove $((X + 120)) $((Y + dy))
    sleep 0.8
    if [ "$(xdotool search --onlyvisible --classname winnux-startmenu | wc -l)" -ge 2 ]; then found=$dy; break; fi
done
[ "$found" != 0 ] || { cat /tmp/menu.log; echo "no Programs submenu"; exit 1; }
shot 2-classic-programs
SUB=$(xdotool search --onlyvisible --classname winnux-startmenu | grep -v "^$WID$" | head -1)
eval "$(xdotool getwindowgeometry --shell "$SUB" | sed 's/^/S/')"
# Last rows of Programs are folders: rest on the second-to-last one.
xdotool mousemove $((SX + 40)) $((SY + 12))
sleep 0.2
xdotool mousemove $((SX + 40)) $((SY + SHEIGHT - 40))
sleep 1.0
shot 3-classic-nested
echo "CASCADE windows: $(xdotool search --onlyvisible --classname winnux-startmenu | wc -l)"

# 2. Classic skin, keyboard: Up to "Shut Down...", Right opens its submenu.
settings '{"style": "classic", "classic_skin": "classic"}'
open_style classic
xdotool key Down
sleep 0.2
xdotool key Up
sleep 0.2
xdotool key Right
sleep 0.8
shot 4-classic-skin-keyboard
echo "KEYBOARD submenus: $(xdotool search --onlyvisible --classname winnux-startmenu | wc -l)"
xdotool key Escape
sleep 0.3
xdotool type --delay 60 calc
sleep 1.2
shot 5-classic-search

# 3. Classic with two columns, Aero.
settings '{"style": "classic2", "classic_skin": "aero"}'
open_style classic2
shot 6-classic2-aero
xdotool mousemove $((X + WIDTH - 60)) $((Y + 60))
sleep 0.2
xdotool mousemove $((X + WIDTH - 60)) $((Y + 64))
sleep 1.0
shot 7-classic2-hover

# 4. Windows 7 style in the other skins.
for skin in aero classic metro; do
    settings "{\"style\": \"win7\", \"skin\": \"$skin\", \"theme\": \"light\"}"
    open_style win7
    shot "8-win7-$skin"
done

# 5. Cascading All Programs (Windows 7 style).
settings '{"style": "win7", "all_programs": "cascade"}'
open_style win7
xdotool mousemove $((X + 60)) $((Y + HEIGHT - 70)) click 1
sleep 1
shot 9-win7-cascade-allprograms
echo "ALLPROGRAMS submenus: $(xdotool search --onlyvisible --classname winnux-startmenu | wc -l)"

# 6. Controls: middle click does nothing, Shift+click opens Classic.
winnux-startmenu --hide
sleep 0.5
settings '{"style": "win7", "controls": {"middle_click": "nothing", "shift_click": "classic"}}'
activate() {
    python3 -I -c 'import sys
from gi.repository import Gio, GLib
bus = Gio.bus_get_sync(Gio.BusType.SESSION, None)
r = bus.call_sync("org.winnux.StartMenu", "/org/winnux/StartMenu", "org.winnux.StartMenu", "Activate",
                  GLib.Variant("(ss)", ("", sys.argv[1])), None, Gio.DBusCallFlags.NONE, 3000, None)
print(r.unpack()[0])' "$1"
}
r1=$(activate middle_click)
sleep 0.5
r2=$(activate shift_click)
sleep 1
echo "CONTROLS middle=$r1 shift=$r2 windows=$(xdotool search --onlyvisible --classname winnux-startmenu | wc -l)"
shot 10-controls-shift-click
winnux-startmenu --hide

# 7. Start Menu Settings: the new pages and the settings search.
settings_shot() {
    winnux-startmenu-settings "$@" >>/tmp/settings.log 2>&1 &
    sleep 2.5
    python3 -I -c '
import sys, gi
gi.require_version("Gdk", "3.0")
from gi.repository import Gdk
pb = Gdk.pixbuf_get_from_window(Gdk.get_default_root_window(), 270, 60, 740, 690)
pb.savev(sys.argv[1], "png", [], [])' "$OUT/$NAME.png"
    pkill -f winnux-startmenu-settings || true
    sleep 0.5
}
NAME=11-settings-style settings_shot --page style
NAME=12-settings-items settings_shot --page items
NAME=13-settings-skin settings_shot --page skin
NAME=14-settings-search settings_shot --search delay
NAME=15-settings-look settings_shot --page look
cat /tmp/settings.log
cat /tmp/menu.log
DRIVE
su shot -s /bin/sh -c "dbus-run-session -- sh /tmp/drive-styles.sh '$OUT'" || fail "drive"
ls -l "$OUT"

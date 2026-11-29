#!/bin/sh
# Visual smoke test: install the package with a few real programs in a throwaway
# container, open the menu on a virtual X display, drive it with xdotool, and save
# screenshots to ./build/shots. Needs root and apt.
#   sh tests/screenshot-test.sh dist/winnux-startmenu_*_all.deb [dark|light]
set -eu
DEB=$1
THEME=${2:-dark}
case "$DEB" in /*|./*) ;; *) DEB=./$DEB ;; esac
export DEBIAN_FRONTEND=noninteractive
OUT=$(pwd)/build/shots
mkdir -p "$OUT" && chmod 777 "$OUT"
fail() { echo "FAIL: $*" >&2; exit 1; }

if ! command -v Xvfb >/dev/null 2>&1 || ! command -v xdotool >/dev/null 2>&1; then
    apt-get update -qq >/dev/null
    apt-get install -y -qq xvfb xdotool dbus-x11 fonts-noto-core adwaita-icon-theme \
        gnome-calculator mousepad xterm gnome-menus gir1.2-gmenu-3.0 python3-gi-cairo \
        libgtk-3-bin >/tmp/apt-extra.log 2>&1 || { tail -30 /tmp/apt-extra.log; fail "extra packages"; }
fi
apt-get install -y -qq --reinstall "$DEB" >/tmp/apt.log 2>&1 || { tail -40 /tmp/apt.log; fail "apt install"; }

id shot >/dev/null 2>&1 || useradd -m -c "Alex Example" shot
H=/home/shot
mkdir -p "$H/Documents" "$H/Pictures" "$H/Music" "$H/Downloads" "$H/.config/winnux-startmenu" \
         "$H/.local/share"
printf 'notes\n' > "$H/Documents/Quarterly report.txt"
printf 'x\n' > "$H/Documents/Budget 2026.ods"
printf '{"theme": "%s"}\n' "$THEME" > "$H/.config/winnux-startmenu/settings.json"
# A recently-used list, so the text editor gets a Jump List.
NOW=$(date -u +%Y-%m-%dT%H:%M:%SZ)
cat > "$H/.local/share/recently-used.xbel" <<XBEL
<?xml version="1.0" encoding="UTF-8"?>
<xbel version="1.0" xmlns:bookmark="http://www.freedesktop.org/standards/desktop-bookmarks"
      xmlns:mime="http://www.freedesktop.org/standards/shared-mime-info">
  <bookmark href="file://$H/Documents/Quarterly%20report.txt" added="$NOW" modified="$NOW" visited="$NOW">
    <info><metadata owner="http://freedesktop.org"><mime:mime-type type="text/plain"/>
      <bookmark:applications><bookmark:application name="mousepad" exec="&apos;mousepad %u&apos;" modified="$NOW" count="3"/></bookmark:applications>
    </metadata></info>
  </bookmark>
</xbel>
XBEL
chown -R shot:shot "$H"
# Desktop folder entries so XDG user dirs resolve.
cat > "$H/.config/user-dirs.dirs" <<'DIRS'
XDG_DOCUMENTS_DIR="$HOME/Documents"
XDG_PICTURES_DIR="$HOME/Pictures"
XDG_MUSIC_DIR="$HOME/Music"
XDG_DOWNLOAD_DIR="$HOME/Downloads"
DIRS
chown shot:shot "$H/.config/user-dirs.dirs"

cat > /tmp/drive.sh <<'DRIVE'
set -eu
OUT=$1
Xvfb :7 -screen 0 1280x800x24 >/tmp/xvfb.log 2>&1 &
sleep 1
export DISPLAY=:7 XDG_CURRENT_DESKTOP=XFCE XDG_MENU_PREFIX=
shoot() { region "$1" 0 200 680 600; }
region() {
    python3 -I -c '
import sys, gi
gi.require_version("Gdk", "3.0")
from gi.repository import Gdk
w = Gdk.get_default_root_window()
x, y, wd, ht = map(int, sys.argv[2:6])
pb = Gdk.pixbuf_get_from_window(w, x, y, wd, ht)
pb.savev(sys.argv[1], "png", [], [])' "$OUT/$1.png" "$2" "$3" "$4" "$5"
}
winnux-startmenu --background >/tmp/menu.log 2>&1 &
sleep 3
winnux-startmenu --show
sleep 1.5
WID=$(xdotool search --onlyvisible --classname winnux-startmenu | head -1)
[ -n "$WID" ] || { cat /tmp/menu.log; echo "no menu window"; exit 1; }
xdotool windowfocus --sync "$WID" 2>/dev/null || true
shoot 1-main
xdotool type --delay 60 calc
sleep 1.2
shoot 2-search
xdotool key Escape
sleep 0.3
xdotool type --delay 60 report
sleep 2.5
shoot 2b-files
xdotool key Escape
sleep 0.4
# Click "All Programs" (bottom of the left column, above the search box).
eval "$(xdotool getwindowgeometry --shell "$WID")"
xdotool mousemove $((X + 60)) $((Y + HEIGHT - 70)) click 1
sleep 1
shoot 3-allprograms
xdotool mousemove $((X + 80)) $((Y + 14)) click 1
sleep 0.8
shoot 3b-folder
xdotool key Escape
sleep 0.4
# Hover the jump-list arrow of the first program row.
xdotool mousemove $((X + 288)) $((Y + 30))
sleep 1.4
shoot 4-jumplist
xdotool mousemove $((X + WIDTH - 26)) $((Y + HEIGHT - 28)) click 1
sleep 0.8
shoot 5-powermenu
xdotool key Escape
sleep 0.4
xdotool mousemove $((X + 100)) $((Y + 30)) click 3
sleep 0.8
shoot 6-context
xdotool key Escape
sleep 0.3
xdotool key Escape
sleep 0.3
# Rest on "Recent Items" (Display as a menu) on the right.
xdotool mousemove $((X + 360)) $((Y + 258))
sleep 1.2
shoot 7-recentitems
xdotool key Escape
winnux-startmenu --hide
winnux-startmenu --run
sleep 1.2
xdotool type --delay 40 nosuchprogram
xdotool key Return
sleep 0.8
region 8-run 340 200 600 360
xdotool key Escape
winnux-startmenu-settings >/tmp/settings.log 2>&1 &
sleep 2.5
region 9-settings 300 60 680 680
# Keyboard: open, type, Enter launches the top result and records it as used.
pkill -f winnux-startmenu-settings || true
sleep 0.5
winnux-startmenu --show
sleep 1
WID=$(xdotool search --onlyvisible --classname winnux-startmenu | head -1)
xdotool windowfocus --sync "$WID" 2>/dev/null || true
xdotool type --delay 60 xterm
sleep 0.8
region 10-keyboard 0 0 1280 800
xdotool key Return
sleep 3
if pgrep -x xterm >/dev/null; then echo "LAUNCH ok"; else echo "LAUNCH failed"; fi
python3 -I -c 'import json, os, sys
u = json.load(open(os.path.expanduser("~/.local/share/winnux-startmenu/state.json")))["usage"]
print("USAGE", "ok" if u.get("debian-xterm.desktop", {}).get("score", 0) >= 1 else "failed: %s" % sorted(u))'
pkill -x xterm || true
cat /tmp/menu.log
DRIVE
su shot -s /bin/sh -c "dbus-run-session -- sh /tmp/drive.sh '$OUT'" || fail "drive"
ls -l "$OUT"

#!/bin/sh
# Test the Windows-style setup package (WinnuxStartMenu-Setup-<v>.deb): silent install
# into /Program Files, the menu running through the relocation links, Change, Repair,
# Uninstall. Needs root and apt (CI container).
#   sh tests/setup-test.sh dist/WinnuxStartMenu-Setup-<v>.deb
set -eu
export DEBIAN_FRONTEND=noninteractive
DEB=$1
case "$DEB" in /*|./*) ;; *) DEB=./$DEB ;; esac
fail() { echo "FAIL: $*" >&2; exit 1; }
step() { printf '\n== %s\n' "$*"; }
DIR="/Program Files/Winnux/Winnux Start Menu"
ENGINE=/usr/share/winnux-setup/engine/winnux-startmenu

step "silent install"
apt-get update -qq >/dev/null
WINNUX_SETUP_SILENT=1 WINNUX_SETUP_OPTIONS="style=classic theme=light super=no jumplists=yes" \
    apt-get install -y -qq "$DEB" >/tmp/apt.log 2>&1 || { tail -40 /tmp/apt.log; fail "install"; }
[ -f "$DIR/lib/winnux_startmenu/menu.py" ] || fail "not in Program Files"
[ "$(readlink /usr/lib/winnux-startmenu)" = "$DIR/lib" ] || fail "lib link"
[ "$(readlink /usr/libexec/winnux-startmenu)" = "$DIR/libexec" ] || fail "libexec link"
grep -q '"theme": "light"' /etc/winnux-startmenu/defaults.json || fail "theme option not applied"
grep -q '"super_key": "desktop"' /etc/winnux-startmenu/defaults.json || fail "super option not applied"
grep -q '"style": "classic"' /etc/winnux-startmenu/defaults.json || fail "style option not applied"
echo ok

step "runs from Program Files"
winnux-startmenu --version
st=$(winnux-startmenu --setup-status)
echo "$st"
[ "$st" = '{"theme": "light", "super": false, "jumplists": true, "style": "classic"}' ] || fail "setup-status"

step "Change, Repair"
"$ENGINE/backend" modify theme=dark | tail -1
grep -q '"theme": "dark"' /etc/winnux-startmenu/defaults.json || fail "modify"
grep -q '"super_key": "desktop"' /etc/winnux-startmenu/defaults.json || fail "modify reset another option"
rm "$DIR/lib/winnux_startmenu/menu.py"
"$ENGINE/backend" repair | tail -1
[ -f "$DIR/lib/winnux_startmenu/menu.py" ] || fail "repair"

step "Uninstall"
"$ENGINE/backend" remove | tail -1
dpkg -s winnux-startmenu >/dev/null 2>&1 && fail "still installed"
[ ! -e "/Program Files/Winnux" ] || fail "Program Files folder left behind"
[ ! -e /usr/lib/winnux-startmenu ] && [ ! -e /usr/libexec/winnux-startmenu ] || fail "links left behind"
[ ! -e /etc/winnux-startmenu ] || fail "settings left behind"

printf '\nSETUP PACKAGE TESTS PASSED\n'

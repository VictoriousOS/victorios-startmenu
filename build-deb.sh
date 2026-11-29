#!/bin/sh
# Build winnux-startmenu_<version>_all.deb into ./dist using only dpkg-deb.
#   ./build-deb.sh
# From Windows / macOS with Docker:
#   docker run --rm -v "$PWD:/src" -w /src ubuntu:24.04 sh build-deb.sh
set -eu

cd "$(dirname "$0")"
# CI passes WINNUX_VERSION (e.g. from a v1.2.0 tag); otherwise use the source version.
VERSION=${WINNUX_VERSION:-$(sed -n 's/^VERSION = "\(.*\)"/\1/p' src/winnux_startmenu/__init__.py)}
case "$VERSION" in
    [0-9]*) ;;
    *) echo "Invalid version '$VERSION' (must start with a digit)" >&2; exit 1 ;;
esac
PKG=winnux-startmenu
STAGE=build/${PKG}_${VERSION}_all
rm -rf "$STAGE"
mkdir -p dist

d() { install -d -m 0755 "$STAGE/$1"; }
f() { install -D -m "$1" "$2" "$STAGE/$3"; }

# Python package
d usr/lib/winnux-startmenu/winnux_startmenu
for py in src/winnux_startmenu/*.py; do
    f 0644 "$py" "usr/lib/winnux-startmenu/winnux_startmenu/$(basename "$py")"
done
sed -i "s/^VERSION = \".*\"/VERSION = \"$VERSION\"/" "$STAGE/usr/lib/winnux-startmenu/winnux_startmenu/__init__.py"

# Executables
for x in libexec/*; do f 0755 "$x" "usr/libexec/winnux-startmenu/$(basename "$x")"; done
for x in bin/*; do f 0755 "$x" "usr/bin/$(basename "$x")"; done

# Desktop integration
for x in data/applications/*.desktop; do f 0644 "$x" "usr/share/applications/$(basename "$x")"; done
f 0644 data/autostart/winnux-startmenu.desktop etc/xdg/autostart/winnux-startmenu.desktop
f 0644 data/defaults.json                    etc/winnux-startmenu/defaults.json
f 0644 data/icons/winnux-start.svg           usr/share/icons/hicolor/scalable/apps/winnux-start.svg
f 0644 data/icons/winnux-start-symbolic.svg  usr/share/icons/hicolor/symbolic/apps/winnux-start-symbolic.svg
for x in data/buttons/*.svg; do f 0644 "$x" "usr/share/winnux-startmenu/buttons/$(basename "$x")"; done

# GNOME Shell extensions: one shared core, an ES-module build (45+) and a legacy one (40-44).
for kind in esm legacy; do
    if [ $kind = esm ]; then uuid=winnux-startmenu@winnux; else uuid=winnux-startmenu-legacy@winnux; fi
    ext=usr/share/gnome-shell/extensions/$uuid
    d "$ext"
    cat data/gnome-shell/head-$kind.js data/gnome-shell/core.js data/gnome-shell/tail-$kind.js \
        > "$STAGE/$ext/extension.js"
    chmod 0644 "$STAGE/$ext/extension.js"
    f 0644 data/gnome-shell/metadata-$kind.json "$ext/metadata.json"
    f 0644 data/gnome-shell/stylesheet.css "$ext/stylesheet.css"
    f 0644 data/icons/winnux-start-symbolic.svg "$ext/winnux-start-symbolic.svg"
done

# Cinnamon applet
app=usr/share/cinnamon/applets/winnux-start@winnux
f 0644 "data/cinnamon/winnux-start@winnux/applet.js"     "$app/applet.js"
f 0644 "data/cinnamon/winnux-start@winnux/metadata.json" "$app/metadata.json"
f 0644 data/icons/winnux-start.svg                       "$app/icon.svg"

f 0644 README.md                             usr/share/doc/winnux-startmenu/README.md
mkdir -p build
sh debian/make-copyright.sh winnux-startmenu LICENSE > build/copyright.tmp
f 0644 build/copyright.tmp                   usr/share/doc/winnux-startmenu/copyright

# Control files
d DEBIAN
SIZE=$(du -sk "$STAGE" | cut -f1)
sed -e "s/@VERSION@/$VERSION/" -e "s/@SIZE@/$SIZE/" debian/control > "$STAGE/DEBIAN/control"
install -m 0644 debian/conffiles "$STAGE/DEBIAN/conffiles"
for s in postinst prerm postrm; do install -m 0755 "debian/$s" "$STAGE/DEBIAN/$s"; done

# Normalise line endings in case the tree was checked out on Windows.
find "$STAGE" -type f \( -name '*.py' -o -name '*.sh' -o -name '*.desktop' -o -name '*.json' \
    -o -name '*.js' -o -name '*.css' -o -name '*.svg' -o -name '*.md' \) -exec sed -i 's/\r$//' {} +
for x in "$STAGE"/usr/bin/* "$STAGE"/usr/libexec/winnux-startmenu/* "$STAGE"/DEBIAN/*; do
    sed -i 's/\r$//' "$x"
done

dpkg-deb --root-owner-group -Zxz --build "$STAGE" "dist/${PKG}_${VERSION}_all.deb"
echo "Built dist/${PKG}_${VERSION}_all.deb"

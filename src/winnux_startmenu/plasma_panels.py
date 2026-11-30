"""Where KDE Plasma's panels are, for placing the menu on Wayland.

On Wayland GTK can't see the work area (it reports the whole monitor), so a menu opened
without an anchor (the Meta key) would land on top of the taskbar. Plasma's own scripting
interface tells us each panel's edge, thickness and screen.
"""
import os

from gi.repository import Gio, GLib

SCRIPT = r"""
var out = [];
panels().forEach(function (p) {
    var g = screenGeometry(p.screen);
    out.push([p.location, Math.round(p.height), p.floating ? 1 : 0,
              g.x, g.y, g.width, g.height, p.hiding].join(","));
});
print(out.join(";"));
"""
FLOAT_GAP = 8          # Plasma's gap around a floating panel


def is_plasma():
    return "KDE" in os.environ.get("XDG_CURRENT_DESKTOP", "").upper().split(":")


def panels(timeout_ms=600):
    """[(edge, thickness, floating, (x, y, w, h) of its screen), ...], [] if unknown."""
    try:
        bus = Gio.bus_get_sync(Gio.BusType.SESSION, None)
        res = bus.call_sync("org.kde.plasmashell", "/PlasmaShell", "org.kde.PlasmaShell",
                            "evaluateScript", GLib.Variant("(s)", (SCRIPT,)),
                            GLib.VariantType("(s)"), Gio.DBusCallFlags.NONE, timeout_ms, None)
        text = res.unpack()[0]
    except GLib.Error:
        return []
    return parse(text)


def parse(text):
    out = []
    for item in text.strip().split(";"):
        f = item.strip().split(",")
        if len(f) < 7:
            continue
        try:
            edge, thick, floating = f[0], int(float(f[1])), f[2] == "1"
            geo = tuple(int(float(v)) for v in f[3:7])
        except ValueError:
            continue
        hiding = f[7] if len(f) > 7 else "none"
        if edge not in ("top", "bottom", "left", "right"):
            continue
        if hiding not in ("", "none", "windowscover", "windowsbelow"):
            continue            # auto-hiding panels leave the work area alone
        out.append((edge, thick, floating, geo))
    return out


def workarea(geo, found=None):
    """The monitor geometry (x, y, w, h) less the panels on that monitor, and the edge of
    the first panel there (or None)."""
    x, y, w, h = geo
    first = None
    for edge, thick, floating, sgeo in (panels() if found is None else found):
        if sgeo != (x, y, w, h) and not _same(sgeo, geo):
            continue
        t = thick + (2 * FLOAT_GAP if floating else 0)
        first = first or edge
        if edge == "bottom":
            h -= t
        elif edge == "top":
            y += t
            h -= t
        elif edge == "left":
            x += t
            w -= t
        else:
            w -= t
    return (x, y, w, h), first


def _same(a, b):
    # scaled screens: Plasma and GTK may round the logical size differently
    return all(abs(p - q) <= 2 for p, q in zip(a, b))

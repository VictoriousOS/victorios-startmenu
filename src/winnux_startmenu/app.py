"""The resident Start menu process and its command line.

One instance per session, owning org.winnux.StartMenu on the session bus. It starts at
login (hidden), so the menu opens instantly. The Start button (GNOME extension, Cinnamon
applet) and the Super key call Toggle/ToggleAt over D-Bus; `winnux-startmenu --toggle`
does the same from a keyboard shortcut or panel launcher.

  winnux-startmenu [--toggle]      open or close the menu (default)
  winnux-startmenu --show | --hide
  winnux-startmenu --run           the Run... dialog
  winnux-startmenu --background    start hidden (login)
  winnux-startmenu --integrate     set up the Super key / Start button for this desktop
  winnux-startmenu --revert        give the Super key / menu back to the desktop
  winnux-startmenu --anchor JSON   with --toggle or --show: {"x","y","w","h","edge"} of the Start button
  winnux-startmenu --input NAME    with --toggle: which input this is (click, shift_click, hover,
                                   hot_corner, middle_click, super, shift_super); Controls decides
  winnux-startmenu --show --style S  open a given style (win7, classic, classic2)
  winnux-startmenu --pin FILE...   pin programs (.desktop files), files or folders to the menu
  winnux-startmenu --settings      Start Menu Settings
  winnux-startmenu --setup-status  the all-users defaults, for Winnux Setup's Change
"""

import os
import sys

from gi.repository import Gio, GLib

from . import BUS_NAME, INTERFACE, OBJECT_PATH, VERSION

USAGE = __doc__.split("\n\n", 2)[2] if __doc__ else ""


def _remote(method, args=None, timeout=1500):
    """Call the running instance. Returns True if one answered."""
    try:
        bus = Gio.bus_get_sync(Gio.BusType.SESSION, None)
        bus.call_sync(BUS_NAME, OBJECT_PATH, INTERFACE, method, args, None,
                      Gio.DBusCallFlags.NO_AUTO_START, timeout, None)
        return True
    except GLib.Error:
        return False


def _parse(argv):
    opts = {"action": "toggle", "anchor": None, "input": None, "style": None, "files": []}
    it = iter(argv)
    for a in it:
        if opts["action"] == "pin" and not a.startswith("--"):
            opts["files"].append(a)
        elif a == "--pin":
            opts["action"] = "pin"
        elif a in ("--toggle", "-t"):
            opts["action"] = "toggle"
        elif a == "--show":
            opts["action"] = "show"
        elif a == "--hide":
            opts["action"] = "hide"
        elif a in ("--run", "--run-dialog"):
            opts["action"] = "run"
        elif a == "--background":
            opts["action"] = "background"
        elif a == "--integrate":
            opts["action"] = "integrate"
        elif a in ("--revert", "--revert-integration"):
            opts["action"] = "revert"
        elif a == "--settings":
            opts["action"] = "settings"
        elif a == "--anchor":
            opts["anchor"] = next(it, None)
        elif a.startswith("--anchor="):
            opts["anchor"] = a.split("=", 1)[1]
        elif a in ("--input", "--style") or a.startswith(("--input=", "--style=")):
            name, _, val = a[2:].partition("=")
            opts[name] = val or next(it, None)
        elif a == "--setup-status":
            opts["action"] = "setup-status"
        elif a in ("--version", "-V"):
            opts["action"] = "version"
        elif a in ("--help", "-h"):
            opts["action"] = "help"
        else:
            print("winnux-startmenu: unknown option %s\n\n%s" % (a, USAGE), file=sys.stderr)
            sys.exit(2)
    return opts


def _file_uri(arg):
    """A path, or a file:// URL as Qt hands it over (spaces and quotes not escaped): a
    proper file URI."""
    if arg.startswith("file://"):
        from urllib.parse import unquote, urlsplit
        return Gio.File.new_for_path(unquote(urlsplit(arg).path)).get_uri()
    if "://" in arg:
        return arg
    return Gio.File.new_for_commandline_arg(arg).get_uri()


def main(argv=None):
    opts = _parse(sys.argv[1:] if argv is None else argv)
    act = opts["action"]
    if act == "version":
        print("Winnux Start Menu", VERSION)
        return 0
    if act == "help":
        print(USAGE)
        return 0
    if act == "setup-status":
        # For Winnux Setup's "Change": the all-users defaults as option values.
        import json
        from . import config
        d = config.system_defaults()
        print(json.dumps({"theme": d["theme"], "super": d["super_key"] == "startmenu",
                          "jumplists": d["jumplists"], "style": d["style"]}))
        return 0
    if act == "settings":
        os.execvp("winnux-startmenu-settings", ["winnux-startmenu-settings"])
    if act in ("integrate", "revert"):
        from . import config, integrate
        if act == "integrate":
            print(integrate.apply(config.load(), force=True))
        else:
            print(integrate.revert())
        return 0

    if act == "pin":
        uris = [_file_uri(f) for f in opts["files"]]
        if not uris:
            print("winnux-startmenu: --pin needs a file", file=sys.stderr)
            return 2
        if _remote("Pin", GLib.Variant("(as)", (uris,))):
            return 0
        print("winnux-startmenu: the Start menu isn't running", file=sys.stderr)
        return 1

    # Fast path: an instance is already running.
    if act == "toggle":
        if opts["input"]:
            if _remote("Activate", GLib.Variant("(ss)", (opts["anchor"] or "", opts["input"]))):
                return 0
        elif opts["anchor"] and _remote("ToggleAt", GLib.Variant("(s)", (opts["anchor"],))):
            return 0
        elif not opts["anchor"] and _remote("Toggle"):
            return 0
    elif act == "show" and opts["anchor"] and not opts["style"]:
        if _remote("ShowAt", GLib.Variant("(s)", (opts["anchor"],))):
            return 0
    elif act == "show" and opts["style"]:
        if _remote("ShowStyle", GLib.Variant("(s)", (opts["style"],))):
            return 0
    elif act == "show" and _remote("Show"):
        return 0
    elif act == "hide":
        _remote("Hide")
        return 0
    elif act == "run" and _remote("RunDialog"):
        return 0
    elif act == "background" and _remote("Reload"):
        return 0

    from .service import StartMenuApp
    app = StartMenuApp(opts)
    return app.run([sys.argv[0]])

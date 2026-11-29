"""Shut down, Restart, Log off, Switch user, Lock, Sleep, Hibernate.

Log off / Shut down / Restart go through the desktop's session manager first, so open
programs get the chance to save (the Windows behaviour), and fall back to systemd-logind.
None of them ask "are you sure?", just like the Windows 7 button.
"""

import os
import shutil
import subprocess

from gi.repository import Gio, GLib

DE = os.environ.get("XDG_CURRENT_DESKTOP", "").upper()

LABELS = {
    "shutdown": "Shut down", "restart": "Restart", "logoff": "Log off",
    "switch_user": "Switch user", "lock": "Lock", "sleep": "Sleep", "hibernate": "Hibernate",
}


def _bus(kind):
    try:
        return Gio.bus_get_sync(kind, None)
    except GLib.Error:
        return None


def _call(kind, name, path, iface, method, args=None, timeout=5000):
    bus = _bus(kind)
    if bus is None:
        return None
    try:
        return bus.call_sync(name, path, iface, method, args, None,
                             Gio.DBusCallFlags.ALLOW_INTERACTIVE_AUTHORIZATION, timeout, None)
    except GLib.Error:
        return None


def _login1(method, *args):
    sig = "(" + "".join("b" if isinstance(a, bool) else "s" for a in args) + ")"
    return _call(Gio.BusType.SYSTEM, "org.freedesktop.login1", "/org/freedesktop/login1",
                 "org.freedesktop.login1.Manager", method, GLib.Variant(sig, args) if args else None,
                 timeout=30000)


def _can(method):
    r = _call(Gio.BusType.SYSTEM, "org.freedesktop.login1", "/org/freedesktop/login1",
              "org.freedesktop.login1.Manager", method)
    return bool(r) and r.unpack()[0] in ("yes", "challenge")


def _gnome_sm(method, *args):
    sig = "(" + "u" * len(args) + ")" if args else None
    return _call(Gio.BusType.SESSION, "org.gnome.SessionManager", "/org/gnome/SessionManager",
                 "org.gnome.SessionManager", method, GLib.Variant(sig, args) if args else None)


def _has_name(name):
    r = _call(Gio.BusType.SESSION, "org.freedesktop.DBus", "/org/freedesktop/DBus",
              "org.freedesktop.DBus", "NameHasOwner", GLib.Variant("(s)", (name,)), 1000)
    return bool(r) and r.unpack()[0]


def _run(*argv):
    if not shutil.which(argv[0]):
        return False
    try:
        subprocess.Popen(list(argv), stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                         stderr=subprocess.DEVNULL, start_new_session=True)
        return True
    except OSError:
        return False


def available():
    """The actions this machine can do, in menu order."""
    acts = ["switch_user", "logoff", "lock", "restart", "sleep", "hibernate", "shutdown"]
    out = []
    for a in acts:
        if a == "sleep" and not _can("CanSuspend"):
            continue
        if a == "hibernate" and not _can("CanHibernate"):
            continue
        if a == "switch_user" and not _switch_user_method():
            continue
        out.append(a)
    return out


def _kde_shutdown(method_new, ksm_type):
    if _has_name("org.kde.Shutdown"):
        if _call(Gio.BusType.SESSION, "org.kde.Shutdown", "/Shutdown", "org.kde.Shutdown",
                 method_new) is not None:
            return True
    # Plasma 5: logout(confirm=0, type, mode=2 "force now")
    return _call(Gio.BusType.SESSION, "org.kde.ksmserver", "/KSMServer", "org.kde.KSMServerInterface",
                 "logout", GLib.Variant("(iii)", (0, ksm_type, 2))) is not None


def _xfce(method, args):
    return _call(Gio.BusType.SESSION, "org.xfce.SessionManager", "/org/xfce/SessionManager",
                 "org.xfce.Session.Manager", method, args) is not None


def logoff():
    if "KDE" in DE and _kde_shutdown("logout", 0):
        return True
    if "XFCE" in DE and _xfce("Logout", GLib.Variant("(bb)", (False, True))):
        return True
    if "LXQT" in DE and _run("lxqt-leave", "--logout"):
        return True
    if _has_name("org.gnome.SessionManager") and _gnome_sm("Logout", 1) is not None:
        return True  # GNOME, Cinnamon, MATE, Budgie: 1 = no confirmation dialog
    sid = os.environ.get("XDG_SESSION_ID")
    return bool(sid) and _login1("TerminateSession", sid) is not None


def shutdown():
    if "KDE" in DE and _kde_shutdown("logoutAndShutdown", 2):
        return True
    if "XFCE" in DE and _xfce("Shutdown", GLib.Variant("(b)", (True,))):
        return True
    if _has_name("org.gnome.SessionManager") and _gnome_sm("RequestShutdown") is not None:
        return True
    return _login1("PowerOff", True) is not None


def restart():
    if "KDE" in DE and _kde_shutdown("logoutAndReboot", 1):
        return True
    if "XFCE" in DE and _xfce("Restart", GLib.Variant("(b)", (True,))):
        return True
    if _has_name("org.gnome.SessionManager") and _gnome_sm("RequestReboot") is not None:
        return True
    return _login1("Reboot", True) is not None


def lock():
    sid = os.environ.get("XDG_SESSION_ID")
    if sid and _login1("LockSession", sid) is not None:
        return True
    for name, path, iface in (("org.freedesktop.ScreenSaver", "/ScreenSaver", "org.freedesktop.ScreenSaver"),
                              ("org.gnome.ScreenSaver", "/org/gnome/ScreenSaver", "org.gnome.ScreenSaver")):
        if _has_name(name) and _call(Gio.BusType.SESSION, name, path, iface, "Lock") is not None:
            return True
    if _has_name("org.cinnamon.ScreenSaver"):
        if _call(Gio.BusType.SESSION, "org.cinnamon.ScreenSaver", "/org/cinnamon/ScreenSaver",
                 "org.cinnamon.ScreenSaver", "Lock", GLib.Variant("(s)", ("",))) is not None:
            return True
    return _run("loginctl", "lock-session") or _run("xdg-screensaver", "lock") or _run("xflock4")


def sleep():
    return _login1("Suspend", True) is not None


def hibernate():
    return _login1("Hibernate", True) is not None


def _switch_user_method():
    seat = os.environ.get("XDG_SEAT_PATH")
    if seat and seat.startswith("/org/freedesktop/DisplayManager/"):
        return ("lightdm", seat)
    if shutil.which("dm-tool"):
        return ("dm-tool", None)
    if shutil.which("gdmflexiserver"):
        return ("gdmflexiserver", None)
    if os.path.exists("/usr/sbin/gdm3") or os.path.exists("/usr/sbin/gdm"):
        return ("gdm", None)
    if "KDE" in DE:
        return ("kde", None)
    return None


def switch_user():
    m = _switch_user_method()
    if not m:
        return False
    kind, seat = m
    if kind == "lightdm":
        if _call(Gio.BusType.SYSTEM, "org.freedesktop.DisplayManager", seat,
                 "org.freedesktop.DisplayManager.Seat", "SwitchToGreeter") is not None:
            return True
        return _run("dm-tool", "switch-to-greeter")
    if kind == "dm-tool":
        return _run("dm-tool", "switch-to-greeter")
    if kind == "gdmflexiserver":
        return _run("gdmflexiserver")
    if kind == "gdm":
        # What gdmflexiserver does: ask GDM for a fresh login screen.
        if _call(Gio.BusType.SYSTEM, "org.gnome.DisplayManager",
                 "/org/gnome/DisplayManager/LocalDisplayFactory",
                 "org.gnome.DisplayManager.LocalDisplayFactory", "CreateTransientDisplay") is not None:
            return True
        return lock()
    if kind == "kde":
        return _call(Gio.BusType.SESSION, "org.kde.ksmserver", "/KSMServer",
                     "org.kde.KSMServerInterface", "openSwitchUserDialog") is not None
    return False


ACTIONS = {"shutdown": shutdown, "restart": restart, "logoff": logoff, "switch_user": switch_user,
           "lock": lock, "sleep": sleep, "hibernate": hibernate}


def do(action):
    fn = ACTIONS.get(action)
    return bool(fn and fn())

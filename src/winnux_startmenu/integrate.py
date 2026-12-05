"""Hook the Start menu into the desktop: the Super (Windows) key and the Start button.

  GNOME     bundled Shell extension: Start button in the top bar, takes over Super
  Cinnamon  bundled panel applet replaces the Menu applet (same place on the panel)
  KDE       Meta key -> org.winnux.StartMenu.Toggle (kwinrc ModifierOnlyShortcuts)
  XFCE      Super_L keyboard shortcut -> winnux-startmenu --toggle (and Shift+Super_L)
  others    add a shortcut for `winnux-startmenu --toggle` yourself

Everything we change is recorded with its previous value in
~/.config/winnux-startmenu/integration.json, so `--revert`, switching the Super key back
to the desktop in Start Menu Settings, or removing the package puts it all back.
Applied once per desktop at login: if you later undo it by hand, it stays undone
(until you change the setting again).
"""

import json
import os
import re
import shutil
import subprocess

from .config import config_home, write_json

GNOME_UUID = "winnux-startmenu@winnux"
GNOME_LEGACY_UUID = "winnux-startmenu-legacy@winnux"
CINNAMON_UUID = "winnux-start@winnux"
CINNAMON_MENUS = ("menu@cinnamon.org", "CinnVIIStarkMenu@NikoKrause")
KDE_META = "org.winnux.StartMenu,/org/winnux/StartMenu,org.winnux.StartMenu,Toggle"
XFCE_CMD = "winnux-startmenu --toggle"


def record_path():
    return os.path.join(config_home(), "winnux-startmenu", "integration.json")


def _load():
    try:
        with open(record_path(), encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def _save(rec):
    if rec:
        write_json(record_path(), rec)
    else:
        try:
            os.unlink(record_path())
        except OSError:
            pass


def _out(*argv, timeout=10):
    try:
        r = subprocess.run(list(argv), stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                           text=True, timeout=timeout)
        return r.returncode, r.stdout.strip()
    except (OSError, subprocess.TimeoutExpired):
        return 127, ""


def desktop():
    de = os.environ.get("XDG_CURRENT_DESKTOP", "").upper()
    if "CINNAMON" in de:
        return "cinnamon"
    if "KDE" in de:
        return "kde"
    if "XFCE" in de:
        return "xfce"
    if "GNOME" in de or "UNITY" in de:
        return "gnome"
    if "MATE" in de:
        return "mate"
    if "LXQT" in de:
        return "lxqt"
    return de.lower() or "unknown"


def apply(settings, force=False):
    de = desktop()
    rec = _load()
    want = settings["super_key"] == "startmenu"
    done = rec.get(de)
    if not isinstance(done, dict):
        done = None
    if not force and done is not None and done.get("want") == want:
        return ""
    fn = {"gnome": _gnome, "cinnamon": _cinnamon, "kde": _kde, "xfce": _xfce}.get(de)
    if fn is None:
        return ("No automatic Super key setup on this desktop (%s). Add a keyboard shortcut "
                "that runs:  winnux-startmenu --toggle" % de)
    entry = dict(done or {})
    msg = fn(want, entry)
    entry["want"] = want
    rec[de] = entry
    _save(rec)
    return msg


def revert():
    rec = _load()
    msgs = []
    for de, entry in list(rec.items()):
        fn = {"gnome": _gnome, "cinnamon": _cinnamon, "kde": _kde, "xfce": _xfce}.get(de)
        if fn and isinstance(entry, dict):
            try:
                msgs.append(fn(False, entry, removing=True))
            except Exception as e:  # best effort: keep going with the other desktops
                msgs.append("%s: %s" % (de, e))
        rec.pop(de, None)
    _save(rec)
    return "\n".join(m for m in msgs if m) or "Nothing to revert."


# ------------------------------------------------------------------ GNOME

def _gnome_uuid():
    _, v = _out("gnome-shell", "--version")
    m = re.search(r"(\d+)", v or "")
    major = int(m.group(1)) if m else 46
    return GNOME_UUID if major >= 45 else GNOME_LEGACY_UUID


def _gnome(want, entry, removing=False):
    # The extension reads super_key / start_button from settings.json itself; it only
    # has to be switched on (once) - or off when the package goes away.
    if not shutil.which("gnome-extensions"):
        return "gnome-extensions not found; enable the Winnux Start Menu extension yourself."
    if removing:
        if entry.get("enabled_by_us"):
            for u in (GNOME_UUID, GNOME_LEGACY_UUID):
                _out("gnome-extensions", "disable", u)
        return "GNOME: extension disabled"
    uuid = _gnome_uuid()
    if not entry.get("enabled_by_us"):
        rc, _ = _out("gnome-extensions", "enable", uuid)
        if rc == 0:
            entry["enabled_by_us"] = True
            return "GNOME: Start button extension enabled (log out and in if it does not appear)"
        # Shell hasn't scanned the new extension yet (Wayland needs a new login): add it to
        # the list directly so it loads next time.
        rc, cur = _out("gsettings", "get", "org.gnome.shell", "enabled-extensions")
        if rc == 0:
            lst = _gvariant_strv(cur)
            if uuid not in lst:
                lst.append(uuid)
                _out("gsettings", "set", "org.gnome.shell", "enabled-extensions", _strv(lst))
            entry["enabled_by_us"] = True
            return "GNOME: Start button extension will load at your next login"
        return "GNOME: could not enable the extension"
    return ""


# ------------------------------------------------------------------ Cinnamon

def _gvariant_strv(text):
    text = text.strip()
    if text.startswith("@as"):
        text = text[3:].strip()
    return re.findall(r"'((?:[^'\\]|\\.)*)'", text)


def _strv(items):
    return "[" + ", ".join("'%s'" % i.replace("\\", "\\\\").replace("'", "\\'") for i in items) + "]"


def _cinnamon(want, entry, removing=False):
    rc, cur = _out("gsettings", "get", "org.cinnamon", "enabled-applets")
    if rc != 0:
        return "Cinnamon: settings not reachable"
    applets = _gvariant_strv(cur)
    if want and not removing:
        changed, swapped = [], []
        for a in applets:
            parts = a.split(":")
            if len(parts) >= 4 and parts[3] in CINNAMON_MENUS:
                swapped.append(a)
                parts[3] = CINNAMON_UUID
                a = ":".join(parts)
            changed.append(a)
        if not any(len(a.split(":")) >= 4 and a.split(":")[3] == CINNAMON_UUID for a in changed):
            # No menu applet to replace: put the Start button first on the first panel.
            changed.insert(0, "panel1:left:0:%s:%d" % (CINNAMON_UUID, _free_instance(applets)))
            entry["added"] = True
        if swapped:
            entry["replaced"] = sorted(set(entry.get("replaced", [])) | set(swapped))
        _out("gsettings", "set", "org.cinnamon", "enabled-applets", _strv(changed))
        return "Cinnamon: Start button applet on the panel"
    # Put the original menu back where ours is.
    replaced = entry.get("replaced", [])
    by_pos = {":".join(r.split(":")[:3]): r for r in replaced}
    restored = []
    for a in applets:
        parts = a.split(":")
        if len(parts) >= 4 and parts[3] == CINNAMON_UUID:
            orig = by_pos.get(":".join(parts[:3]))
            if orig:
                restored.append(orig)
            elif not entry.get("added") and replaced:
                restored.append(replaced[0])
            continue
        restored.append(a)
    if not any(len(a.split(":")) >= 4 and a.split(":")[3] in CINNAMON_MENUS for a in restored):
        restored.insert(0, "panel1:left:0:menu@cinnamon.org:%d" % _free_instance(restored))
    _out("gsettings", "set", "org.cinnamon", "enabled-applets", _strv(restored))
    entry.pop("replaced", None)
    entry.pop("added", None)
    return "Cinnamon: Menu applet restored"


def _free_instance(applets):
    used = set()
    for a in applets:
        p = a.split(":")
        if len(p) >= 5 and p[4].isdigit():
            used.add(int(p[4]))
    n = 0
    while n in used:
        n += 1
    return n


# ------------------------------------------------------------------ KDE

def _kconfig_tools():
    for w, r in (("kwriteconfig6", "kreadconfig6"), ("kwriteconfig5", "kreadconfig5")):
        if shutil.which(w):
            return w, r
    return None, None


def _kwin_reconfigure():
    for tool in ("qdbus6", "qdbus", "qdbus-qt5"):
        if shutil.which(tool):
            _out(tool, "org.kde.KWin", "/KWin", "reconfigure", timeout=5)
            return
    _out("dbus-send", "--session", "--type=method_call", "--dest=org.kde.KWin", "/KWin",
         "org.kde.KWin.reconfigure", timeout=5)


def _kde(want, entry, removing=False):
    w, r = _kconfig_tools()
    if not w:
        return "KDE: kwriteconfig not found"
    _, cur = _out(r, "--file", "kwinrc", "--group", "ModifierOnlyShortcuts", "--key", "Meta")
    if want and not removing:
        if cur != KDE_META:
            entry["previous"] = cur
            _out(w, "--file", "kwinrc", "--group", "ModifierOnlyShortcuts", "--key", "Meta", KDE_META)
            _kwin_reconfigure()
        return "KDE: Meta key opens the Start menu"
    if cur == KDE_META:
        prev = entry.get("previous", "")
        if prev and prev != KDE_META:
            _out(w, "--file", "kwinrc", "--group", "ModifierOnlyShortcuts", "--key", "Meta", prev)
        else:
            _out(w, "--file", "kwinrc", "--group", "ModifierOnlyShortcuts", "--key", "Meta", "--delete")
        _kwin_reconfigure()
    entry.pop("previous", None)
    return "KDE: Meta key given back to Plasma"


# ------------------------------------------------------------------ XFCE

XFCE_PROP = "/commands/custom/Super_L"
XFCE_SHIFT_PROP = "/commands/custom/<Shift>Super_L"
XFCE_SHIFT_CMD = "winnux-startmenu --toggle --input shift_super"


def _xfce(want, entry, removing=False):
    if not shutil.which("xfconf-query"):
        return "XFCE: xfconf-query not found"
    for prop, cmd, rec in ((XFCE_PROP, XFCE_CMD, "previous"),
                           (XFCE_SHIFT_PROP, XFCE_SHIFT_CMD, "previous_shift")):
        _xfce_key(prop, cmd, rec, want and not removing, entry)
    if want and not removing:
        return "XFCE: Super key opens the Start menu"
    return "XFCE: Super key shortcut restored"


def _xfce_key(prop, cmd, rec, want, entry):
    rc, cur = _out("xfconf-query", "-c", "xfce4-keyboard-shortcuts", "-p", prop)
    cur = cur if rc == 0 else None
    if want:
        if cur != cmd:
            entry[rec] = cur
            _out("xfconf-query", "-c", "xfce4-keyboard-shortcuts", "-p", prop,
                 "-n", "-t", "string", "-s", cmd)
        return
    if cur == cmd:
        prev = entry.get(rec)
        if prev:
            _out("xfconf-query", "-c", "xfce4-keyboard-shortcuts", "-p", prop,
                 "-n", "-t", "string", "-s", prev)
        else:
            _out("xfconf-query", "-c", "xfce4-keyboard-shortcuts", "-p", prop, "-r")
    entry.pop(rec, None)

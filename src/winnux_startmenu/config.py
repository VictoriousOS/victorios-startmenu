"""Settings and per-user state.

Settings are layered: built-in defaults < /etc/winnux-startmenu/defaults.json (written by
Setup for all users) < ~/.config/winnux-startmenu/settings.json (Start Menu Settings).
Every value is validated, so a hand-edited or stale file can never make the menu fail to
start: bad values just fall back to the default.

State (pinned programs, how often programs are used, run history ...) lives in
~/.local/share/winnux-startmenu/state.json.
"""

import json
import math
import os
import re
import time

from . import SYSTEM_DEFAULTS

STYLES = ("win7", "classic", "classic2")
SKINS = ("win10", "aero", "classic", "metro")
# Options each skin offers ("Skin options" in Open-Shell), with their defaults.
SKIN_OPTIONS = {
    "win10": {},
    "aero": {"tint": True, "rounded": True, "dark_glass": False},
    "classic": {"system_colors": True, "flat": False},
    "metro": {"dark_left": False},
}
BUTTON_STYLES = ("winnux", "aero", "classic", "metro", "custom")
# What can open the menu (Controls), and what each of them can do.
INPUTS = ("click", "shift_click", "middle_click", "super", "shift_super", "hover", "hot_corner")
ACTIONS = ("menu", "win7", "classic", "classic2", "all_programs", "desktop", "nothing")

# Right-hand column of the Windows 7 style, top to bottom. Each is "link", "menu" or
# "hidden"; items that cannot be a menu treat "menu" as "link".
PLACES = ("user", "documents", "pictures", "music", "videos", "downloads", "recent", "games",
          "computer", "network", "control_panel", "devices", "default_programs", "help", "run")
# Extra items of the Classic styles.
CLASSIC_ONLY = ("pinned", "recent_programs", "programs", "favorites", "settings", "logoff",
                "shutdown", "start_settings")
BUILTINS = PLACES + CLASSIC_ONLY
MENU_CAPABLE = {"user", "documents", "pictures", "music", "videos", "downloads", "recent",
                "games", "computer", "control_panel", "pinned", "recent_programs", "programs",
                "favorites", "settings", "shutdown"}
# Items that only make sense as a menu (they have no single target to open).
MENU_ONLY = {"programs", "favorites", "settings", "shutdown"}
STRUCTURAL = ("separator", "column_break", "custom")
POWER_ACTIONS = ("shutdown", "restart", "logoff", "switch_user", "lock", "sleep", "hibernate")

_PLACE_MODES = {
    "user": "link", "documents": "link", "pictures": "link", "music": "link",
    "videos": "hidden", "downloads": "link", "recent": "menu", "games": "hidden",
    "computer": "link", "network": "hidden", "control_panel": "link",
    "devices": "link", "default_programs": "link", "help": "link", "run": "link",
}


def _it(id_, mode="link", **kw):
    d = {"id": id_, "mode": mode}
    d.update(kw)
    return d


DEFAULT_ITEMS = {
    "win7": [_it(k, _PLACE_MODES[k]) for k in PLACES[:9]] + [_it("separator")]
            + [_it(k, _PLACE_MODES[k]) for k in PLACES[9:]],
    # Windows 2000 / Open-Shell "Classic" order.
    "classic": [
        _it("pinned"), _it("separator"),
        _it("programs", "menu"), _it("favorites", "hidden"),
        _it("recent", "menu", label="Documents"), _it("settings", "menu"),
        _it("help"), _it("run"), _it("separator"),
        _it("logoff"), _it("shutdown", "menu"),
    ],
    "classic2": [
        _it("pinned"), _it("separator"), _it("recent_programs"), _it("separator"),
        _it("programs", "menu"), _it("column_break"),
        _it("user"), _it("documents", "menu"), _it("pictures"), _it("music"),
        _it("recent", "menu"), _it("separator"),
        _it("computer", "menu"), _it("control_panel", "menu"), _it("devices"),
        _it("separator"), _it("help"), _it("run"), _it("separator"),
        _it("logoff"), _it("shutdown", "menu"),
    ],
}

DEFAULTS = {
    "style": "win7",                  # win7 | classic | classic2
    "skin": "win10",                  # skin of the Windows 7 style
    "classic_skin": "win10",          # skin of the two Classic styles
    "skin_options": {k: dict(v) for k, v in SKIN_OPTIONS.items()},
    "theme": "dark",                  # dark | light (Windows 10 and Metro skins)
    "accent": "#0078d7",
    "transparency": True,
    "opacity": 93,                    # percent, when transparency is on
    "font_size": 0,                   # points; 0 = the desktop's font size
    "large_icons": True,              # 32 px icons in the main list (Windows 7 default)
    "submenu_icons": 16,              # 16 | 24: icons in submenus and All Programs
    "menu_height": 560,
    "user_picture": True,
    "banner": True,                   # the Classic styles' vertical banner
    "banner_text": "",                # "" = the name of the operating system
    "tooltips": True,
    "recent_count": 10,               # "Number of recent programs to display"
    "jumplist_count": 10,             # "Number of recent items to display in Jump Lists"
    "jumplists": True,
    "highlight_new": True,            # "Highlight newly installed programs"
    "hover_open": True,               # open All Programs / submenus when hovered
    "hover_delay": 400,               # ms
    "all_programs": "inline",         # inline | cascade (Windows 7 style)
    "sort": "folders_last",           # folders_last | folders_first | mixed
    "track_programs": True,           # "Store and display recently opened programs"
    "recent_order": "frequent",       # frequent (most used) | recent (last used first)
    "context_menus": True,
    "drag_drop": True,
    "search_box": "normal",           # normal | tab ("Tab to select") | hidden
    "search_programs": True,
    "search_settings": True,
    "search_files": True,
    "search_internet": False,
    "search_engine": "https://duckduckgo.com/?q=%s",
    "power_button": "shutdown",
    "super_key": "startmenu",         # startmenu | desktop (who owns the Super key)
    "start_button": True,             # Start button in GNOME's top bar
    "button_style": "winnux",
    "button_image": "",
    "button_text": "Start",
    "controls": {"click": "menu", "shift_click": "desktop", "middle_click": "nothing",
                 "super": "menu", "shift_super": "desktop", "hover": "nothing", "hot_corner": "nothing"},
    "animation": "fade",              # none | fade | slide | random
    "animation_ms": 120,
    "sounds": False,
    "show_all_settings": False,       # Start Menu Settings: show the advanced pages
    "win7_items": DEFAULT_ITEMS["win7"],
    "classic_items": DEFAULT_ITEMS["classic"],
    "classic2_items": DEFAULT_ITEMS["classic2"],
}

CHOICES = {
    "style": STYLES, "skin": SKINS, "classic_skin": SKINS, "theme": ("dark", "light"),
    "submenu_icons": (16, 24), "all_programs": ("inline", "cascade"),
    "sort": ("folders_last", "folders_first", "mixed"), "power_button": POWER_ACTIONS,
    "super_key": ("startmenu", "desktop"), "button_style": BUTTON_STYLES,
    "animation": ("none", "fade", "slide", "random"),
    "recent_order": ("frequent", "recent"), "search_box": ("normal", "tab", "hidden"),
}
RANGES = {
    "opacity": (50, 100), "font_size": (0, 24), "menu_height": (400, 1000),
    "recent_count": (0, 30), "jumplist_count": (0, 30), "hover_delay": (0, 2000),
    "animation_ms": (0, 1000),
}
TEXT_LIMITS = {"banner_text": 60, "search_engine": 300, "button_image": 1000, "button_text": 20}
ITEM_KEYS = ("win7_items", "classic_items", "classic2_items")
MAX_ITEMS = 200
MAX_DEPTH = 4

_HEX = re.compile(r"^#[0-9a-fA-F]{6}$")


def items_key(style):
    return {"win7": "win7_items", "classic": "classic_items", "classic2": "classic2_items"}[style]


def skin_key(style):
    return "skin" if style == "win7" else "classic_skin"


def config_home():
    return os.environ.get("XDG_CONFIG_HOME") or os.path.expanduser("~/.config")


def data_home():
    return os.environ.get("XDG_DATA_HOME") or os.path.expanduser("~/.local/share")


def settings_path():
    return os.path.join(config_home(), "winnux-startmenu", "settings.json")


def state_path():
    return os.path.join(data_home(), "winnux-startmenu", "state.json")


def _read_json(path):
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def write_json(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=1, sort_keys=True)
    os.replace(tmp, path)


def _copy(v):
    return json.loads(json.dumps(v))


def _text(v, limit):
    if not isinstance(v, str):
        return None
    v = "".join(c for c in v if c == "\t" or c >= " ")
    return v[:limit]


def validate_items(raw, style, _depth=0, _count=None):
    """A list of menu items: builtins, separators, column breaks and custom items (which
    may hold their own items when displayed as a menu). Unknown or broken entries are
    dropped; each builtin appears at most once."""
    if not isinstance(raw, list):
        return None
    count = _count if _count is not None else [0]
    seen = set()
    out = []
    allowed = set(BUILTINS) | set(STRUCTURAL)
    if style == "win7":
        allowed -= set(CLASSIC_ONLY) | {"column_break"}
    for it in raw:
        if count[0] >= MAX_ITEMS:
            break
        if not isinstance(it, dict):
            continue
        id_ = it.get("id")
        if id_ not in allowed or (_depth and id_ not in ("custom", "separator")):
            continue
        if id_ in BUILTINS:
            if id_ in seen:
                continue
            seen.add(id_)
        mode = it.get("mode", "link")
        if mode not in ("link", "menu", "hidden"):
            mode = "link"
        if id_ in MENU_ONLY and mode == "link":
            mode = "menu"
        if id_ in BUILTINS and id_ not in MENU_CAPABLE and mode == "menu":
            mode = "link"
        item = {"id": id_, "mode": mode}
        if id_ in ("separator", "column_break"):
            item["mode"] = "link" if mode != "hidden" else "hidden"
        for k, limit in (("label", 80), ("command", 1000), ("icon", 300), ("tip", 200)):
            t = _text(it.get(k), limit)
            if t:
                item[k] = t
        if id_ == "custom":
            item.setdefault("label", "New item")
            if _depth < MAX_DEPTH - 1:
                kids = validate_items(it.get("children", []), style, _depth + 1, count) or []
                if kids:
                    item["children"] = kids
        count[0] += 1
        out.append(item)
    return out


def _items_from_places(places):
    """Settings from version 1.0 kept the right-hand column as {key: mode}."""
    items = _copy(DEFAULT_ITEMS["win7"])
    for it in items:
        if it["id"] in places and places[it["id"]] in ("link", "menu", "hidden"):
            it["mode"] = places[it["id"]]
    return items


def validate(raw, base=None):
    """Merge `raw` over `base` (default DEFAULTS), keeping only valid values."""
    out = _copy(base or DEFAULTS)
    if not isinstance(raw, dict):
        return out
    if "places" in raw and "win7_items" not in raw and isinstance(raw["places"], dict):
        raw = dict(raw, win7_items=_items_from_places(raw["places"]))
    if isinstance(raw.get("search_box"), bool):          # 1.1.0 had a checkbox
        raw = dict(raw, search_box="normal" if raw["search_box"] else "hidden")
    for key, default in DEFAULTS.items():
        if key not in raw:
            continue
        v = raw[key]
        if key in CHOICES:
            if v in CHOICES[key] and type(v) is type(CHOICES[key][0]):
                out[key] = v
        elif key == "accent":
            if isinstance(v, str) and _HEX.match(v):
                out[key] = v.lower()
        elif key in TEXT_LIMITS:
            t = _text(v, TEXT_LIMITS[key])
            if t is not None:
                out[key] = t.strip() if key != "banner_text" else t
        elif key in ITEM_KEYS:
            items = validate_items(v, key.split("_items")[0])
            if items is not None:
                out[key] = items
        elif key == "skin_options":
            if isinstance(v, dict):
                for skin, opts in SKIN_OPTIONS.items():
                    given = v.get(skin)
                    if isinstance(given, dict):
                        for o in opts:
                            if isinstance(given.get(o), bool):
                                out[key][skin][o] = given[o]
        elif key == "controls":
            if isinstance(v, dict):
                for i in INPUTS:
                    if v.get(i) in ACTIONS:
                        out[key][i] = v[i]
        elif isinstance(default, bool):
            if isinstance(v, bool):
                out[key] = v
        elif isinstance(default, int):
            if isinstance(v, int) and not isinstance(v, bool):
                lo, hi = RANGES.get(key, (0, 30))
                out[key] = max(lo, min(hi, v))
    if out["button_text"] == "":
        out["button_text"] = "Start"
    return out


def system_defaults():
    return validate(_read_json(SYSTEM_DEFAULTS))


def kdeglobals_path():
    return os.path.join(config_home(), "kdeglobals")


def _look_and_feel():
    """The Plasma global theme in use: [KDE] LookAndFeelPackage of the user's kdeglobals,
    else of the system-wide ones (XDG_CONFIG_DIRS)."""
    dirs = [config_home()] + (os.environ.get("XDG_CONFIG_DIRS") or "/etc/xdg").split(":")
    for d in dirs:
        group = None
        try:
            with open(os.path.join(d, "kdeglobals"), encoding="utf-8", errors="replace") as f:
                for line in f:
                    line = line.strip()
                    if line.startswith("["):
                        group = line
                    elif group == "[KDE]" and line.startswith("LookAndFeelPackage"):
                        key, _, value = line.partition("=")
                        if key.split("[")[0].strip() == "LookAndFeelPackage" and value.strip():
                            return value.strip()
        except OSError:
            continue
    return None


def theme_defaults():
    """What the global theme asks of the Start menu: the "X-VictoriOS-StartMenu" object of
    its metadata.json (VictoriOS's Victorious 95 and 98 ask for the Classic style), or {}."""
    pkg = _look_and_feel()
    if not pkg or "/" in pkg:
        return {}
    dirs = [data_home()] + (os.environ.get("XDG_DATA_DIRS") or "/usr/local/share:/usr/share").split(":")
    for d in dirs:
        meta = _read_json(os.path.join(d, "plasma", "look-and-feel", pkg, "metadata.json"))
        if meta:
            asked = meta.get("X-VictoriOS-StartMenu")
            return asked if isinstance(asked, dict) else {}
    return {}


def base_defaults():
    """The defaults settings are measured against: the system defaults, with what the
    global theme asks for over them. So a setting nobody changed follows the theme, and a
    setting someone did change stays theirs."""
    return validate(theme_defaults(), system_defaults())


def load():
    return validate(_read_json(settings_path()), base_defaults())


def diff(settings, base=None):
    """What differs from `base` (the defaults: system and theme). Dictionaries are compared
    per key, so a change to one control or skin option doesn't pin the others."""
    base = base or base_defaults()
    out = {}
    for k, v in validate(settings, base).items():
        b = base.get(k)
        if k in ("controls",) and isinstance(v, dict):
            d = {i: a for i, a in v.items() if b.get(i) != a}
            if d:
                out[k] = d
        elif k == "skin_options":
            d = {}
            for skin, opts in v.items():
                dd = {o: x for o, x in opts.items() if b.get(skin, {}).get(o) != x}
                if dd:
                    d[skin] = dd
            if d:
                out[k] = d
        elif b != v:
            out[k] = v
    return out


def save(settings):
    """Store only what differs from the system defaults, so later changes to the
    defaults (e.g. by Setup's Change) still reach settings the user never touched."""
    write_json(settings_path(), diff(settings))


def reset():
    try:
        os.unlink(settings_path())
    except OSError:
        pass


EXPORT_TAG = "winnux-startmenu-settings"


def export_to(path, settings):
    """Backup: every setting (not only the changed ones), so it restores exactly."""
    with open(path, "w", encoding="utf-8") as f:
        json.dump({EXPORT_TAG: 1, "settings": validate(settings)}, f, indent=1, sort_keys=True)
        f.write("\n")


def import_from(path):
    """Read a backup. Returns validated settings or raises ValueError."""
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
    except OSError as e:
        raise ValueError("Cannot read %s: %s" % (path, e.strerror or e))
    except ValueError:
        raise ValueError("%s is not a settings file." % os.path.basename(path))
    if not isinstance(data, dict):
        raise ValueError("%s is not a settings file." % os.path.basename(path))
    raw = data.get("settings") if EXPORT_TAG in data else data
    if not isinstance(raw, dict):
        raise ValueError("%s is not a settings file." % os.path.basename(path))
    return validate(raw, base_defaults())


# ---------------------------------------------------------------------------- state

HALF_LIFE = 7 * 24 * 3600.0


def _strings(v):
    return [x for x in v if isinstance(x, str)] if isinstance(v, list) else []


def _number(v):
    if isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v):
        return None
    return float(v)  # a launch counts half as much a week later


class State:
    def __init__(self):
        raw = _read_json(state_path())
        self.first_run = not raw
        # a damaged file loses what it can't hold, never the menu itself
        self.pinned = list(dict.fromkeys(_strings(raw.get("pinned"))))
        usage = raw.get("usage")
        self.usage = {}
        for k, v in (usage.items() if isinstance(usage, dict) else ()):
            if isinstance(v, dict) and _number(v.get("score")) is not None:
                self.usage[k] = {"score": _number(v["score"]), "last": _number(v.get("last")) or 0.0}
        self.known_apps = set(_strings(raw.get("known_apps")))
        self.new_apps = set(_strings(raw.get("new_apps")))
        self.hidden_recent = set(_strings(raw.get("hidden_recent")))
        pins = raw.get("jump_pins")
        self.jump_pins = {k: _strings(v) for k, v in (pins.items() if isinstance(pins, dict) else ())
                          if _strings(v)}
        self.jump_hidden = set(_strings(raw.get("jump_hidden")))
        self.run_history = _strings(raw.get("run_history"))[:26]

    def save(self):
        write_json(state_path(), {
            "pinned": self.pinned,
            "usage": self.usage,
            "known_apps": sorted(self.known_apps),
            "new_apps": sorted(self.new_apps),
            "hidden_recent": sorted(self.hidden_recent),
            "jump_pins": self.jump_pins,
            "jump_hidden": sorted(self.jump_hidden),
            "run_history": self.run_history,
        })

    # Usage: an exponentially decaying launch count, like Windows' "frequently used".
    def score(self, app_id, now=None):
        u = self.usage.get(app_id)
        if not u:
            return 0.0
        dt = max(0.0, (now or time.time()) - u.get("last", 0))
        return u["score"] * math.pow(0.5, dt / HALF_LIFE)

    def record_launch(self, app_id):
        now = time.time()
        self.usage[app_id] = {"score": self.score(app_id, now) + 1.0, "last": now}
        self.hidden_recent.discard(app_id)
        self.new_apps.discard(app_id)
        self.save()

    def seed(self, app_ids):
        """First run: give a few useful programs a small score, so the list isn't empty.
        Anything the user actually opens soon outranks them."""
        then = time.time() - 3 * 24 * 3600
        for i, a in enumerate(app_ids):
            self.usage.setdefault(a, {"score": 0.5 - i * 0.01, "last": then})

    def frequent(self, available, count, order="frequent"):
        """Programs for the recent list: most used first, or last used first."""
        now = time.time()
        ids = [a for a in self.usage if a in available and a not in self.pinned
               and a not in self.hidden_recent]
        if order == "recent":
            ids.sort(key=lambda a: -self.usage[a].get("last", 0))
        else:
            ids.sort(key=lambda a: -self.score(a, now))
        return ids[:count]

    def clear_recent(self):
        self.usage = {}
        self.hidden_recent = set()
        self.save()

    def pin(self, app_id, index=None):
        if app_id in self.pinned:
            self.pinned.remove(app_id)
        if index is None or index > len(self.pinned):
            index = len(self.pinned)
        self.pinned.insert(max(0, index), app_id)
        self.save()

    def unpin(self, app_id):
        if app_id in self.pinned:
            self.pinned.remove(app_id)
            self.save()

    def update_known(self, all_ids):
        """Programs that appeared since the last check are 'newly installed'."""
        all_ids = set(all_ids)
        if not self.known_apps:
            self.known_apps = all_ids        # first run: nothing counts as new
        else:
            self.new_apps |= all_ids - self.known_apps
            self.known_apps = all_ids
        self.new_apps &= all_ids
        self.save()

    def add_run_history(self, text):
        text = text.strip()
        if not text:
            return
        if text in self.run_history:
            self.run_history.remove(text)
        self.run_history.insert(0, text)
        del self.run_history[26:]
        self.save()

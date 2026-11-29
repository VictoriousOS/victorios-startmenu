"""Skins: how the menu is drawn.

  win10    flat, square, charcoal or light grey, one accent colour (the default)
  aero     Windows 7 glass: tinted translucent frame, white program list, glossy hover
  classic  Windows 2000: grey 3D bevels, navy highlight, a vertical banner
  metro    Windows 8: solid accent colour, white text

Every rule is scoped to one menu window (.wsm-win7, .wsm-classic, .wsm-classic2) and its
submenus, so two styles with different skins can be open in one session; and the rules
reset the bits of the system GTK theme (gradients, rounded buttons, shadows) that would
otherwise leak in.
"""

FONT = '"Segoe UI", "Selawik", "Noto Sans", "Cantarell", "Ubuntu", sans-serif'
CLASSIC_FONT = '"Tahoma", "Microsoft Sans Serif", "Liberation Sans", "DejaVu Sans", "Noto Sans", sans-serif'

SKIN_LABELS = {"win10": "Windows 10", "aero": "Windows Aero", "classic": "Classic", "metro": "Metro"}
SKIN_OPTION_LABELS = {
    "tint": "Tint the glass with the accent colour",
    "rounded": "Rounded corners",
    "dark_glass": "Darker glass",
    "system_colors": "Windows 2000 colours (navy highlight) instead of the accent colour",
    "flat": "Flat (Windows XP classic) instead of 3D bevels",
    "dark_left": "Darker program list",
}

WIN10 = {
    "dark": {
        "left": (31, 31, 31), "right": (43, 43, 43), "text": "#ffffff", "dim": "#a6a6a6",
        "hover": "rgba(255,255,255,0.11)", "press": "rgba(255,255,255,0.19)",
        "line": "rgba(255,255,255,0.09)", "border": "rgba(255,255,255,0.14)",
        "entry_bg": "#f2f2f2", "entry_fg": "#000000", "entry_hint": "#6b6b6b",
        "popup": "#2b2b2b", "header": "#a6a6a6", "scroll": "rgba(255,255,255,0.28)",
    },
    "light": {
        "left": (242, 242, 242), "right": (228, 228, 228), "text": "#000000", "dim": "#5c5c5c",
        "hover": "rgba(0,0,0,0.07)", "press": "rgba(0,0,0,0.14)",
        "line": "rgba(0,0,0,0.09)", "border": "rgba(0,0,0,0.20)",
        "entry_bg": "#ffffff", "entry_fg": "#000000", "entry_hint": "#6b6b6b",
        "popup": "#f2f2f2", "header": "#5c5c5c", "scroll": "rgba(0,0,0,0.30)",
    },
}
# Kept for anything that imported the old name.
PALETTES = WIN10


def _rgb(hexcolor):
    h = hexcolor.lstrip("#")
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


def accent_rgba(hexcolor, alpha):
    r, g, b = _rgb(hexcolor)
    return "rgba(%d,%d,%d,%.2f)" % (r, g, b, alpha)


def _mix(hexcolor, other, t):
    a, b = _rgb(hexcolor), _rgb(other)
    return "#%02x%02x%02x" % tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))


def _rgba(rgb, alpha):
    return "rgba(%d,%d,%d,%.2f)" % (tuple(rgb) + (alpha,))


def skin_of(settings, style):
    return settings["skin"] if style == "win7" else settings["classic_skin"]


def banner_colors(settings, style):
    """Top and bottom colour of the Classic styles' banner, and its text colour."""
    skin = skin_of(settings, style)
    acc = settings["accent"]
    if skin == "classic" and settings["skin_options"]["classic"]["system_colors"]:
        return "#000080", "#1084d0", "#ffffff"
    if skin == "win10":
        dark = settings["theme"] == "dark"
        return (_mix(acc, "#000000", 0.35), acc, "#ffffff") if dark else (acc, _mix(acc, "#ffffff", 0.35), "#ffffff")
    return _mix(acc, "#000000", 0.45), acc, "#ffffff"


def css(settings, composited, style="win7"):
    skin = skin_of(settings, style)
    alpha = settings["opacity"] / 100.0 if settings["transparency"] and composited else 1.0
    opts = settings["skin_options"].get(skin, {})
    v = {"S": ".wsm-" + style, "P": ".wsm-popup-" + style, "font": FONT,
         "font_size": "font-size: %dpt;" % settings["font_size"] if settings["font_size"] else "",
         "radius": "0", "row_radius": "0", "hover_border": "transparent", "extra": ""}
    acc = settings["accent"]
    v.update(acc=acc, acc_soft=accent_rgba(acc, 0.32), acc_hover=accent_rgba(acc, 0.48),
             acc_strong=accent_rgba(acc, 0.85))
    globals()["_" + skin](v, settings, opts, alpha, composited)
    v["extra"] = v["extra"] % v
    return (TEMPLATE % v).encode()


def _win10(v, s, opts, alpha, composited):
    p = WIN10[s["theme"]]
    v.update(p)
    v.update(left=_rgba(p["left"], alpha), right=_rgba(p["right"], min(1.0, alpha + 0.02)),
             panel="transparent", panel_border="transparent", right_text=p["text"], right_dim=p["dim"],
             right_hover=p["hover"], sel_text=p["text"], popup_text=p["text"], popup_hover=p["hover"],
             power_bg=p["press"], power_hover=v["acc_strong"], power_text=p["text"],
             entry_border="transparent", entry_radius="0", text_shadow="none")


def _metro(v, s, opts, alpha, composited):
    acc = s["accent"]
    left = _mix(acc, "#000000", 0.25) if opts.get("dark_left") else acc
    v.update(left=_rgba(_rgb(left), alpha), right=_rgba(_rgb(_mix(acc, "#000000", 0.12)), alpha),
             panel="transparent", panel_border="transparent",
             text="#ffffff", dim="rgba(255,255,255,0.75)", right_text="#ffffff",
             right_dim="rgba(255,255,255,0.75)", hover="rgba(255,255,255,0.18)",
             press="rgba(255,255,255,0.30)", right_hover="rgba(255,255,255,0.18)", sel_text="#ffffff",
             line="rgba(255,255,255,0.25)", border=_mix(acc, "#000000", 0.35),
             entry_bg="#ffffff", entry_fg="#000000", entry_hint="#6b6b6b", entry_border="transparent",
             entry_radius="0", popup=_mix(acc, "#000000", 0.2), popup_text="#ffffff",
             popup_hover="rgba(255,255,255,0.2)", header="rgba(255,255,255,0.8)",
             scroll="rgba(255,255,255,0.45)", power_bg="rgba(0,0,0,0.25)",
             power_hover="rgba(255,255,255,0.25)", power_text="#ffffff", text_shadow="none",
             acc_soft="rgba(255,255,255,0.22)", acc_hover="rgba(255,255,255,0.32)")
    v["acc"] = "#ffffff"


def _aero(v, s, opts, alpha, composited):
    acc = s["accent"] if opts.get("tint") else "#4a7fb0"
    base = _mix(acc, "#000000", 0.55 if opts.get("dark_glass") else 0.25)
    glass_a = max(0.55, alpha - 0.2) if composited and s["transparency"] else 1.0
    v.update(left=_rgba(_rgb(base), glass_a), right="transparent",
             panel="#ffffff", panel_border="rgba(0,0,0,0.55)",
             text="#000000", dim="#5c5c5c", right_text="#ffffff", right_dim="rgba(255,255,255,0.8)",
             hover="#e5f1fb", press="#cce4f7", right_hover="rgba(255,255,255,0.20)",
             sel_text="#000000", line="rgba(0,0,0,0.12)", border="rgba(0,0,0,0.6)",
             entry_bg="#ffffff", entry_fg="#000000", entry_hint="#6d6d6d",
             entry_border="rgba(0,0,0,0.45)", entry_radius="3px",
             popup="#f5f6f7", popup_text="#000000", popup_hover="#e5f1fb", header="#1e395b",
             scroll="rgba(0,0,0,0.3)", power_bg="rgba(255,255,255,0.22)",
             power_hover="rgba(255,255,255,0.38)", power_text="#ffffff",
             row_radius="3px", hover_border="#7da2ce",
             text_shadow="0 0 6px rgba(0,0,0,0.75)",
             acc_soft="rgba(255,236,150,0.55)", acc_hover="rgba(255,226,120,0.75)")
    v["radius"] = "7px" if opts.get("rounded") and composited else "0"
    v["extra"] = """
%(S)s .wsm-frame { background-image: linear-gradient(to bottom, rgba(255,255,255,0.28),
                   rgba(255,255,255,0.06) 40%%, rgba(255,255,255,0.0) 60%%, rgba(255,255,255,0.12));
                   box-shadow: inset 0 0 0 1px rgba(255,255,255,0.35); }
%(S)s .left-panel row.item:selected, %(S)s .left-panel row.item.held,
%(S)s.cascade row.item:selected, %(S)s.cascade row.item.held {
    background-image: linear-gradient(to bottom, #f2f8fd, #dcebfc); border-color: %(hover_border)s; }
%(S)s .right row.item:selected, %(S)s .right row.item.held {
    border-color: rgba(255,255,255,0.55);
    background-image: linear-gradient(to bottom, rgba(255,255,255,0.32), rgba(255,255,255,0.10)); }
%(S)s .right label { text-shadow: %(text_shadow)s; }
%(S)s .power, %(S)s .power-arrow { border: 1px solid rgba(0,0,0,0.5); border-radius: 3px;
    box-shadow: inset 0 0 0 1px rgba(255,255,255,0.35);
    background-image: linear-gradient(to bottom, rgba(255,255,255,0.35), rgba(255,255,255,0.08) 50%%,
                      rgba(0,0,0,0.08) 51%%, rgba(255,255,255,0.15)); }
%(S)s .power { border-top-right-radius: 0; border-bottom-right-radius: 0; }
%(S)s .power-arrow { border-top-left-radius: 0; border-bottom-left-radius: 0; border-left-width: 0; }
%(S)s .power label { text-shadow: %(text_shadow)s; }
%(S)s .allprograms:hover { background-image: linear-gradient(to bottom, #f2f8fd, #dcebfc); }
%(S)s .left-panel { box-shadow: 0 0 0 1px rgba(255,255,255,0.35); margin: 7px 0 0 7px; }
%(S)s .classic-col.left-panel { margin: 7px 0 7px 0; }
%(S)s.cascade .wsm-frame, %(S)s.cascade .wsm-frame { background-image: none; box-shadow: none; }
%(P)s menuitem:hover { background-image: linear-gradient(to bottom, #f2f8fd, #dcebfc);
    border: 1px solid #7da2ce; border-radius: 3px; }
"""


def _classic(v, s, opts, alpha, composited):
    sysc = opts.get("system_colors", True)
    flat = opts.get("flat", False)
    sel = ("#316ac5" if flat else "#0a246a") if sysc else s["accent"]
    face = "#ece9d8" if flat and sysc else "#d4d0c8"
    v.update(font=CLASSIC_FONT, left=face, right=face, panel="transparent", panel_border="transparent",
             text="#000000", dim="#404040", right_text="#000000", right_dim="#404040",
             hover=sel, press=sel, right_hover=sel, sel_text="#ffffff",
             line="#808080", border="#404040", entry_bg="#ffffff", entry_fg="#000000",
             entry_hint="#808080", entry_border="#808080", entry_radius="0",
             popup=face, popup_text="#000000", popup_hover=sel, header="#404040",
             scroll="rgba(0,0,0,0.35)", power_bg=face, power_hover=face, power_text="#000000",
             text_shadow="none", acc=sel, acc_soft=accent_rgba(sel if sel.startswith("#") else "#0a246a", 0.25),
             acc_hover=sel)
    if flat:
        bevel = "border: 1px solid #808080;"
        raised = "border: 1px solid #808080;"
        sunken = "border: 1px solid #7f9db9;"
    else:
        bevel = ("border-style: solid; border-width: 1px; border-color: #ffffff #404040 #404040 #ffffff;"
                 " box-shadow: inset -1px -1px #808080, inset 1px 1px #dfdfdf;")
        raised = bevel
        sunken = ("border-style: solid; border-width: 1px; border-color: #808080 #ffffff #ffffff #808080;"
                  " box-shadow: inset 1px 1px #404040;")
    v["extra"] = """
%%(S)s .wsm-frame { %s }
%%(S)s.cascade .wsm-frame { %s }
%%(S)s entry { %s }
%%(S)s .power, %%(S)s .power-arrow { %s }
%%(S)s .power:hover, %%(S)s .power-arrow:hover { background-color: %%(left)s; }
%%(S)s .power:active, %%(S)s .power-arrow:active { %s }
%%(S)s row.item:selected label, %%(S)s row.item.held label,
%%(S)s row.item:selected image, %%(S)s row.item.held image {
    color: #ffffff; }
%%(S)s .hline { background-color: #808080; border-bottom: 1px solid #ffffff; min-height: 1px; }
%%(S)s .right { border-left: 1px solid #808080; box-shadow: inset 1px 0 #ffffff; }
%%(S)s .allprograms:hover { background-color: %%(hover)s; }
%%(S)s .allprograms:hover label { color: #ffffff; }
%%(P)s { %s }
%%(P)s menuitem:hover label { color: #ffffff; }
""" % (bevel, raised, sunken, raised, sunken, raised)


TEMPLATE = """
%(S)s, %(S)s * { font-family: %(font)s; %(font_size)s text-shadow: none; -gtk-icon-shadow: none;
                 outline-color: transparent; }
window%(S)s { background-color: transparent; }
%(S)s .wsm-frame { background-color: %(left)s; border: 1px solid %(border)s;
                   border-radius: %(radius)s; }
%(S)s.cascade .wsm-frame { background-color: %(popup)s; border-radius: 0; padding: 2px 0; }
%(S)s.cascade label { color: %(popup_text)s; }
%(S)s .left { background-color: transparent; }
%(S)s .left-panel { background-color: %(panel)s; border: 1px solid %(panel_border)s;
                    border-radius: %(radius)s; }
%(S)s .right { background-color: %(right)s; }
%(S)s label { color: %(text)s; }
%(S)s .right label { color: %(right_text)s; }
%(S)s .dim, %(S)s .dim label { color: %(dim)s; }

%(S)s list, %(S)s row, %(S)s viewport, %(S)s scrolledwindow {
    background-color: transparent; background-image: none; border: none; box-shadow: none; }
%(S)s row { padding: 0; margin: 0; border-radius: 0; transition: none; min-height: 0; }
%(S)s row.item { padding: 4px 8px; border: 1px solid transparent; border-radius: %(row_radius)s; }
%(S)s row.item.small { padding: 3px 8px; }
%(S)s .right row.item { padding: 7px 11px; }
%(S)s .classic-col row.item { padding: 3px 6px; }
%(S)s .left-panel row.item, %(S)s.cascade row.item { margin: 0 3px; }
%(S)s row.item:selected, %(S)s row.item.held {
    background-color: %(hover)s; }
%(S)s .right row.item:selected, %(S)s .right row.item.held {
    background-color: %(right_hover)s; }
%(S)s.cascade row.item:selected, %(S)s.cascade row.item.held {
    background-color: %(popup_hover)s; }
%(S)s row.item:active { background-color: %(press)s; }
%(S)s row.item:selected label { color: %(sel_text)s; }
%(S)s .right row.item:selected label { color: %(right_text)s; }
%(S)s row.item.new { background-color: %(acc_soft)s; }
%(S)s row.item.new:selected { background-color: %(acc_hover)s; }
%(S)s row.header { padding: 10px 10px 4px 10px; }
%(S)s row.header label { color: %(header)s; font-weight: bold; font-size: 0.82em; }
%(S)s row.sep { padding: 4px 8px; }
%(S)s .hline { background-color: %(line)s; min-height: 1px; }
%(S)s .vline { background-color: %(line)s; min-width: 1px; }

%(S)s .jumpbtn { padding: 0 6px; border-left: 1px solid transparent; }
%(S)s row.item:selected .jumpbtn { border-left-color: %(line)s; }
%(S)s .jumpbtn.open { background-color: %(press)s; }
%(S)s .subarrow image, %(S)s .jumpbtn image { color: %(dim)s; }

%(S)s button { background-image: none; background-color: transparent; border: none;
               border-radius: 0; box-shadow: none; padding: 6px 10px; min-height: 0;
               color: %(text)s; }
%(S)s button:hover { background-color: %(hover)s; }
%(S)s button:active, %(S)s button:checked { background-color: %(press)s; }
%(S)s button label { color: %(text)s; }
%(S)s .allprograms { padding: 9px 10px; border-radius: %(row_radius)s; }
%(S)s .allprograms.new { background-color: %(acc_soft)s; }
%(S)s .power { background-color: %(power_bg)s; padding: 6px 14px; }
%(S)s .power label { color: %(power_text)s; }
%(S)s .power:hover { background-color: %(power_hover)s; }
%(S)s .power-arrow { background-color: %(power_bg)s; padding: 6px 6px;
                     border-left: 1px solid %(line)s; }
%(S)s .power-arrow image { color: %(power_text)s; }
%(S)s .power-arrow:hover { background-color: %(power_hover)s; }

%(S)s entry { background-image: none; background-color: %(entry_bg)s; color: %(entry_fg)s;
              caret-color: %(entry_fg)s; border: 1px solid %(entry_border)s;
              border-radius: %(entry_radius)s; box-shadow: none; padding: 5px 8px; min-height: 22px; }
%(S)s entry:focus { border-color: %(acc)s; }
%(S)s entry image { color: %(entry_hint)s; }
%(S)s entry selection { background-color: %(acc)s; color: #ffffff; }

%(S)s .userpic { margin: 14px 0 6px 0; }
%(S)s .username label { font-weight: bold; }

%(S)s scrollbar { background-color: transparent; border: none; }
%(S)s scrollbar slider { background-color: %(scroll)s; border-radius: 0; min-width: 4px;
                         min-height: 24px; border: none; }
%(S)s scrollbar:hover slider { min-width: 8px; }

%(P)s, %(P)s menu, menu%(P)s, %(P)s.menu {
    background-color: %(popup)s; border: 1px solid %(border)s; border-radius: 0;
    padding: 2px 0; box-shadow: none; }
%(P)s menuitem { padding: 6px 22px 6px 12px; color: %(popup_text)s; border-radius: 0;
                 font-family: %(font)s; %(font_size)s text-shadow: none; border: 1px solid transparent; }
%(P)s menuitem label, %(P)s menuitem accelerator { color: %(popup_text)s; }
%(P)s menuitem:hover { background-color: %(popup_hover)s; }
%(P)s menuitem:disabled label { color: %(dim)s; }
%(P)s menuitem arrow { color: %(dim)s; }
%(P)s separator { background-color: %(line)s; margin: 3px 0; min-height: 1px; }
%(extra)s
"""

RUN_CSS = b"""
.wsm-run .banner { padding: 16px 16px 6px 16px; }
.wsm-run .body { padding: 4px 16px 10px 16px; }
.wsm-run .buttons { padding: 10px 12px 12px 12px; }
.wsm-run .buttons button { min-width: 84px; }
.wsm-run .error { color: #b00020; }
"""

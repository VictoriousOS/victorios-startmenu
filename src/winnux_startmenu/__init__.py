"""Winnux Start Menu - a classic Start menu for Linux: Windows 7 and Classic styles, skinnable."""

VERSION = "1.3.1"

LIB_DIR = "/usr/lib/winnux-startmenu"
LIBEXEC_DIR = "/usr/libexec/winnux-startmenu"
SYSTEM_DEFAULTS = "/etc/winnux-startmenu/defaults.json"
DATA_DIR = "/usr/share/winnux-startmenu"

BUS_NAME = "org.winnux.StartMenu"
OBJECT_PATH = "/org/winnux/StartMenu"
INTERFACE = "org.winnux.StartMenu"

DBUS_XML = """
<node>
  <interface name="org.winnux.StartMenu">
    <method name="Toggle"/>
    <method name="ToggleAt"><arg type="s" name="anchor" direction="in"/></method>
    <method name="Activate">
      <arg type="s" name="anchor" direction="in"/>
      <arg type="s" name="input" direction="in"/>
      <arg type="s" name="result" direction="out"/>
    </method>
    <method name="ShowStyle"><arg type="s" name="style" direction="in"/></method>
    <method name="Show"/>
    <method name="ShowAt"><arg type="s" name="anchor" direction="in"/></method>
    <method name="Pin"><arg type="as" name="uris" direction="in"/></method>
    <method name="Hide"/>
    <method name="RunDialog"/>
    <method name="Reload"/>
    <signal name="VisibilityChanged"><arg type="b" name="visible"/></signal>
    <property name="Visible" type="b" access="read"/>
  </interface>
</node>
"""

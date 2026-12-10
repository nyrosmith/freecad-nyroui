# SPDX-License-Identifier: MIT
"""Applies the Nyro UI theme (dark or light) to the whole FreeCAD interface.

Built on FreeCAD's own theme mechanism instead of replacing it:
- FreeCAD's stylesheet (FreeCAD.qss of the installed version) plus Nyro UI's
  additions is written to the user data folder and used as the stylesheet.
- FreeCAD's parameter file of the matching theme plus Nyro UI's token values
  is written next to it and used as theme parameter file. FreeCAD replaces
  the tokens in the stylesheet and in its overlay stylesheet with these values.
  FreeCAD's own overlay stylesheet is selected for that.
- The remaining parameters of FreeCAD's matching preference pack (3D view,
  sketcher and editor colors) are applied, then Nyro UI's 3D view colors.

Every parameter change goes through ParamChanges and is undone exactly on
deactivation, which also makes FreeCAD reload the original theme.
"""

import json
import os
import re
# Parses only preference packs of the FreeCAD installation, never user input.
import xml.etree.ElementTree as ET  # nosec B405

import FreeCAD as App

from ...core import palette, paths, settings
from ...core.params import ParamChanges

MAIN_WINDOW = "User parameter:BaseApp/Preferences/MainWindow"
VIEW = "User parameter:BaseApp/Preferences/View"
PACK_TYPES = {"FCBool": "Boolean", "FCInt": "Integer", "FCUInt": "Unsigned",
              "FCFloat": "Float", "FCText": "String"}


def _freecad_gui_dir(*parts: str) -> str:
    return os.path.join(App.getResourceDir(), "Gui", *parts)


def _color_to_unsigned(hex_color: str) -> int:
    """'#rrggbb' -> FreeCAD's packed 0xRRGGBBAA parameter value."""
    value = hex_color.lstrip("#")
    return (int(value, 16) << 8) | 0xFF


def resolve_variant(setting: str) -> str:
    """'dark' or 'light' for the theme setting; '' if the theme is off."""
    if setting in ("dark", "light"):
        return setting
    if setting == "auto":
        dark = _freecad_theme_is_dark()
        if dark is None:
            dark = palette.current().is_dark
        return "dark" if dark else "light"
    return ""


def _freecad_theme_is_dark():
    """Brightness of the FreeCAD theme selected in the preferences, None if unknown.

    Read from the theme's parameter file rather than the live palette, which
    may still show the Nyro UI theme while FreeCAD reloads its own.
    """
    name = App.ParamGet(MAIN_WINDOW).GetString("Theme", "")
    candidates = [
        os.path.join(App.getUserAppDataDir(), "Gui", "Stylesheets", "parameters", name + ".yaml"),
        _freecad_gui_dir("Stylesheets", "parameters", name + ".yaml"),
    ]
    for path in candidates:
        if not os.path.exists(path):
            continue
        with open(path, encoding="utf-8") as f:
            match = re.search(r'^PrimaryColor:\s*"?(#[0-9a-fA-F]{6})', f.read(), re.MULTILINE)
        if match:
            r, g, b = (int(match.group(1)[i:i + 2], 16) for i in (1, 3, 5))
            return (0.299 * r + 0.587 * g + 0.114 * b) < 128
    return None


# FreeCAD reads View/BackgroundColor with different defaults: the 3D view
# uses 3940932863, the stylesheet token @BackgroundColor uses 0 (black). After
# the parameter was set and removed again, tabs styled with that token turn
# black. Restoring FreeCAD's 3D view default instead of removing avoids that.
OVERLAY_STYLESHEET = "Freecad Overlay.qss"
ABSENT_DEFAULTS = {(VIEW, "Unsigned", "BackgroundColor"): 3940932863}


class Theme:
    name = "theme"

    def __init__(self):
        self._changes = ParamChanges(ABSENT_DEFAULTS)

    def activate(self) -> None:
        variant = resolve_variant(settings.theme())
        if not variant:
            return
        with open(paths.resource("themes", variant + ".json"), encoding="utf-8") as f:
            definition = json.load(f)
        base = definition["base"]
        self._apply_preference_pack(base)
        for name, (kind, value) in definition.get("view", {}).items():
            if kind == "Color":
                self._changes.set(VIEW, "Unsigned", name, _color_to_unsigned(value))
            else:
                self._changes.set(VIEW, kind, name, value)
        parameters = self._write_parameters(base, definition.get("tokens", {}), variant)
        stylesheet = self._write_stylesheet()
        self._changes.set(MAIN_WINDOW, "String", "QtStyle", "FreeCAD")
        self._changes.set(MAIN_WINDOW, "String", "ThemeStyleParametersFile", parameters)
        # The tokens are made for FreeCAD's own overlay stylesheet. A theme addon's
        # overlay stylesheet may be missing (e.g. renamed by an update), which
        # leaves the overlay panels without their transparent style.
        self._changes.set(MAIN_WINDOW, "String", "OverlayActiveStyleSheet", OVERLAY_STYLESHEET)
        # Changing the stylesheet parameter makes FreeCAD reload stylesheet,
        # theme parameters and overlay style; it is therefore set last.
        self._changes.set(MAIN_WINDOW, "String", "StyleSheet", stylesheet)

    def deactivate(self) -> None:
        self._changes.restore()

    # Files -----------------------------------------------------------------------

    def _write_parameters(self, base: str, tokens: dict, variant: str) -> str:
        """FreeCAD's theme parameter file with Nyro UI's token values merged in."""
        source = _freecad_gui_dir("Stylesheets", "parameters", base + ".yaml")
        lines, seen = [], set()
        with open(source, encoding="utf-8") as f:
            for line in f.read().splitlines():
                match = re.match(r"^([A-Za-z0-9_]+):", line)
                if match and match.group(1) in tokens:
                    key = match.group(1)
                    line = '%s: "%s"' % (key, tokens[key])
                    seen.add(key)
                lines.append(line)
        lines += ['%s: "%s"' % (k, v) for k, v in tokens.items() if k not in seen]
        target = paths.user_dir("theme")
        os.makedirs(target, exist_ok=True)
        path = os.path.join(target, "Nyro UI %s.yaml" % variant)
        with open(path, "w", encoding="utf-8") as f:
            f.write("\n".join(lines) + "\n")
        return path

    def _write_stylesheet(self) -> str:
        """FreeCAD's stylesheet of the running version plus Nyro UI's additions."""
        with open(_freecad_gui_dir("Stylesheets", "FreeCAD.qss"), encoding="utf-8") as f:
            content = f.read()
        with open(paths.resource("themes", "additions.qss"), encoding="utf-8") as f:
            content += "\n\n" + f.read()
        target = paths.user_dir("theme")
        os.makedirs(target, exist_ok=True)
        path = os.path.join(target, "NyroUI.qss")
        with open(path, "w", encoding="utf-8") as f:
            f.write(content)
        return path

    # Preference pack --------------------------------------------------------------

    def _apply_preference_pack(self, pack: str) -> None:
        """Applies the colors of FreeCAD's own pack (3D view, sketcher, editor).

        Main window and theme accent settings of the pack are skipped: Nyro UI
        sets the stylesheet itself and defines the accent color in its tokens.
        The accent parameters are also read by FreeCAD's stylesheet with a
        default of black, so removing them again on restore would leave
        black areas.
        """
        path = _freecad_gui_dir("PreferencePacks", pack, pack + ".cfg")
        if not os.path.exists(path):
            return
        root = ET.parse(path).getroot()  # nosec B314
        for group_path, element in _walk(root.find("FCParamGroup"), "User parameter:"):
            if group_path.endswith(("/MainWindow", "/Themes")):
                continue
            kind = PACK_TYPES.get(element.tag)
            if kind is None:
                continue
            value = _pack_value(kind, element)
            if value is not None:
                self._changes.set(group_path, kind, element.get("Name"), value)


def _walk(group, prefix: str):
    """Yields (parameter group path, leaf element) for a preference pack tree."""
    for child in group:
        if child.tag == "FCParamGroup":
            name = child.get("Name")
            path = prefix + name if prefix.endswith(":") else prefix + "/" + name
            yield from _walk(child, path)
        else:
            yield prefix, child


def _pack_value(kind: str, element):
    raw = element.get("Value") if kind != "String" else (element.text or "")
    try:
        if kind == "Boolean":
            return raw == "1"
        if kind in ("Integer", "Unsigned"):
            return int(raw)
        if kind == "Float":
            return float(raw)
        return raw
    except (TypeError, ValueError):
        return None

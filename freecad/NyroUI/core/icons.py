# SPDX-License-Identifier: MIT
"""Icon lookup with optional per-command overrides.

By default the icon FreeCAD defines for a command is used. If an SVG named
<command id>.svg exists in the user override folder (NyroUI/icons) or in the
bundled resources/icons/commands folder, it replaces the FreeCAD icon. Override
SVGs drawn with fill/stroke "currentColor" are tinted with the theme's text
color so that monochrome icons work in light and dark themes.
"""

import os

from PySide import QtCore, QtGui

from . import paths

_cache = {}


def override_path(command_id: str) -> str:
    for folder in (paths.user_dir("icons"), paths.resource("icons", "commands")):
        candidate = os.path.join(folder, command_id + ".svg")
        if os.path.exists(candidate):
            return candidate
    return ""


def command_icon(command_id: str, fallback: QtGui.QIcon, tint: QtGui.QColor) -> QtGui.QIcon:
    path = override_path(command_id)
    if not path:
        return fallback
    key = (path, tint.name())
    if key not in _cache:
        _cache[key] = _tinted_svg_icon(path, tint)
    return _cache[key]


def _tinted_svg_icon(path: str, tint: QtGui.QColor) -> QtGui.QIcon:
    with open(path, encoding="utf-8") as f:
        svg = f.read().replace("currentColor", tint.name())
    pixmap = QtGui.QPixmap()
    pixmap.loadFromData(QtCore.QByteArray(svg.encode("utf-8")), "SVG")
    return QtGui.QIcon(pixmap)


def bundled_icon(name: str, tint: QtGui.QColor) -> QtGui.QIcon:
    """Nyro UI's own monochrome UI icons, tinted for the active theme."""
    path = paths.resource("icons", name)
    key = (path, tint.name())
    if key not in _cache:
        _cache[key] = _tinted_svg_icon(path, tint)
    return _cache[key]


def clear_cache() -> None:
    _cache.clear()


NODE_ICONS = ("star", "heart", "bolt", "bookmark", "wrench", "flag", "more")


def node_icon(icon: str, tint: QtGui.QColor) -> QtGui.QIcon:
    """Icon of a custom ring node: a bundled name (NODE_ICONS) or an SVG path.
    A null icon if the file is missing."""
    path = paths.resource("icons", "ring", icon + ".svg") if icon in NODE_ICONS else icon
    if not path or not os.path.isfile(path):
        return QtGui.QIcon()
    key = (path, tint.name())
    if key not in _cache:
        _cache[key] = _tinted_svg_icon(path, tint)
    return _cache[key]

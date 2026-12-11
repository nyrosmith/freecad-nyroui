# SPDX-License-Identifier: MIT
"""Colors derived from the active FreeCAD theme.

Components never hard-code colors. They read them from here, so they follow
whatever theme (light, dark or third party) is active.
"""

from dataclasses import dataclass

from typing import Callable

import FreeCAD as App
from PySide import QtCore, QtGui

from . import mainwindow


@dataclass(frozen=True)
class Colors:
    window: QtGui.QColor
    text: QtGui.QColor
    muted_text: QtGui.QColor
    border: QtGui.QColor
    hover: QtGui.QColor
    pressed: QtGui.QColor
    accent: QtGui.QColor
    accent_text: QtGui.QColor
    is_dark: bool


def _mix(a: QtGui.QColor, b: QtGui.QColor, t: float) -> QtGui.QColor:
    return QtGui.QColor(
        round(a.red() + (b.red() - a.red()) * t),
        round(a.green() + (b.green() - a.green()) * t),
        round(a.blue() + (b.blue() - a.blue()) * t),
    )


def current() -> Colors:
    pal = mainwindow.main_window().palette()
    window = pal.color(QtGui.QPalette.ColorRole.Window)
    text = pal.color(QtGui.QPalette.ColorRole.WindowText)
    accent = pal.color(QtGui.QPalette.ColorRole.Highlight)
    is_dark = window.lightnessF() < 0.5
    return Colors(
        window=window,
        text=text,
        muted_text=_mix(text, window, 0.35),
        border=_mix(text, window, 0.8),
        hover=_mix(text, window, 0.9),
        pressed=_mix(text, window, 0.82),
        accent=accent,
        accent_text=pal.color(QtGui.QPalette.ColorRole.HighlightedText),
        is_dark=is_dark,
    )


def elevated(colors: Colors) -> QtGui.QColor:
    """Surface of things that float over the 3D view (overlay card, tree
    pills). Raised surfaces are lighter than what is below them: in dark
    themes a step towards the text color, in light themes the base color
    (white), since the window color is close to the 3D view's background."""
    if colors.is_dark:
        return _mix(colors.window, colors.text, 0.09)
    return mainwindow.main_window().palette().color(QtGui.QPalette.ColorRole.Base)


def mix(a: QtGui.QColor, b: QtGui.QColor, t: float) -> QtGui.QColor:
    """a moved by the fraction t towards b."""
    return _mix(a, b, t)


THEMES = "User parameter:BaseApp/Preferences/Themes"


def strong_accent(colors: Colors) -> QtGui.QColor:
    """FreeCAD's theme accent color (Preferences > Display > Theme), for marks
    that must stand out. The palette's Highlight is the selection background,
    which is pale in light themes; it is the fallback."""
    value = App.ParamGet(THEMES).GetUnsigned("ThemeAccentColor1", 0)
    if not value:
        return colors.accent
    return QtGui.QColor((value >> 24) & 0xFF, (value >> 16) & 0xFF, (value >> 8) & 0xFF)


class PaletteWatcher(QtCore.QObject):
    """Calls back once the main window's colors changed, e.g. after a theme switch.

    FreeCAD applies themes asynchronously and in several steps, so the
    callback runs shortly after the last palette or style change and only if
    the resulting colors really differ.
    """

    def __init__(self, on_change: Callable[[], None]):
        super().__init__()
        self._on_change = on_change
        self._colors = current()
        self._timer = QtCore.QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.setInterval(150)
        self._timer.timeout.connect(self._check)
        mainwindow.main_window().installEventFilter(self)

    def stop(self) -> None:
        self._timer.stop()
        mainwindow.main_window().removeEventFilter(self)

    def eventFilter(self, _watched, event) -> bool:  # noqa: N802 - Qt API
        if event.type() in (QtCore.QEvent.Type.PaletteChange, QtCore.QEvent.Type.StyleChange):
            self._timer.start()
        return False

    def _check(self) -> None:
        colors = current()
        if colors != self._colors:
            self._colors = colors
            self._on_change()

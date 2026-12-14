# SPDX-License-Identifier: MIT
"""Switches between the Nyro UI UI and FreeCAD's original UI.

Each component changes one aspect of the UI and must be able to undo its own
changes exactly. The mode activates components in order and deactivates them
in reverse order, so later components can rely on earlier ones.
"""

from typing import Protocol

import FreeCAD as App
from PySide import QtCore

from .components.chrome import Chrome
from .components.error_hints import ErrorHints
from .components.face_edit import FaceEdit
from .components.feature_preview import FeaturePreview
from .components.image_pin import ImagePin
from .components.isolate import Isolate
from .components.navicube import NaviCube
from .components.overlay import Overlay
from .components.ribbon.component import Ribbon
from .components.ringmenu.component import RingMenuComponent
from .components.selection_info import SelectionInfo
from .components.theme.component import Theme
from .components.tree_style import TreeStyle
from .core import mainwindow, settings


class Component(Protocol):
    name: str

    def activate(self) -> None: ...

    def deactivate(self) -> None: ...


class UiMode:
    def __init__(self):
        isolate = Isolate()
        self._components = [
            Chrome(), Theme(), Overlay(), TreeStyle(), NaviCube(), Ribbon(), RingMenuComponent(), FaceEdit(),
            SelectionInfo(), ErrorHints(), isolate, FeaturePreview(isolate), ImagePin(),
        ]
        self._active = []
        self._close_connection = None

    @property
    def is_active(self) -> bool:
        return bool(self._active)

    def start(self) -> None:
        """Called once after FreeCAD's GUI is up. Restores the last used mode."""
        self._close_connection = mainwindow.connect_main_window_closed(self._on_main_window_closed)
        if settings.is_enabled():
            self.activate()

    def active_component(self, name: str):
        """The named component if Nyro UI is active, otherwise None."""
        return next((c for c in self._active if c.name == name), None)

    def toggle(self) -> None:
        if self.is_active:
            self.deactivate()
        else:
            self.activate()

    def activate(self) -> None:
        if self.is_active:
            return
        for component in self._components:
            try:
                component.activate()
            except Exception as exc:
                App.Console.PrintError(
                    "Nyro UI: activating %s failed: %s\n" % (component.name, exc)
                )
                self._deactivate_components()
                settings.set_enabled(False)
                return
            self._active.append(component)
        settings.set_enabled(True)
        if not settings.shortcut_help_shown():
            settings.set_shortcut_help_shown(True)
            from .components import shortcut_help

            QtCore.QTimer.singleShot(800, shortcut_help.show)

    def deactivate(self) -> None:
        self._deactivate_components()
        settings.set_enabled(False)

    def reload(self) -> None:
        """Re-applies settings and layout, e.g. after the preferences changed."""
        if self.is_active:
            self._deactivate_components()
            self.activate()

    def restore_original(self) -> None:
        """Emergency path: returns to the original UI even if saved state is broken."""
        self._deactivate_components()
        for component in self._components:
            restore = getattr(component, "force_restore", None)
            if restore:
                try:
                    restore()
                except Exception as exc:
                    App.Console.PrintError("Nyro UI: restoring %s failed: %s\n" % (component.name, exc))
        settings.set_enabled(False)

    def _deactivate_components(self) -> None:
        from .components import shortcut_help

        shortcut_help.close()
        while self._active:
            component = self._active.pop()
            try:
                component.deactivate()
            except Exception as exc:
                App.Console.PrintError(
                    "Nyro UI: deactivating %s failed: %s\n" % (component.name, exc)
                )

    def _on_main_window_closed(self) -> None:
        # FreeCAD saves toolbar and dock state right after this signal. Undo our
        # changes first so the original layout is what gets stored; the saved
        # "Enabled" setting brings Nyro UI back on the next start.
        self._deactivate_components()


_mode = None


def instance() -> UiMode:
    global _mode
    if _mode is None:
        _mode = UiMode()
    return _mode

# SPDX-License-Identifier: MIT
"""Shows the panels as overlays on top of the 3D view.

Uses FreeCAD's built-in overlay system. FreeCAD stores which panels are in
which overlay area in its parameters (BaseApp/MainWindow/DockWindows/Overlay*,
key "Widgets") and applies changes to these parameters immediately. All
changes go through ParamChanges and are undone on deactivation.

Layout while active:
- The model tree keeps its panel (usually FreeCAD's combined "Model" panel)
  with the full height on the left. The property view goes to the right next
  to the tasks: FreeCAD's separate property view panel if the user has one,
  otherwise the property view of the combined panel, moved into a panel of
  Nyro UI's own and put back on deactivation. FreeCAD's tree mode parameters
  are never changed: FreeCAD would rebuild the panels (a new tree stays empty
  for documents that are already open), and FreeCAD's own preferences page
  would read the changed mode and store it.
- The left overlay stays transparent while the mouse is over it, so the tree
  floats over the model (FreeCAD's transparent mode of that overlay).
- FreeCAD's overlay title bar (panel name and buttons) is kept hidden; Nyro
  UI arranges the panels itself.
- The tree's scroll bar is hidden (FreeCAD's default in the overlay) and shown
  as a thin bar while it scrolls.
Other panels that are docked and visible are added to the overlay of their
dock area as before.
"""

import FreeCAD as App
from PySide import QtCore, QtWidgets

from ..core import mainwindow, palette, settings
from ..core.i18n import translate
from ..core.params import ParamChanges
from .panel_card import PanelCard

OVERLAY_BASE = "User parameter:BaseApp/MainWindow/DockWindows/"
DOCK_PREFS = "User parameter:BaseApp/Preferences/DockWindows/"
AREA_TO_OVERLAY = {
    QtCore.Qt.DockWidgetArea.LeftDockWidgetArea: "OverlayLeft",
    QtCore.Qt.DockWidgetArea.RightDockWidgetArea: "OverlayRight",
    QtCore.Qt.DockWidgetArea.TopDockWidgetArea: "OverlayTop",
    QtCore.Qt.DockWidgetArea.BottomDockWidgetArea: "OverlayBottom",
}
# Dock names FreeCAD uses (object names of the dock widgets).
COMBINED = "Model"  # tree and property view in one panel
TREE = "Tree view"
PROPERTIES = "Property view"
OWN_PROPERTIES = "NyroUIPropertyView"  # Nyro UI's panel for the combined panel's property view
TASKS = "Tasks"
MAIN_DOCKS = (COMBINED, TREE, PROPERTIES, OWN_PROPERTIES, TASKS)
# FreeCAD's defaults of the tree mode parameters (used when absent).
TREE_MODE_DEFAULTS = {"TreeView": False, "PropertyView": False, "ComboView": True}
SCROLLBAR_SHOWN_MS = 900  # how long the bar stays after scrolling
TREE_WIDTH = 300  # widest tree overlay while Nyro UI is active


def _widgets(overlay: str) -> list:
    value = App.ParamGet(OVERLAY_BASE + overlay).GetString("Widgets", "")
    return [w for w in value.split(",") if w]


def _joined(names: list) -> str:
    return ",".join(names) + "," if names else ""


# The overlay stylesheet sets Qt properties on some widgets (e.g. the property
# editor's row background). Qt keeps such values after the widget leaves the
# overlay, so they are recorded before and restored afterwards.
STYLED_PROPERTIES = {"Gui::PropertyEditor::PropertyEditor": ("itemBackground",)}


def _styled_widgets(docks: list) -> list:
    found = []
    for dock in docks:
        for widget in dock.findChildren(QtWidgets.QWidget):
            names = STYLED_PROPERTIES.get(widget.metaObject().className())
            if names:
                found.append((widget, names))
    return found


class _TitleBarHider(QtCore.QObject):
    """Keeps FreeCAD's overlay title bars hidden: FreeCAD shows them whenever
    the mouse is over a panel."""

    def __init__(self):
        super().__init__()
        self._bars = []

    def install(self) -> None:
        for bar in mainwindow.overlay_title_bars():
            if bar not in self._bars:
                bar.installEventFilter(self)
                bar.hide()
                self._bars.append(bar)

    def eventFilter(self, watched, event) -> bool:  # noqa: N802 - Qt API
        if event.type() == QtCore.QEvent.Type.Show:
            watched.hide()
        return False

    def remove(self) -> None:
        for bar in self._bars:
            try:
                bar.removeEventFilter(self)
            except RuntimeError:
                pass
        self._bars = []


class _ScrollBarPeek(QtCore.QObject):
    """Shows the hidden scroll bar of the model tree as a thin bar while it
    scrolls (the panel is wider than its items, so a permanent bar would
    stand apart from them). FreeCAD hides the bar in the
    overlay with a stylesheet and sets that again whenever the overlay state
    changes; the thin style is put back after each such change."""

    def __init__(self):
        super().__init__()
        self._trees = []
        self._hide_timer = QtCore.QTimer(self)
        self._hide_timer.setSingleShot(True)
        self._hide_timer.timeout.connect(self._update_all)
        self._style = ""

    def install(self) -> None:
        text = palette.current().text
        handle = "rgba(%d, %d, %d, 0.35)" % (text.red(), text.green(), text.blue())
        self._style = (
            "QScrollBar:vertical { width: 6px; background: transparent; border: none; margin: 2px 0; }"
            " QScrollBar::handle:vertical { background: %s; border-radius: 3px; min-height: 24px; }"
            " QScrollBar::add-line, QScrollBar::sub-line { height: 0; border: none; }"
            " QScrollBar::add-page, QScrollBar::sub-page { background: none; }" % handle
        )
        for tree in mainwindow.model_trees():
            if tree in self._trees:
                continue
            bar = tree.verticalScrollBar()
            tree.installEventFilter(self)
            bar.installEventFilter(self)
            bar.valueChanged.connect(self._scrolled)
            self._trees.append(tree)
            self._update(tree)

    def _scrolled(self) -> None:
        self._update_all(scrolling=True)
        self._hide_timer.start(SCROLLBAR_SHOWN_MS)

    def _update_all(self, scrolling: bool = False) -> None:
        for tree in list(self._trees):
            try:
                self._update(tree, scrolling)
            except RuntimeError:
                self._trees.remove(tree)  # deleted by FreeCAD

    def _update(self, tree, scrolling: bool = False) -> None:
        bar = tree.verticalScrollBar()
        show = scrolling or self._hide_timer.isActive()
        wanted = self._style if show else "*{width:0}"
        if bar.styleSheet() != wanted:
            bar.setStyleSheet(wanted)

    def eventFilter(self, watched, event) -> bool:  # noqa: N802 - Qt API
        kind = event.type()
        if kind == QtCore.QEvent.Type.StyleChange and isinstance(watched, QtWidgets.QScrollBar):
            # FreeCAD set its own style again; ours follows after its change.
            QtCore.QTimer.singleShot(0, self._update_all)
        return False

    def remove(self) -> None:
        self._hide_timer.stop()
        for tree in self._trees:
            try:
                tree.removeEventFilter(self)
                bar = tree.verticalScrollBar()
                bar.removeEventFilter(self)
                bar.valueChanged.disconnect(self._scrolled)
                bar.setStyleSheet("")
            except (RuntimeError, TypeError):
                pass
        self._trees = []


class Overlay:
    name = "overlay"

    def __init__(self):
        self._changes = ParamChanges()
        self._properties = []
        self._titles = _TitleBarHider()
        self._scrollbars = _ScrollBarPeek()
        self._card = PanelCard()
        self._watch = None
        self._tree_panel = COMBINED
        self._own_dock = None  # created once, reused on every activation
        self._put_back = None  # puts the combined panel's property view back
        self._active = False

    def activate(self) -> None:
        if not settings.overlay_enabled():
            return
        self._active = True
        self._tree_panel = _tree_panel()
        mw = mainwindow.main_window()
        properties = self._attach_property_view()
        self._card.properties_dock = properties or PROPERTIES
        # Other docked, visible panels go into the overlay of their dock area.
        additions = {}
        moved = []
        for dock in mw.findChildren(QtWidgets.QDockWidget):
            if dock.objectName() in MAIN_DOCKS:
                continue
            if not dock.isVisible() or dock.isFloating() or not dock.objectName():
                continue
            if mainwindow.is_in_overlay(dock):
                continue
            overlay = AREA_TO_OVERLAY.get(mw.dockWidgetArea(dock))
            if overlay:
                additions.setdefault(overlay, []).append(dock.objectName())
                moved.append(dock)
        # The property view stays after deactivation when it is FreeCAD's or the
        # combined panel's, so its styled properties are recorded as well.
        styled = moved + [d for d in (mw.findChild(QtWidgets.QDockWidget, properties or ""),) if d]
        self._properties = [
            (widget, {name: widget.property(name) for name in names})
            for widget, names in _styled_widgets(styled)
        ]

        # The tree floats: its overlay stays transparent on hover. The right
        # overlay is a solid card (property view and tasks), always shown.
        self._changes.set(OVERLAY_BASE + "OverlayLeft", "Boolean", "Transparent", True)
        # A little room around the tree, so it does not stick to the window edge
        # (FreeCAD: Offset1 = top, Offset3 = side).
        self._changes.set(OVERLAY_BASE + "OverlayLeft", "Integer", "Offset1", 6)
        self._changes.set(OVERLAY_BASE + "OverlayLeft", "Integer", "Offset3", 8)
        # The tree panel only as wide as the pills need, so its scroll bar is
        # near them; a narrower width chosen by the user is kept.
        width = App.ParamGet(OVERLAY_BASE + "OverlayLeft").GetInt("Width", 0)
        if width <= 0 or width > TREE_WIDTH:
            self._changes.set(OVERLAY_BASE + "OverlayLeft", "Integer", "Width", TREE_WIDTH)
        self._changes.set(OVERLAY_BASE + "OverlayRight", "Boolean", "Transparent", False)
        # The card sets its own width inside this area (see panel_card.py).
        self._changes.set(OVERLAY_BASE + "OverlayRight", "Integer", "Width", settings.CARD_WIDTH_MAX)
        self._changes.set(OVERLAY_BASE + "OverlayRight", "Boolean", "TaskShow", False)
        main_panels = {"OverlayLeft": [self._tree_panel],
                       "OverlayRight": [TASKS] + ([properties] if properties else [])}
        for overlay in AREA_TO_OVERLAY.values():
            current = [w for w in _widgets(overlay) if w not in MAIN_DOCKS]
            names = main_panels.get(overlay, []) + current + [n for n in additions.get(overlay, []) if n not in current]
            self._changes.set(OVERLAY_BASE + overlay, "String", "Widgets", _joined(names))

        self._watch = mainwindow.PanelWatcher(self._panels_changed)
        self._panels_changed()

    def _attach_property_view(self):
        """Name of the dock that holds the property view for the card, or None.

        FreeCAD's separate property view panel if it exists, otherwise the
        combined panel's property view moved into Nyro UI's own panel."""
        mw = mainwindow.main_window()
        if mw.findChild(QtWidgets.QDockWidget, PROPERTIES) is not None:
            return PROPERTIES
        if self._own_dock is None:
            self._own_dock = QtWidgets.QDockWidget(translate("Property view"), mw)
            self._own_dock.setObjectName(OWN_PROPERTIES)
            # FreeCAD gives only its own panels an overlay title bar; without
            # one Qt draws its title ("Property view ×") inside the card.
            self._own_dock.setTitleBarWidget(QtWidgets.QWidget(self._own_dock))
            # FreeCAD docks the panel again when it leaves the overlay, after
            # deactivation; it is taken out of the main window then.
            self._own_dock.dockLocationChanged.connect(self._remove_own_dock)
        self._put_back = mainwindow.take_embedded_property_view(self._tree_panel, self._own_dock)
        if self._put_back is None:
            return None
        if mw.dockWidgetArea(self._own_dock) == QtCore.Qt.DockWidgetArea.NoDockWidgetArea:
            mw.addDockWidget(QtCore.Qt.DockWidgetArea.RightDockWidgetArea, self._own_dock)
        self._own_dock.show()
        return OWN_PROPERTIES

    def _detach_property_view(self) -> None:
        if self._put_back is not None:
            self._put_back()
            self._put_back = None

    def _remove_own_dock(self, *_args) -> None:
        """Takes the then empty panel out of the main window once FreeCAD has
        moved it out of the overlay; kept for the next activation."""
        if self._active or self._own_dock is None:
            return
        try:
            if mainwindow.is_in_overlay(self._own_dock):
                return  # dockLocationChanged follows when FreeCAD docks it again
            self._own_dock.hide()
            mainwindow.main_window().removeDockWidget(self._own_dock)
        except RuntimeError:
            self._own_dock = None

    def _panels_changed(self) -> None:
        for overlay in ("OverlayLeft", "OverlayRight"):
            mainwindow.reset_overlay_slide(overlay)
        self._titles.install()
        self._scrollbars.install()
        self._card.install()

    def deactivate(self) -> None:
        if self._watch is not None:
            self._watch.stop()
            self._watch = None
        self._active = False
        self._card.remove()
        self._titles.remove()
        self._scrollbars.remove()
        self._detach_property_view()
        self._changes.restore()
        properties, self._properties = self._properties, []
        # FreeCAD may apply the overlay style once more while the panel leaves
        # the overlay; restore after that has happened.
        QtCore.QTimer.singleShot(0, lambda: _restore_properties(properties))
        QtCore.QTimer.singleShot(0, self._remove_own_dock)


def _tree_panel() -> str:
    """The panel holding the model tree: its own when the user chose a
    separate tree view, otherwise the combined one."""
    def enabled(key):
        return App.ParamGet(DOCK_PREFS + key).GetBool("Enabled", TREE_MODE_DEFAULTS[key])
    return TREE if enabled("TreeView") and not enabled("ComboView") else COMBINED


def _restore_properties(properties: list) -> None:
    for widget, values in properties:
        try:
            for name, value in values.items():
                widget.setProperty(name, value)
            widget.viewport().update() if hasattr(widget, "viewport") else widget.update()
        except RuntimeError:
            pass  # widget was deleted meanwhile

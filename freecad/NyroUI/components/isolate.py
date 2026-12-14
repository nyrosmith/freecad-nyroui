# SPDX-License-Identifier: MIT
"""Isolate: shows only the selection, until the user leaves the isolation.

Nothing of the document changes: no Visibility, Transparency or color
property is touched (they would be saved, exported as colors and mark the
document modified). Everything happens in the scene graph and is undone on
exit:

- hidden: the view provider's display mode switch is set to "nothing". Its
  bounding box then no longer counts, so fitting the view fits the isolated
  objects. Visibility changes by the user win: an object shown again with
  Space stays shown, one hidden meanwhile stays hidden.
- shown: a kept object that is hidden (e.g. a sketch after its pad) is shown
  the same way, with its display mode switched on.
- ghost: a transparent material override at the top of the view provider's
  root (the body around a picked face, a feature or a sketch); a kept object
  below it gets a counter override.
- overlays: the picked faces and edges, or the volume a Part Design feature
  adds or removes, drawn on top in a separate node.

Selection decides the kind: a body or object is shown alone; a face or edge
shows its body as a ghost and the element highlighted; a feature shows its
body as a ghost and its added (green) or removed (red) volume; a sketch or
datum is shown with its body as a ghost.
"""

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtCore, QtGui

from ..core import mainwindow, palette
from ..core.i18n import translate
from .hud import BOTTOM, Hud, alive

GHOST_TRANSPARENCY = 0.82
ADD_COLOR = QtGui.QColor("#2fbf71")
REMOVE_COLOR = QtGui.QColor("#e5484d")
_SUBTRACTIVE = ("Pocket", "Hole", "Groove", "Subtractive")
_MAX_NAMES = 2


def _owner(obj):
    """A body for what lies in a Part Design body, else the object itself."""
    parent = obj.getParentGeoFeatureGroup() if hasattr(obj, "getParentGeoFeatureGroup") else None
    if parent is not None and parent.isDerivedFrom("PartDesign::Body"):
        return parent
    return obj


def _parent(obj):
    parent = obj.getParentGeoFeatureGroup() if hasattr(obj, "getParentGeoFeatureGroup") else None
    if parent is None and hasattr(obj, "getParentGroup"):
        parent = obj.getParentGroup()
    return parent


def _inside(obj, container) -> bool:
    parent = _parent(obj)
    while parent is not None:
        if parent is container:
            return True
        parent = _parent(parent)
    return False


def _is_body(obj) -> bool:
    return obj.isDerivedFrom("PartDesign::Body")


def _is_feature(obj) -> bool:
    return obj.isDerivedFrom("PartDesign::Feature") and not _is_body(obj)


def _global(shape, obj):
    """shape (in obj's own coordinates) moved to global coordinates."""
    shape = shape.copy()
    shape.Placement = obj.getGlobalPlacement().multiply(shape.Placement)
    return shape


class _Plan:
    """What to keep, ghost and draw for a selection."""

    def __init__(self):
        self.kept = []      # shown as they are
        self.ghosts = []    # shown transparent
        self.overlays = []  # (shape in global coordinates, QColor, is_volume)
        self.names = []     # labels for the pill

    def add(self, items: list, colors) -> None:
        import Part

        accent = palette.strong_accent(colors)
        for item in items:
            obj, subs = item.Object, [n for n in item.SubElementNames if n]
            owner = _owner(obj)
            if subs:
                self._ghost(owner)
                self.names.append(owner.Label)
                for sub in subs:
                    try:
                        element = Part.getShape(owner, sub.split(".")[-1], needSubElement=True, transform=False)
                    except Exception as exc:
                        App.Console.PrintLog("Nyro UI: isolate: no element %s: %s\n" % (sub, exc))
                        continue
                    if not element.isNull():
                        self.overlays.append((_global(element, owner), accent, False))
            elif _is_feature(obj):
                self._ghost(owner)
                self.names.append(obj.Label)
                shape = getattr(obj, "AddSubShape", None)
                if shape is None or shape.isNull():
                    shape, color = obj.Shape, accent  # dress-ups: the state after the feature
                else:
                    # AddSubShape is in the feature's own coordinates.
                    shape = shape.copy()
                    shape.Placement = obj.Placement.multiply(shape.Placement)
                    color = REMOVE_COLOR if any(s in obj.TypeId for s in _SUBTRACTIVE) else ADD_COLOR
                if not shape.isNull():
                    self.overlays.append((_global(shape, owner), color, True))
            elif owner is not obj:  # a sketch or datum inside a body
                self._keep(obj)
                self._ghost(owner)
                self.names.append(obj.Label)
            else:
                self._keep(obj)
                self.names.append(obj.Label)

    def _keep(self, obj) -> None:
        if obj not in self.kept:
            self.kept.append(obj)

    def _ghost(self, obj) -> None:
        if obj not in self.ghosts and obj not in self.kept:
            self.ghosts.append(obj)

    def targets(self) -> list:
        return self.kept + [g for g in self.ghosts if g not in self.kept]


class _Observer:
    def __init__(self, owner):
        self._owner = owner

    def slotDeletedDocument(self, doc):  # noqa: N802 - FreeCAD API
        self._owner.document_closed(doc)

    def slotDeletedObject(self, obj):  # noqa: N802 - FreeCAD API
        self._owner.object_deleted(obj)


class _EscapeFilter(QtCore.QObject):
    """Esc in the 3D view leaves the isolation, unless a command or task is busy.
    The key still reaches FreeCAD (which clears the selection)."""

    def __init__(self, on_escape):
        super().__init__()
        self._on_escape = on_escape

    def eventFilter(self, watched, event) -> bool:  # noqa: N802 - Qt API
        if event.type() == QtCore.QEvent.Type.KeyPress and event.key() == QtCore.Qt.Key.Key_Escape:
            view = mainwindow.active_3d_view()
            if view is not None and isinstance(watched, QtCore.QObject) and watched.isWidgetType() \
                    and (watched is view or view.isAncestorOf(watched)):
                QtCore.QTimer.singleShot(0, self._on_escape)
        return False


class Isolate:
    name = "isolate"

    def __init__(self):
        self._doc = None
        self._hidden = []     # (view object, previous whichChild)
        self._shown = []      # (view object, whichChild set) of hidden kept objects
        self._nodes = []      # (root node, inserted node)
        self._overlays = []   # (scene graph, node)
        self._names = []
        self._targets = []
        self._selection_key = []
        self._hud = None
        self._observer = None
        self._view_connection = None
        self._escape = None
        self._listeners = []  # called when the isolation starts or ends

    def activate(self) -> None:
        self._observer = _Observer(self)
        App.addDocumentObserver(self._observer)
        self._view_connection = mainwindow.connect_view_activated(lambda *_a: self._update_pill())

    def deactivate(self) -> None:
        self.exit()
        if self._observer is not None:
            App.removeDocumentObserver(self._observer)
            self._observer = None
        mainwindow.disconnect(self._view_connection)
        self._view_connection = None
        if self._hud is not None:
            if alive(self._hud):
                self._hud.stop()
            self._hud = None

    # Public -------------------------------------------------------------------------------

    def is_isolated(self) -> bool:
        return self._doc is not None

    def add_listener(self, callback) -> None:
        """callback() runs whenever the isolation starts or ends."""
        self._listeners.append(callback)

    def _notify(self) -> None:
        for callback in self._listeners:
            callback()

    def isolated_objects(self, document) -> list:
        """The objects isolated in document (bodies for faces and features), else []."""
        return list(self._targets) if document is not None and document is self._doc else []

    def can_toggle(self) -> bool:
        return self.is_isolated() or bool(App.ActiveDocument and Gui.Selection.hasSelection(App.ActiveDocument.Name))

    def toggle(self) -> None:
        """Isolates the selection; leaves the isolation if nothing new is selected."""
        doc = App.ActiveDocument
        selection = Gui.Selection.getSelectionEx(doc.Name) if doc is not None else []
        if self.is_isolated():
            same = doc is self._doc and sorted(o.Name for o in self._selected_objects(selection)) == \
                self._selection_key
            self.exit()
            if not selection or same:
                return
        if doc is not None and selection:
            self._isolate(doc, selection)

    def exit(self) -> None:
        for view_object, previous in self._hidden:
            try:
                switch = view_object.SwitchNode
                # Only undo our own change: a visibility change by the user meanwhile wins.
                if switch.whichChild.getValue() == -1 and view_object.Visibility:
                    switch.whichChild = previous
            except Exception as exc:  # the object was deleted
                App.Console.PrintLog("Nyro UI: isolate: not shown again: %s\n" % exc)
        for view_object, child in self._shown:
            try:
                switch = view_object.SwitchNode
                if switch.whichChild.getValue() == child and not view_object.Visibility:
                    switch.whichChild = -1
            except Exception as exc:  # the object was deleted
                App.Console.PrintLog("Nyro UI: isolate: not hidden again: %s\n" % exc)
        for root, node in self._nodes:
            try:
                index = root.findChild(node)
                if index >= 0:
                    root.removeChild(index)
            except Exception as exc:
                App.Console.PrintLog("Nyro UI: isolate: override not removed: %s\n" % exc)
        for graph, node in self._overlays:
            try:
                graph.removeChild(node)
            except Exception as exc:  # the view is gone, and with it the overlay
                App.Console.PrintLog("Nyro UI: isolate: overlay not removed: %s\n" % exc)
        self._hidden, self._shown, self._nodes, self._overlays = [], [], [], []
        self._doc, self._targets, self._names = None, [], []
        if self._escape is not None:
            QtCore.QCoreApplication.instance().removeEventFilter(self._escape)
            self._escape = None
        self._hide_pill()
        self._notify()

    def document_closed(self, doc) -> None:
        if doc is self._doc:
            self.exit()

    def object_deleted(self, obj) -> None:
        if self._doc is not None and obj in self._targets:
            QtCore.QTimer.singleShot(0, self.exit)

    # Isolating ----------------------------------------------------------------------------

    @staticmethod
    def _selected_objects(selection) -> list:
        return [item.Object for item in selection]

    def _isolate(self, doc, selection) -> None:
        from pivy import coin

        plan = _Plan()
        plan.add(selection, palette.current())
        targets = plan.targets()
        if not targets:
            return
        self._doc = doc
        self._targets = targets
        self._names = plan.names
        self._selection_key = sorted(o.Name for o in self._selected_objects(selection))

        for obj in doc.Objects:
            if _parent(obj) is None:
                self._hide_unless_needed(obj, targets)
        for obj in targets:
            if _is_body(obj):
                self._hide_extras(obj, plan.kept)
        for obj in plan.kept:
            self._show(obj)
        for ghost in plan.ghosts:
            self._override(ghost, GHOST_TRANSPARENCY, coin)
            for kept in plan.kept:
                if _inside(kept, ghost):
                    self._override(kept, 0.0, coin)  # keeps a sketch in a ghost body solid
        self._draw_overlays(doc, plan.overlays, coin)

        self._escape = _EscapeFilter(self.exit)
        QtCore.QCoreApplication.instance().installEventFilter(self._escape)
        try:
            Gui.getDocument(doc.Name).ActiveView.fitAll()
        except Exception as exc:  # no 3D view
            App.Console.PrintLog("Nyro UI: isolate: view not fitted: %s\n" % exc)
        self._update_pill()
        self._notify()

    def _hide_unless_needed(self, obj, targets: list) -> None:
        if obj in targets:
            return
        if any(_inside(t, obj) for t in targets):
            for child in getattr(obj, "Group", []) or []:
                self._hide_unless_needed(child, targets)
            return
        self._hide(obj)

    def _hide_extras(self, body, kept: list) -> None:
        """Visible sketches, datums and origin parts of a body, which are not its solid."""
        for child in list(body.Group) + list(getattr(body.Origin, "OriginFeatures", []) if body.Origin else []):
            if child is not body.Tip and child not in kept:
                self._hide(child)

    def _hide(self, obj) -> None:
        view_object = getattr(obj, "ViewObject", None)
        if view_object is None or not getattr(view_object, "Visibility", False):
            return
        try:
            switch = view_object.SwitchNode
            previous = switch.whichChild.getValue()
        except Exception:
            return
        if previous < 0:
            return
        switch.whichChild = -1
        self._hidden.append((view_object, previous))

    def _show(self, obj) -> None:
        view_object = getattr(obj, "ViewObject", None)
        if view_object is None or getattr(view_object, "Visibility", True):
            return
        try:
            switch = view_object.SwitchNode
            child = view_object.DefaultMode
            if switch.whichChild.getValue() != -1 or not 0 <= child < switch.getNumChildren():
                return
        except Exception:
            return
        switch.whichChild = child
        self._shown.append((view_object, child))

    def _override(self, obj, transparency: float, coin) -> None:
        view_object = getattr(obj, "ViewObject", None)
        if view_object is None:
            return
        material = coin.SoMaterial()
        material.transparency.setValue(transparency)
        material.setOverride(True)
        root = view_object.RootNode
        root.insertChild(material, 0)
        self._nodes.append((root, material))

    def _draw_overlays(self, doc, overlays: list, coin) -> None:
        if not overlays:
            return
        try:
            graph = Gui.getDocument(doc.Name).ActiveView.getSceneGraph()
        except Exception:
            return
        for shape, color, is_volume in overlays:
            node = coin.SoAnnotation()  # on top: a pocket inside the part is visible
            pick = coin.SoPickStyle()
            pick.style = coin.SoPickStyle.UNPICKABLE
            pick.setOverride(True)
            node.addChild(pick)
            material = coin.SoMaterial()
            material.diffuseColor.setValue(color.redF(), color.greenF(), color.blueF())
            material.emissiveColor.setValue(color.redF() * 0.4, color.greenF() * 0.4, color.blueF() * 0.4)
            material.transparency.setValue(0.45 if is_volume else 0.2)
            material.setOverride(True)
            node.addChild(material)
            style = coin.SoDrawStyle()
            style.lineWidth = 3
            style.pointSize = 8
            node.addChild(style)
            geometry = self._inventor(shape, coin)
            if geometry is None:
                continue
            node.addChild(geometry)
            graph.addChild(node)
            self._overlays.append((graph, node))

    @staticmethod
    def _inventor(shape, coin):
        try:
            text = shape.writeInventor()
        except Exception:
            return None
        stream = coin.SoInput()
        stream.setBuffer(text)
        return coin.SoDB.readAll(stream)

    # Pill ---------------------------------------------------------------------------------

    def _hide_pill(self) -> None:
        if self._hud is not None:
            if alive(self._hud):
                self._hud.hide()
            else:
                self._hud = None

    def _update_pill(self) -> None:
        view = mainwindow.active_3d_view()
        if self._doc is None or view is None or App.ActiveDocument is not self._doc:
            self._hide_pill()
            return
        if self._hud is None or not alive(self._hud):
            self._hud = Hud(BOTTOM, row=1)
        hud = self._hud
        hud.clear()
        hud.add_label(translate("Isolated"))
        names = self._names[:_MAX_NAMES]
        text = ", ".join(names)
        if len(self._names) > _MAX_NAMES:
            text += " " + translate("+%d more") % (len(self._names) - _MAX_NAMES)
        hud.add_text(_escape(text), ", ".join(self._names))
        hud.add_button(translate("Show all"), self.exit, translate("Leave the isolation (Esc)"))
        hud.show_over(view)


def _escape(text: str) -> str:
    return text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")

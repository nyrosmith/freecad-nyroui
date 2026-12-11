# SPDX-License-Identifier: MIT
"""Double-click on a face in the 3D view edits the feature that created it.

FreeCAD only edits from the tree. With this component a double-click on the
model opens the task of the PartDesign feature that made the face under the
mouse: the hole wall opens the Pocket, the top of the block the Pad, a
rounded edge the Fillet.

Which feature made a face: the picked point lies on the result of the visible
feature. Going back through the body's history (BaseFeature), the point stays
on the boundary of each earlier result as long as the face already existed
there; the first feature whose base does not have the point on its boundary
created it. This works by geometry, so it does not depend on element names.

Anything that is not a face of a PartDesign feature (empty space, other
objects, edit mode, an open task) is left to FreeCAD.
"""

import FreeCAD as App
import FreeCADGui as Gui
import Part
from PySide import QtCore

from ..core import mainwindow

TOLERANCE = 1e-3  # mm: picked points are not exact


def creating_feature(feature, point: App.Vector):
    """The feature of `feature`'s history that created the face at `point`
    (body coordinates)."""
    vertex = Part.Vertex(point)
    current = feature
    while True:
        base = getattr(current, "BaseFeature", None)
        if base is None or not _on_boundary(base, vertex):
            return current
        current = base


def _on_boundary(feature, vertex) -> bool:
    try:
        faces = feature.Shape.Faces
        return bool(faces) and Part.Compound(faces).distToShape(vertex)[0] <= TOLERANCE
    except Exception:
        return False


def _picked(view, pos: QtCore.QPointF, widget):
    """(feature, point in body coordinates) under a widget position, or None."""
    ratio = widget.devicePixelRatioF()
    # The view counts pixels from the bottom left.
    x = int(pos.x() * ratio)
    y = int((widget.height() - pos.y() - 1) * ratio)
    info = view.getObjectInfo((x, y))
    if not info or not info.get("Component", "").startswith("Face"):
        return None
    doc = App.getDocument(info["Document"])
    feature = doc.getObject(info["Object"])
    if feature is None or not feature.isDerivedFrom("PartDesign::Feature"):
        return None
    body = info.get("ParentObject")
    point = App.Vector(info["x"], info["y"], info["z"])
    if body is not None and body.isDerivedFrom("PartDesign::Body"):
        point = body.getGlobalPlacement().inverse().multVec(point)
    return feature, point


class _DoubleClick(QtCore.QObject):
    def eventFilter(self, watched, event) -> bool:  # noqa: N802 - Qt API
        if (event.type() != QtCore.QEvent.Type.MouseButtonDblClick
                or event.button() != QtCore.Qt.MouseButton.LeftButton
                or event.modifiers() != QtCore.Qt.KeyboardModifier.NoModifier):
            return False
        doc = Gui.activeDocument()
        if doc is None or doc.getInEdit() is not None or Gui.Control.activeDialog():
            return False
        picked = _picked(doc.activeView(), event.position(), watched)
        if picked is None:
            return False
        target = creating_feature(*picked)
        # Edit after the event: FreeCAD may still be handling the clicks.
        QtCore.QTimer.singleShot(0, lambda: _edit(target))
        return True


def _edit(feature) -> None:
    try:
        Gui.Selection.clearSelection()
        Gui.getDocument(feature.Document.Name).setEdit(feature.Name)
    except Exception as exc:
        App.Console.PrintWarning("Nyro UI: could not edit %s: %s\n" % (feature.Name, exc))


class FaceEdit:
    name = "face_edit"

    def __init__(self):
        self._filter = None
        self._widgets = []
        self._connection = None

    def activate(self) -> None:
        self._filter = _DoubleClick()
        self._install()
        # New documents bring new 3D views.
        self._connection = mainwindow.connect_view_activated(self._install)

    def _install(self, *_args) -> None:
        for widget in mainwindow.view3d_mouse_widgets():
            if widget not in self._widgets:
                widget.installEventFilter(self._filter)
                self._widgets.append(widget)

    def deactivate(self) -> None:
        mainwindow.disconnect(self._connection)
        self._connection = None
        for widget in self._widgets:
            try:
                widget.removeEventFilter(self._filter)
            except RuntimeError:
                pass  # the view was closed
        self._widgets = []
        self._filter = None

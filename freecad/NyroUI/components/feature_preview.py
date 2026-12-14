# SPDX-License-Identifier: MIT
"""Feature preview: what a Part Design feature does, shown over the model.

Hovering a feature, sketch or datum in the model tree (FreeCAD preselects
it) shows its effect after a short pause (core/feature_effect.py): added
material green, removed material red, sketches and datums in the accent
colour. Once a preview shows, the next row's preview follows at once, so
scanning the tree is quick and crossing it with the mouse shows nothing.
A single selected feature keeps its preview while the model is rotated.
A feature that changes nothing (suppressed, cutting only air) says so in a
pill instead, so dead features can be found. Not shown while something is
in edit or while isolated.
"""

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtCore

from ..core import feature_effect, mainwindow
from ..core.i18n import translate
from .hud import BOTTOM, Hud, alive
from .shape_overlay import ShapeOverlay, add_color, geometry_color, remove_color

HOVER_DELAY_MS = 250
WARM_DELAY_MS = 60  # once a preview shows: rows crossed faster than this compute nothing
LEAVE_GRACE_MS = 120  # moving to the next row keeps the preview "warm"


class _SelectionObserver:
    def __init__(self, owner):
        self._owner = owner

    def setPreselection(self, doc, obj, sub):  # noqa: N802 - FreeCAD API
        self._owner.hovered(doc, obj, sub)

    def removePreselection(self, _doc, _obj, _sub):  # noqa: N802 - FreeCAD API
        self._owner.unhovered()

    def addSelection(self, *_args):  # noqa: N802 - FreeCAD API
        self._owner.selection_changed()

    def removeSelection(self, *_args):  # noqa: N802 - FreeCAD API
        self._owner.selection_changed()

    def setSelection(self, *_args):  # noqa: N802 - FreeCAD API
        self._owner.selection_changed()

    def clearSelection(self, *_args):  # noqa: N802 - FreeCAD API
        self._owner.selection_changed()


class _DocumentObserver:
    def __init__(self, owner):
        self._owner = owner

    def slotRecomputedObject(self, obj):  # noqa: N802 - FreeCAD API
        feature_effect.forget(obj)
        self._owner.model_changed()

    def slotDeletedObject(self, obj):  # noqa: N802 - FreeCAD API
        feature_effect.forget(obj)
        self._owner.model_changed()

    def slotDeletedDocument(self, doc):  # noqa: N802 - FreeCAD API
        feature_effect.forget_document(doc.Name)
        self._owner.model_changed()


class _EditObserver:
    def __init__(self, owner):
        self._owner = owner

    def slotInEdit(self, _vp):  # noqa: N802 - FreeCAD API
        self._owner.model_changed()

    def slotResetEdit(self, _vp):  # noqa: N802 - FreeCAD API
        self._owner.model_changed()


class FeaturePreview:
    name = "feature_preview"

    def __init__(self, isolate=None):
        """isolate: the Isolate component; while it isolates, it draws its own overlay."""
        self._isolate = isolate
        if isolate is not None:
            isolate.add_listener(self.model_changed)
        self._overlay = None
        self._hud = None
        self._observers = []
        self._hover = None  # (document name, object name) under the mouse
        self._warm = False
        self._show_timer = None
        self._leave_timer = None

    def activate(self) -> None:
        from ..core import settings

        if not settings.feature_preview_enabled():
            return
        self._overlay = ShapeOverlay()
        self._hud = Hud(BOTTOM, row=1)  # row 0: the measures of the selection
        self._show_timer = _single_shot(self._refresh)
        self._leave_timer = _single_shot(self._left)
        selection = _SelectionObserver(self)
        Gui.Selection.addObserver(selection)
        document = _DocumentObserver(self)
        App.addDocumentObserver(document)
        edit = _EditObserver(self)
        Gui.addDocumentObserver(edit)
        self._observers = [(Gui.Selection.removeObserver, selection), (App.removeDocumentObserver, document),
                           (Gui.removeDocumentObserver, edit)]
        self._refresh()

    def deactivate(self) -> None:
        for remove, observer in self._observers:
            remove(observer)
        self._observers = []
        for timer in (self._show_timer, self._leave_timer):
            if timer is not None:
                timer.stop()
        self._show_timer = self._leave_timer = None
        if self._overlay is not None:
            self._overlay.stop()
            self._overlay = None
        if self._hud is not None:
            if alive(self._hud):
                self._hud.stop()
            self._hud = None
        self._hover = None
        self._warm = False
        feature_effect.forget()

    # Events --------------------------------------------------------------------------

    def hovered(self, doc_name: str, obj_name: str, sub: str) -> None:
        if self._overlay is None:
            return
        obj = _resolve(doc_name, obj_name, sub)
        if not feature_effect.is_previewable(obj):
            self.unhovered()
            return
        self._leave_timer.stop()
        self._hover = (obj.Document.Name, obj.Name)
        self._show_timer.start(WARM_DELAY_MS if self._warm else HOVER_DELAY_MS)

    def unhovered(self) -> None:
        if self._overlay is None or self._hover is None:
            return
        self._show_timer.stop()
        self._leave_timer.start(LEAVE_GRACE_MS)

    def selection_changed(self) -> None:
        if self._overlay is not None:
            self._show_timer.start(0)

    def model_changed(self) -> None:
        if self._overlay is not None:
            self._overlay.key = None  # redraw: the shapes may have changed
            self._show_timer.start(0)

    def _left(self) -> None:
        self._hover = None
        self._warm = False
        self._refresh()

    # Showing -------------------------------------------------------------------------

    def _refresh(self) -> None:
        if self._overlay is None:
            return
        obj = self._target()
        if obj is None:
            self._overlay.hide()
            self._show_pill(None)
            return
        key = (obj.Document.Name, obj.Name)
        if self._overlay.key == key:
            return
        try:
            items = [(shape, _color(role)) for shape, role in feature_effect.effect(obj)]
            nothing = not items and feature_effect.changes_nothing(obj)
        except Exception as exc:
            App.Console.PrintLog("Nyro UI: feature preview of %s failed: %s\n" % (obj.Label, exc))
            items, nothing = [], False
        self._show_pill(obj if nothing else None)
        if not items:
            self._overlay.hide()
            return
        body = feature_effect.owner(obj)
        ghosts = [body.ViewObject] if body is not None and body.ViewObject is not None and body.Visibility else []
        self._overlay.show(obj.Document, items, key, fade=not self._warm, ghosts=ghosts)
        self._warm = self._hover is not None

    def _show_pill(self, obj) -> None:
        """A feature that changes nothing: says so instead of showing an empty preview."""
        if self._hud is None:
            return
        if not alive(self._hud):
            self._hud = Hud(BOTTOM, row=1)
        view = mainwindow.active_3d_view()
        if obj is None or view is None:
            self._hud.hide()
            return
        self._hud.clear()
        self._hud.setToolTip("")
        self._hud.add_text(obj.Label)
        self._hud.add_separator()
        if getattr(obj, "Suppressed", False):
            self._hud.add_label(translate("suppressed: changes nothing"))
        else:
            self._hud.add_label(translate("changes nothing"))
            self._hud.setToolTip(translate("The body is the same before and after this feature, "
                                           "e.g. a pocket that cuts only air"))
        self._hud.show_over(view)

    def _target(self):
        if Gui.ActiveDocument is None or Gui.ActiveDocument.getInEdit() is not None or \
                (self._isolate is not None and self._isolate.is_isolated()):
            return None
        if self._hover is not None:
            doc_name, obj_name = self._hover
            if doc_name in App.listDocuments():
                obj = App.getDocument(doc_name).getObject(obj_name)
                if obj is not None:
                    return obj
        selection = Gui.Selection.getSelectionEx()
        if len(selection) == 1 and not any(selection[0].SubElementNames):
            obj = selection[0].Object
            if feature_effect.is_previewable(obj):
                return obj
        return None


def _resolve(doc_name: str, obj_name: str, sub: str):
    """The object of a preselection without a face, edge or vertex: a tree row.
    Inside a body the row may come as the body plus a path ("Pad.")."""
    if doc_name not in App.listDocuments():
        return None
    obj = App.getDocument(doc_name).getObject(obj_name)
    if obj is None or not sub:
        return obj
    if not sub.endswith("."):
        return None  # a face, edge or vertex under the mouse in the 3D view
    try:
        return obj.getSubObject(sub, retType=1)
    except Exception:
        return None


def _color(role: str):
    if role == feature_effect.ADD:
        return add_color()
    if role == feature_effect.REMOVE:
        return remove_color()
    return geometry_color()


def _single_shot(slot) -> QtCore.QTimer:
    timer = QtCore.QTimer()
    timer.setSingleShot(True)
    timer.timeout.connect(slot)
    return timer

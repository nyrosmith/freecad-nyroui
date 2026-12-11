# SPDX-License-Identifier: MIT
"""Rollback line of the model tree (part of the tree style).

Every PartDesign body shows where its Tip is: a thin accent line between the
Tip (below its last visible child) and the next step of the history. It runs
from a handle in the body's own chevron column (free below the body's row,
away from the features' chevrons and pills) to the end of the wider of the
two pills next to it. Dragging the handle moves
the Tip; it snaps to the gaps after features. FreeCAD's command
PartDesign_MoveTip does the move (visibility and undo as in FreeCAD).
Features after the Tip are rolled back and drawn faded by the delegate.

`Rollback` knows the bodies (read from the documents, cached until a document
observer reports a relevant change) and the drag in progress; the tree style's
delegate asks it how to draw an item and records the Tip's item.
`RollbackLine` draws the line over a tree's viewport and drags it.
"""

from dataclasses import dataclass

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtCore, QtGui, QtWidgets

from ..core import commands
from ..core.i18n import translate

RELEVANT_PROPERTIES = {"Group", "Tip", "Label"}


@dataclass(frozen=True)
class Info:
    """One object of a body's history, as the tree shows it."""
    body: tuple  # (document name, body name)
    name: str
    position: int  # index in the body's history (Body.Group without the Origin)
    can_be_tip: bool


def history(body) -> list:
    """(name, can be Tip) for the body's features in history order."""
    return [(obj.Name, obj.isDerivedFrom("PartDesign::Feature"))
            for obj in body.Group if not obj.isDerivedFrom("App::Origin")]


def tip_position(body, entries: list) -> int:
    tip = getattr(body, "Tip", None)
    if tip is None:
        return -1
    return next((n for n, (name, _tip) in enumerate(entries) if name == tip.Name), -1)


def index_labels(index) -> tuple:
    """(document label, item label) of a tree item; the document is the top-level item."""
    label = index.data(QtCore.Qt.ItemDataRole.DisplayRole)
    node = index
    while node.parent().isValid():
        node = node.parent()
    return node.data(QtCore.Qt.ItemDataRole.DisplayRole), label


class _Observer:
    def __init__(self, rollback):
        self._rollback = rollback

    def _changed(self, *_args):
        self._rollback.invalidate()

    slotCreatedObject = slotDeletedObject = _changed  # noqa: N815 - FreeCAD API
    slotCreatedDocument = slotDeletedDocument = slotRelabelDocument = _changed  # noqa: N815

    def slotChangedObject(self, _obj, prop):  # noqa: N802 - FreeCAD API
        if prop in RELEVANT_PROPERTIES:
            self._rollback.invalidate()


class Rollback:
    """Tip and history of every body, and the drag in progress."""

    def __init__(self, on_change):
        self._on_change = on_change  # repaints the trees
        self._items = None  # {(document label, object label): Info}
        self._tips = {}  # {body: Tip position}
        self._histories = {}  # {body: [(name, can be Tip)]}
        self._drag = None  # (body, target position, target name)
        self._pending = False
        self._observer = _Observer(self)
        App.addDocumentObserver(self._observer)

    def stop(self) -> None:
        App.removeDocumentObserver(self._observer)
        self._on_change = None

    def invalidate(self) -> None:
        self._items = None
        if not self._pending:
            self._pending = True
            QtCore.QTimer.singleShot(0, self._notify)

    def _notify(self) -> None:
        self._pending = False
        if self._on_change is not None:
            self._on_change()

    def _build(self) -> None:
        self._items, self._tips, self._histories = {}, {}, {}
        for doc in App.listDocuments().values():
            for body in doc.Objects:
                if body.TypeId != "PartDesign::Body":
                    continue
                key = (doc.Name, body.Name)
                entries = history(body)
                self._tips[key] = tip_position(body, entries)
                self._histories[key] = entries
                for position, (name, can_be_tip) in enumerate(entries):
                    label = doc.getObject(name).Label
                    self._items[(doc.Label, label)] = Info(key, name, position, can_be_tip)

    # Questions of the delegate -------------------------------------------------

    def info(self, index):
        if self._items is None:
            self._build()
        return self._items.get(index_labels(index))

    def marker_position(self, body: tuple) -> int:
        if self._drag is not None and self._drag[0] == body:
            return self._drag[1]
        return self._tips.get(body, -1)

    def is_marker(self, info) -> bool:
        return info is not None and info.position == self.marker_position(info.body)

    def is_rolled_back(self, info) -> bool:
        if info is None:
            return False
        marker = self.marker_position(info.body)
        return marker >= 0 and info.position > marker

    def is_dragging(self) -> bool:
        return self._drag is not None

    # Drag -------------------------------------------------------------------------

    def start_drag(self, info) -> None:
        self._drag = (info.body, info.position, info.name)

    def drag_to(self, info) -> None:
        """Moves the drag to the gap after `info`, or after the last feature
        before it that can be the Tip (a sketch cannot)."""
        if self._drag is None or info is None or info.body != self._drag[0]:
            return
        entries = self._histories.get(info.body, [])
        for position in range(min(info.position, len(entries) - 1), -1, -1):
            name, can_be_tip = entries[position]
            if can_be_tip:
                self._drag = (info.body, position, name)
                return

    def finish_drag(self, cancel: bool = False) -> None:
        drag, self._drag = self._drag, None
        if drag is None or cancel:
            return
        body, position, name = drag
        if position != self._tips.get(body, -1):
            _move_tip(body[0], name)


def _move_tip(doc_name: str, name: str) -> None:
    if not commands.exists("PartDesign_MoveTip"):
        commands.ensure_loaded(["PartDesignWorkbench"])
    # The command works on the selection; the user's selection comes back
    # afterwards, otherwise the whole body would stay highlighted.
    previous = [(s.DocumentName, s.ObjectName, list(s.SubElementNames) or [""])
                for s in Gui.Selection.getSelectionEx("", 0)]
    Gui.Selection.clearSelection()
    Gui.Selection.addSelection(doc_name, name)
    Gui.runCommand("PartDesign_MoveTip")
    Gui.Selection.clearSelection()
    for doc, obj, subs in previous:
        for sub in subs:
            try:
                Gui.Selection.addSelection(doc, obj, sub)
            except Exception:  # nosec B112 - the object may be gone
                continue


class RollbackLine(QtWidgets.QWidget):
    """Draws the rollback lines of one tree and drags them.

    A transparent widget over the viewport (a child of the tree, not of the
    viewport, which would move it when the view scrolls). Mouse events go to
    the viewport, where an event filter picks up the ones on a line.
    """

    HANDLE = 4  # radius of the handle
    GRAB = 7  # pixels around the handle's center that grab it
    DEFAULT_LENGTH = 80  # past the Tip's start if a neighbouring pill has not been painted yet

    def __init__(self, tree, delegate, rollback: Rollback):
        super().__init__(tree)
        self.setObjectName("NyroUIRollbackLine")
        self.setAttribute(QtCore.Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self._tree = tree
        self._delegate = delegate
        self._rollback = rollback
        self._hover = None  # body whose line is under the mouse
        self._cursor = False
        viewport = tree.viewport()
        self.setGeometry(viewport.geometry())
        self.show()
        viewport.installEventFilter(self)

    def stop(self) -> None:
        QtWidgets.QApplication.instance().removeEventFilter(self)
        self._tree.viewport().removeEventFilter(self)
        self._set_cursor(None)
        self.hide()

    # Geometry -------------------------------------------------------------------

    def _index(self, persistent):
        return persistent.model().index(persistent.row(), persistent.column(), persistent.parent())

    def _pill_end(self, index):
        if not index.isValid():
            return None
        end = self._delegate.pill_ends.get(index_labels(index))
        return None if end is None else self._tree.visualRect(index).left() + end

    def _lines(self) -> list:
        """(body, y, handle x, right) of every visible line, in viewport coordinates."""
        lines = []
        for body, persistent in list(self._delegate.markers.items()):
            if not persistent.isValid():
                continue
            index = self._index(persistent)
            info = self._rollback.info(index)
            if info is None or info.body != body or not self._rollback.is_marker(info):
                continue
            rect = self._tree.visualRect(index)
            if rect.isEmpty():
                continue  # inside a collapsed item
            last = index
            model = index.model()
            while self._tree.isExpanded(last) and model.rowCount(last):
                last = model.index(model.rowCount(last) - 1, 0, last)
            ends = [e for e in (self._pill_end(last), self._pill_end(self._tree.indexBelow(last))) if e is not None]
            right = max(ends) if ends else rect.left() + self.DEFAULT_LENGTH
            # The body's chevron column: one indentation step left of its features.
            handle = rect.left() - self._tree.indentation() * 3 // 2
            lines.append((body, self._tree.visualRect(last).bottom() + 1, handle, right))
        return lines

    def _line_at(self, pos: QtCore.QPoint):
        for body, y, handle, _right in self._lines():
            if abs(pos.y() - y) <= self.GRAB and abs(pos.x() - handle) <= self.GRAB:
                return body
        return None

    # Painting -----------------------------------------------------------------------

    def paintEvent(self, _event) -> None:  # noqa: N802 - Qt API
        color = self._delegate.line_color
        painter = QtGui.QPainter(self)
        painter.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
        for body, y, handle, right in self._lines():
            strong = body == self._hover or self._rollback.is_dragging()
            width = 2 if strong else 1
            painter.setPen(QtCore.Qt.PenStyle.NoPen)
            painter.setBrush(color)
            painter.drawRect(QtCore.QRectF(handle, y - width / 2, right - handle, width))
            radius = self.HANDLE + 1 if strong else self.HANDLE
            painter.drawEllipse(QtCore.QPointF(handle, y), radius, radius)

    # Mouse ----------------------------------------------------------------------------

    def _set_cursor(self, shape) -> None:
        viewport = self._tree.viewport()
        if shape is None:
            if self._cursor:
                viewport.unsetCursor()
            self._cursor = False
        else:
            viewport.setCursor(shape)
            self._cursor = True

    def _set_hover(self, body) -> None:
        if body != self._hover:
            self._hover = body
            self.update()

    def _drag_to(self, pos: QtCore.QPoint) -> None:
        """The gap nearest to the mouse: after the row above the mouse's half row."""
        viewport = self._tree.viewport()
        index = self._tree.indexAt(QtCore.QPoint(viewport.width() // 2, pos.y()))
        if not index.isValid():
            return
        if pos.y() < self._tree.visualRect(index).center().y():
            index = self._tree.indexAbove(index)
        # The body's own step: the highest item above it that belongs to the body
        # (a sketch shown under its Pad belongs to the Pad's step).
        best = None
        node = index
        while node.isValid():
            info = self._rollback.info(node)
            if info is not None:
                best = info
            node = node.parent()
        self._rollback.drag_to(best)
        viewport.update()
        self.update()

    def _finish(self) -> None:
        QtWidgets.QApplication.instance().removeEventFilter(self)
        self._set_cursor(None)
        try:
            self._rollback.finish_drag()
        finally:
            self._tree.viewport().update()
            self.update()

    def eventFilter(self, watched, event) -> bool:  # noqa: N802 - Qt API
        kind = event.type()
        Type = QtCore.QEvent.Type
        if (self._rollback.is_dragging() and kind in (Type.MouseMove, Type.MouseButtonRelease)
                and isinstance(watched, QtWidgets.QWidget)):
            # While dragging this filter also sits on the application: FreeCAD's
            # overlay takes the release off the tree and passes it on to the 3D
            # view, before the viewport's own filters see it. Only widgets: the
            # window must still see the release to end Qt's implicit mouse grab.
            pos = self._tree.viewport().mapFromGlobal(event.globalPosition().toPoint())
            if kind == Type.MouseButtonRelease or not event.buttons() & QtCore.Qt.MouseButton.LeftButton:
                self._finish()
            else:
                self._drag_to(pos)
            return True
        if watched is not self._tree.viewport():
            return False  # the application filter: everything else goes on as usual
        if kind in (Type.Resize, Type.Move):
            self.setGeometry(self._tree.viewport().geometry())
            return False
        if kind == Type.MouseButtonPress and event.button() == QtCore.Qt.MouseButton.LeftButton:
            body = self._line_at(event.position().toPoint())
            if body is None:
                return False
            persistent = self._delegate.markers[body]
            self._rollback.start_drag(self._rollback.info(self._index(persistent)))
            QtWidgets.QApplication.instance().installEventFilter(self)
            self._set_cursor(QtCore.Qt.CursorShape.SizeVerCursor)
            self.update()
            return True
        if kind == Type.MouseButtonDblClick and self._line_at(event.position().toPoint()) is not None:
            return True
        if kind in (Type.MouseMove, Type.HoverMove):
            pos = event.position().toPoint()
            if self._rollback.is_dragging():
                return True  # a hover move; the mouse moves are handled above
            body = self._line_at(pos)
            self._set_hover(body)
            self._set_cursor(QtCore.Qt.CursorShape.SizeVerCursor if body is not None else None)
            return False
        if kind == Type.ToolTip and self._line_at(event.pos()) is not None:
            QtWidgets.QToolTip.showText(event.globalPos(), translate(
                "End of the body's history. Drag the handle to roll back or forward."), self._tree.viewport())
            return True
        if kind == Type.Leave and not self._rollback.is_dragging():
            self._set_hover(None)
            self._set_cursor(None)
        return False

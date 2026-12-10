# SPDX-License-Identifier: MIT
"""Model tree items drawn in a quiet frame, with hover and selection inside it.

Wraps FreeCAD's own item delegate instead of replacing it: FreeCAD still
draws icon and text and creates the rename editor. Nyro UI only draws the
frame and the hover/selection fill, sized to the item's content rather than
the whole row. Colors follow the active theme. On deactivation the original
delegate and the tree's own stylesheet are put back.
"""

from PySide import QtCore, QtGui, QtWidgets

from ..core import context, mainwindow, palette, settings

FRAME_RADIUS = 4
FRAME_PADDING = 8  # added to the content width
VERTICAL_GAP = 1  # free pixels above and below each frame
INNER_PADDING = 2  # between frame and content, top and bottom
ACTIVE_BAR = 4  # width of the accent bar of the active body/part
SCOPE_BAR = 2  # width of the accent edge of items inside the active body/part
ACTIVE_KINDS = ("pdbody", "part")
ICON_SIZE = 14
FONT_SCALE = 0.92
STATE = QtWidgets.QStyle.StateFlag
# The view paints hover and selection across the whole row before the delegate
# runs; this keeps that row band transparent so only the frame shows them. The
# item background also hides FreeCAD's own colors for the active body and the
# object in edit; the delegate draws both itself.
NO_ROW_BAND = (
    "QTreeView::item:hover, QTreeView::item:selected,"
    " QTreeView::branch:hover, QTreeView::branch:selected"
    " { background: transparent; border: none; }"
    " QTreeView::item { padding: 0 2px; background: transparent; }"
    " QTreeView { show-decoration-selected: 0; }"
)


def _active_labels(doc_label: str) -> set:
    labels = set()
    for kind in ACTIVE_KINDS:
        obj = context.active_object(kind)
        try:
            if obj is not None and obj.Document.Label == doc_label:
                labels.add(obj.Label)
        except Exception:
            continue
    return labels


def _active_state(index) -> tuple:
    """(is the active body/part, is inside it) for a tree item.

    Matched by label within the item's document (the top-level item). FreeCAD
    repaints items when the active body changes, so no polling is needed.
    """
    if not index.parent().isValid():
        return False, False
    chain = []
    node = index
    while node.parent().isValid():
        chain.append(node.data(QtCore.Qt.ItemDataRole.DisplayRole))
        node = node.parent()
    labels = _active_labels(node.data(QtCore.Qt.ItemDataRole.DisplayRole))
    if not labels:
        return False, False
    return chain[0] in labels, any(label in labels for label in chain[1:])


def _is_in_edit(index) -> bool:
    """True for the object in edit mode (e.g. a sketch being edited).

    FreeCAD marks it with an item background, which the tree style hides.
    """
    obj = context.edit_object()
    if obj is None:
        return False
    try:
        return obj.Label == index.data(QtCore.Qt.ItemDataRole.DisplayRole)
    except Exception:
        return False


def _alpha(color: QtGui.QColor, opacity: float) -> QtGui.QColor:
    result = QtGui.QColor(color)
    result.setAlphaF(opacity)
    return result


class _FrameDelegate(QtWidgets.QStyledItemDelegate):
    def __init__(self, original: QtWidgets.QAbstractItemDelegate, colors: palette.Colors, parent):
        super().__init__(parent)
        self._original = original
        self.set_colors(colors)

    def set_colors(self, colors: palette.Colors) -> None:
        # Pills are the text color at low opacity: they read on any background
        # without knowing it (the palette does not reflect the stylesheet).
        self._fill = _alpha(colors.text, 0.06)
        self._frame = _alpha(colors.text, 0.12)
        self._hover_fill = _alpha(colors.text, 0.11)
        self._hover_frame = _alpha(colors.text, 0.24)
        strong = palette.strong_accent(colors)
        self._active_fill = _alpha(strong, 0.16)
        self._active_frame = _alpha(strong, 0.85)
        self._active_bar = strong
        self._scope_bar = _alpha(strong, 0.55)
        self._selected_fill = _alpha(strong, 0.3)
        self._selected_frame = _alpha(strong, 0.9)
        # In edit: a lighter fill but a heavier, dashed edge, so it differs from a selection.
        self._edit_fill = _alpha(strong, 0.14)
        self._edit_frame = strong

    @property
    def original(self) -> QtWidgets.QAbstractItemDelegate:
        return self._original

    # Painting -----------------------------------------------------------------

    @staticmethod
    def _compact(option) -> QtWidgets.QStyleOptionViewItem:
        compact = QtWidgets.QStyleOptionViewItem(option)
        font = QtGui.QFont(option.font)
        font.setPointSizeF(font.pointSizeF() * FONT_SCALE)
        compact.font = font
        compact.fontMetrics = QtGui.QFontMetrics(font)
        compact.decorationSize = QtCore.QSize(ICON_SIZE, ICON_SIZE)
        return compact

    def paint(self, painter, option, index) -> None:
        if index.column() != 0:
            self._original.paint(painter, option, index)
            return
        option = self._compact(option)
        if not index.parent().isValid():
            # The document: a heading without a pill.
            self._paint_plain(painter, option, index)
            return
        active, inside = _active_state(index)
        editing = _is_in_edit(index)
        lead = ACTIVE_BAR + 2 if active else 0  # room for the accent bar
        content = self._original.sizeHint(option, index).width() + FRAME_PADDING + lead
        frame = QtCore.QRect(option.rect)
        frame.setWidth(min(content, option.rect.width() - 2))
        frame.adjust(0, VERTICAL_GAP, 0, -VERTICAL_GAP)

        selected = bool(option.state & STATE.State_Selected)
        hover = bool(option.state & STATE.State_MouseOver)
        if selected:
            fill, border = self._selected_fill, self._selected_frame
        elif editing:
            fill, border = self._edit_fill, self._edit_frame
        elif hover:
            fill, border = self._hover_fill, self._hover_frame
        elif active:
            fill, border = self._active_fill, self._active_frame
        else:
            fill, border = self._fill, self._frame

        painter.save()
        painter.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
        pen = QtGui.QPen(border, 1.5 if editing and not selected else 1)
        if editing and not selected:
            pen.setStyle(QtCore.Qt.PenStyle.DashLine)
        painter.setPen(pen)
        painter.setBrush(fill)
        painter.drawRoundedRect(QtCore.QRectF(frame).adjusted(0.5, 0.5, -0.5, -0.5), FRAME_RADIUS, FRAME_RADIUS)
        if active:
            # The body/part new features go into: an accent bar along the pill's left edge.
            bar = QtCore.QRectF(frame.left() + 2, frame.top() + 3, ACTIVE_BAR, frame.height() - 6)
            painter.setPen(QtCore.Qt.PenStyle.NoPen)
            painter.setBrush(self._active_bar)
            painter.drawRoundedRect(bar, ACTIVE_BAR / 2, ACTIVE_BAR / 2)
        elif inside:
            # Items of the active body/part: a thin accent edge marks the scope.
            edge = QtCore.QRectF(frame.left() + 1, frame.top() + 4, SCOPE_BAR, frame.height() - 8)
            painter.setPen(QtCore.Qt.PenStyle.NoPen)
            painter.setBrush(self._scope_bar)
            painter.drawRoundedRect(edge, SCOPE_BAR / 2, SCOPE_BAR / 2)
        painter.restore()

        # FreeCAD draws icon and text, without its own full-width highlight.
        inner = QtWidgets.QStyleOptionViewItem(option)
        inner.state &= ~(STATE.State_Selected | STATE.State_MouseOver | STATE.State_HasFocus)
        inner.rect = frame.adjusted(FRAME_PADDING // 2 + lead, 0, 0, 0)
        self._original.paint(painter, inner, index)

    def _paint_plain(self, painter, option, index) -> None:
        inner = QtWidgets.QStyleOptionViewItem(option)
        inner.state &= ~(STATE.State_Selected | STATE.State_MouseOver | STATE.State_HasFocus)
        self._original.paint(painter, inner, index)

    def sizeHint(self, option, index) -> QtCore.QSize:  # noqa: N802 - Qt API
        if index.column() != 0:
            return self._original.sizeHint(option, index)
        option = self._compact(option)
        size = self._original.sizeHint(option, index)
        content = max(option.fontMetrics.height(), ICON_SIZE)
        return QtCore.QSize(size.width() + FRAME_PADDING, content + 2 * (INNER_PADDING + VERTICAL_GAP))

    # Editing stays FreeCAD's ----------------------------------------------------

    def createEditor(self, parent, option, index):  # noqa: N802 - Qt API
        return self._original.createEditor(parent, option, index)

    def setEditorData(self, editor, index) -> None:  # noqa: N802 - Qt API
        self._original.setEditorData(editor, index)

    def setModelData(self, editor, model, index) -> None:  # noqa: N802 - Qt API
        self._original.setModelData(editor, model, index)

    def updateEditorGeometry(self, editor, option, index) -> None:  # noqa: N802 - Qt API
        self._original.updateEditorGeometry(editor, option, index)

    def editorEvent(self, event, model, option, index) -> bool:  # noqa: N802 - Qt API
        return self._original.editorEvent(event, model, option, index)

    def helpEvent(self, event, view, option, index) -> bool:  # noqa: N802 - Qt API
        return self._original.helpEvent(event, view, option, index)


class TreeStyle:
    name = "tree_style"

    def __init__(self):
        self._installed = []  # (tree, delegate, original stylesheet)
        self._watcher = None

    def activate(self) -> None:
        if not settings.tree_style_enabled():
            return
        colors = palette.current()
        for tree in mainwindow.model_trees():
            delegate = _FrameDelegate(tree.itemDelegate(), colors, tree)
            sheet = tree.styleSheet()
            tree.setItemDelegate(delegate)
            tree.setStyleSheet((sheet + "\n" if sheet else "") + NO_ROW_BAND)
            self._installed.append((tree, delegate, sheet))
        self._watcher = palette.PaletteWatcher(self._restyle)

    def deactivate(self) -> None:
        if self._watcher is not None:
            self._watcher.stop()
            self._watcher = None
        for tree, delegate, sheet in self._installed:
            try:
                if tree.itemDelegate() is delegate:
                    tree.setItemDelegate(delegate.original)
                tree.setStyleSheet(sheet)
            except RuntimeError:
                pass  # the tree was deleted meanwhile
            delegate.deleteLater()
        self._installed = []

    def _restyle(self) -> None:
        colors = palette.current()
        for tree, delegate, _sheet in self._installed:
            delegate.set_colors(colors)
            tree.viewport().update()

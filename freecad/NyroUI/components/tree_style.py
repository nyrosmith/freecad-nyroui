# SPDX-License-Identifier: MIT
"""Model tree items drawn in a quiet frame, with hover and selection inside it.

Wraps FreeCAD's own item delegate instead of replacing it: FreeCAD still
draws icon and text and creates the rename editor. Nyro UI only draws the
frame and the hover/selection fill, sized to the item's content rather than
the whole row. Colors follow the active theme. On deactivation the original
delegate and the tree's own stylesheet are put back.
"""

from PySide import QtCore, QtGui, QtWidgets

from ..core import mainwindow, palette, settings

FRAME_RADIUS = 4
FRAME_PADDING = 8  # added to the content width
VERTICAL_GAP = 1  # free pixels above and below each frame
INNER_PADDING = 2  # between frame and content, top and bottom
ICON_SIZE = 14
FONT_SCALE = 0.92
STATE = QtWidgets.QStyle.StateFlag
# The view paints hover and selection across the whole row before the delegate
# runs; this keeps that row band transparent so only the frame shows them.
NO_ROW_BAND = (
    "QTreeView::item:hover, QTreeView::item:selected,"
    " QTreeView::branch:hover, QTreeView::branch:selected"
    " { background: transparent; border: none; }"
    " QTreeView::item { padding: 0 2px; }"
)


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
        self._selected_fill = _alpha(colors.accent, 0.3)
        self._selected_frame = colors.accent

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
        content = self._original.sizeHint(option, index).width() + FRAME_PADDING
        frame = QtCore.QRect(option.rect)
        frame.setWidth(min(content, option.rect.width() - 2))
        frame.adjust(0, VERTICAL_GAP, 0, -VERTICAL_GAP)

        selected = bool(option.state & STATE.State_Selected)
        hover = bool(option.state & STATE.State_MouseOver)
        if selected:
            fill, border = self._selected_fill, self._selected_frame
        elif hover:
            fill, border = self._hover_fill, self._hover_frame
        else:
            fill, border = self._fill, self._frame

        painter.save()
        painter.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
        painter.setPen(QtGui.QPen(border, 1))
        painter.setBrush(fill)
        painter.drawRoundedRect(QtCore.QRectF(frame).adjusted(0.5, 0.5, -0.5, -0.5), FRAME_RADIUS, FRAME_RADIUS)
        painter.restore()

        # FreeCAD draws icon and text, without its own full-width highlight.
        inner = QtWidgets.QStyleOptionViewItem(option)
        inner.state &= ~(STATE.State_Selected | STATE.State_MouseOver | STATE.State_HasFocus)
        inner.rect = frame.adjusted(FRAME_PADDING // 2, 0, 0, 0)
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

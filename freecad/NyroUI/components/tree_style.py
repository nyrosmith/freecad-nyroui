# SPDX-License-Identifier: MIT
"""Model tree items drawn in a quiet frame, with hover and selection inside it.

Wraps FreeCAD's own item delegate instead of replacing it: FreeCAD still
draws icon and text and creates the rename editor. Nyro UI only draws the
frame and the hover/selection fill, sized to the item's content rather than
the whole row. Colors follow the active theme. On deactivation the original
delegate and the tree's own stylesheet are put back.
"""

from PySide import QtCore, QtGui, QtWidgets

from ..core import context, mainwindow, palette, problems, settings
from .hud import error_color
from .tree_rollback import Rollback, RollbackLine, index_labels
from .tree_search import TreeSearch

class Metrics:
    """Sizes of the pills. Docked, the tree is a quiet list; in the overlay
    the pills float over the model: same pill size, a little more space
    between them, and a translucent surface so
    they read over the model without hiding it (see FLOATING)."""

    def __init__(self, radius, padding, gap, inner, icon, font_scale, surface):
        self.radius = radius  # corner radius of a pill
        self.padding = padding  # added to the content width
        self.gap = gap  # free pixels above and below each pill
        self.inner = inner  # between pill and content, top and bottom
        self.icon = icon
        self.font_scale = font_scale
        self.surface = surface  # opacity of the solid surface under each pill, 0 = none


QUIET = Metrics(radius=4, padding=8, gap=2, inner=2, icon=14, font_scale=0.92, surface=0.0)
FLOATING = Metrics(radius=4, padding=8, gap=2, inner=2, icon=14, font_scale=0.92, surface=0.6)

ACTIVE_BAR = 4  # width of the accent bar of the active body/part
SCOPE_BAR = 2  # width of the accent edge of items inside the active body/part
ACTIVE_KINDS = ("pdbody", "part")
INDENTATION = 20  # per level; FreeCAD uses 12
CHEVRON_GAP = 4  # free space between the chevron/line and the pill
ROLLED_BACK_OPACITY = 0.4  # icon and text of features after the Tip
# Search matches in amber, the usual find-in-page color: the accent already
# marks the active body and the selection.
MATCH_DARK = QtGui.QColor(232, 168, 40)
MATCH_LIGHT = QtGui.QColor(184, 110, 0)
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
    def __init__(self, original: QtWidgets.QAbstractItemDelegate, colors: palette.Colors,
                 metrics: Metrics, rollback: Rollback, parent: QtWidgets.QTreeView):
        super().__init__(parent)
        self._original = original
        self._m = metrics
        self._rollback = rollback
        self._tree = parent
        self.markers = {}  # {body: persistent index of the Tip's item}, read by the rollback line
        self.pill_ends = {}  # {(document label, item label): right end of the pill, relative to the item rect}
        self.search = None  # TreeSearch of this tree, if the search field is on
        self.problems = False  # mark recompute problems (setting ErrorHints)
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
        # Search: every match framed, the current one filled as well.
        # Recompute problems: the cause framed in red, follow-up errors only faintly.
        error = error_color(colors)
        self._cause_fill = _alpha(error, 0.14)
        self._cause_frame = error
        self._follow_up_frame = _alpha(error, 0.45)
        found = MATCH_DARK if colors.is_dark else MATCH_LIGHT
        self._match_fill = _alpha(found, 0.08)
        self._match_frame = _alpha(found, 0.75)
        self._current_fill = _alpha(found, 0.28)
        self._current_frame = found
        # Rollback line below the Tip. Features after the Tip get no pill at all
        # (only faded content), so they differ from hidden objects, which
        # FreeCAD already greys out.
        self.line_color = strong
        # Floating: a translucent surface under every pill, so it reads over the model.
        self._surface = _alpha(palette.elevated(colors), self._m.surface) if self._m.surface else None
        if self._surface is not None:
            self._frame = _alpha(colors.text, 0.14)

    @property
    def original(self) -> QtWidgets.QAbstractItemDelegate:
        return self._original

    def content_shift(self, index) -> int:
        """How far icon and text are drawn right of where FreeCAD puts them
        (pill gap, padding, accent bar). FreeCAD's own hit tests, e.g. the
        visibility eye, still use the unshifted position."""
        if index.column() != 0 or (not index.parent().isValid() and self._surface is None):
            return 0
        lead = ACTIVE_BAR + 2 if _active_state(index)[0] else 0
        return CHEVRON_GAP + self._m.padding // 2 + lead

    # Painting -----------------------------------------------------------------

    def _compact(self, option) -> QtWidgets.QStyleOptionViewItem:
        compact = QtWidgets.QStyleOptionViewItem(option)
        font = QtGui.QFont(option.font)
        font.setPointSizeF(font.pointSizeF() * self._m.font_scale)
        compact.font = font
        compact.fontMetrics = QtGui.QFontMetrics(font)
        compact.decorationSize = QtCore.QSize(self._m.icon, self._m.icon)
        return compact

    def paint(self, painter, option, index) -> None:
        if index.column() != 0:
            self._original.paint(painter, option, index)
            return
        option = self._compact(option)
        if not index.parent().isValid() and self._surface is None:
            # The document: a heading without a pill (floating: with one,
            # otherwise it would not read over the model).
            self._paint_plain(painter, option, index)
            return
        active, inside = _active_state(index)
        editing = _is_in_edit(index)
        info = self._rollback.info(index)
        rolled_back = self._rollback.is_rolled_back(info)
        marker = info is not None and info.can_be_tip and self._rollback.is_marker(info)
        lead = ACTIVE_BAR + 2 if active else 0  # room for the accent bar
        content = self._original.sizeHint(option, index).width() + self._m.padding + lead
        frame = QtCore.QRect(option.rect)
        frame.setLeft(option.rect.left() + CHEVRON_GAP)
        frame.setWidth(min(content, option.rect.width() - CHEVRON_GAP - 2))
        frame.adjust(0, self._m.gap, 0, -self._m.gap)

        selected = bool(option.state & STATE.State_Selected)
        hover = bool(option.state & STATE.State_MouseOver)
        match = self.search is not None and self.search.is_match(index)
        current = match and self.search.is_current(index)
        problem = problems.state(index_labels(index)) if self.problems else ""
        if selected:
            fill, border = self._selected_fill, self._selected_frame
        elif current:
            fill, border = self._current_fill, self._current_frame
        elif match:
            fill, border = self._match_fill, self._match_frame
        elif problem == problems.CAUSE:
            fill, border = self._cause_fill, self._cause_frame
        elif problem == problems.FOLLOW_UP:
            fill, border = (self._hover_fill if hover else self._fill), self._follow_up_frame
        elif editing:
            fill, border = self._edit_fill, self._edit_frame
        elif hover:
            fill, border = self._hover_fill, self._hover_frame
        elif marker and self._rollback.is_dragging():
            fill, border = self._active_fill, self._active_frame  # where the Tip will go
        elif active:
            fill, border = self._active_fill, self._active_frame
        elif rolled_back:
            fill = border = QtGui.QColor(QtCore.Qt.GlobalColor.transparent)
        else:
            fill, border = self._fill, self._frame

        painter.save()
        painter.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
        cause = problem == problems.CAUSE
        pen = QtGui.QPen(border, 1.5 if (editing or current or cause) and not selected else 1)
        if (editing or problem == problems.FOLLOW_UP) and not selected and not match:
            pen.setStyle(QtCore.Qt.PenStyle.DashLine)
        shape = QtCore.QRectF(frame).adjusted(0.5, 0.5, -0.5, -0.5)
        radius = self._m.radius
        if self._surface is not None:
            painter.setPen(QtCore.Qt.PenStyle.NoPen)
            painter.setBrush(self._surface)
            if rolled_back:
                painter.setOpacity(ROLLED_BACK_OPACITY)  # a ghost of the pill: still readable over the model
            painter.drawRoundedRect(shape, radius, radius)
            painter.setOpacity(1.0)
        painter.setPen(pen)
        painter.setBrush(fill)
        painter.drawRoundedRect(shape, radius, radius)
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
        if marker:
            self.markers[info.body] = QtCore.QPersistentModelIndex(index)
        self.pill_ends[index_labels(index)] = frame.right() - option.rect.left()
        painter.restore()

        # FreeCAD draws icon and text, without its own full-width highlight.
        inner = QtWidgets.QStyleOptionViewItem(option)
        inner.state &= ~(STATE.State_Selected | STATE.State_MouseOver | STATE.State_HasFocus)
        inner.rect = frame.adjusted(self._m.padding // 2 + lead, 0, 0, 0)
        if rolled_back and not match:
            painter.save()
            painter.setOpacity(ROLLED_BACK_OPACITY)
            self._original.paint(painter, inner, index)
            painter.restore()
        else:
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
        content = max(option.fontMetrics.height(), self._m.icon)
        return QtCore.QSize(
            size.width() + self._m.padding + CHEVRON_GAP, content + 2 * (self._m.inner + self._m.gap)
        )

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


class _ClickMapper(QtCore.QObject):
    """Maps clicks on the drawn item content to where FreeCAD expects it.

    The pill draws icon and text further right than FreeCAD lays them out,
    but FreeCAD's hit tests (e.g. the visibility eye) use its own layout. So a
    click is moved left by the same amount; a click on the pill's left
    padding goes onto the text, so it selects instead of hiding the object."""

    TYPES = (QtCore.QEvent.Type.MouseButtonPress, QtCore.QEvent.Type.MouseButtonRelease,
             QtCore.QEvent.Type.MouseButtonDblClick)

    def __init__(self, tree, delegate):
        super().__init__(tree)
        self._tree = tree
        self._delegate = delegate
        self._sending = False
        tree.viewport().installEventFilter(self)

    def eventFilter(self, _watched, event) -> bool:  # noqa: N802 - Qt API
        if self._sending or event.type() not in self.TYPES:
            return False
        pos = event.position().toPoint()
        index = self._tree.indexAt(pos)
        if not index.isValid() or index.column() != 0:
            return False
        shift = self._delegate.content_shift(index)
        if not shift:
            return False
        rect = self._tree.visualRect(index)
        if pos.x() < rect.left():
            return False  # chevron and branch lines: FreeCAD's own handling
        if pos.x() - rect.left() >= shift:
            x = pos.x() - shift
        else:
            x = rect.center().x()  # on the text: select
        mapped = QtCore.QPointF(x, event.position().y())
        clone = QtGui.QMouseEvent(event.type(), mapped, self._tree.viewport().mapToGlobal(mapped),
                                  event.button(), event.buttons(), event.modifiers())
        self._sending = True
        try:
            QtWidgets.QApplication.sendEvent(self._tree.viewport(), clone)
        finally:
            self._sending = False
        return True

    def stop(self) -> None:
        self._tree.viewport().removeEventFilter(self)


class _IndentationKeeper(QtCore.QObject):
    """Keeps the wider indentation: FreeCAD sets its own value again whenever the
    stylesheet is applied (StyleChange), e.g. when the theme switches or a
    document opens. Ours is restored right after that event, before the next
    paint, so the tree does not visibly jump; the paint check is a fallback.
    FreeCAD's latest value is remembered for deactivation."""

    def __init__(self, tree: QtWidgets.QTreeView):
        super().__init__(tree)
        self._tree = tree
        self.original = tree.indentation()
        self._pending = False
        tree.installEventFilter(self)
        tree.viewport().installEventFilter(self)
        self._apply()

    def _apply(self) -> None:
        self._pending = False
        current = self._tree.indentation()
        if current != INDENTATION:
            self.original = current
            self._tree.setIndentation(INDENTATION)

    def eventFilter(self, watched, event) -> bool:  # noqa: N802 - Qt API
        kind = event.type()
        if watched is self._tree and kind == QtCore.QEvent.Type.StyleChange:
            self._schedule()  # FreeCAD resets the indentation while handling it
        elif kind == QtCore.QEvent.Type.Paint and self._tree.indentation() != INDENTATION:
            self._schedule()
        return False

    def _schedule(self) -> None:
        if not self._pending:
            self._pending = True
            QtCore.QTimer.singleShot(0, self, self._apply)

    def stop(self) -> None:
        self._tree.removeEventFilter(self)
        self._tree.viewport().removeEventFilter(self)
        self._tree.setIndentation(self.original)


class TreeStyle:
    name = "tree_style"

    def __init__(self):
        self._installed = []  # (tree, delegate, original stylesheet, indentation keeper, click mapper, rollback line)
        self._searches = {}  # tree -> TreeSearch
        self._watcher = None
        self._panels = None
        self._rollback = None
        self._problems = None

    def activate(self) -> None:
        if not settings.tree_style_enabled():
            return
        self._rollback = Rollback(self._repaint)
        if settings.error_hints_enabled():
            self._problems = problems.Watcher(self._repaint)
        self._install_new()
        self._watcher = palette.PaletteWatcher(self._restyle)
        # FreeCAD may build the tree anew while Nyro UI is active (e.g. when the
        # overlay switches tree and property view to separate panels).
        self._panels = mainwindow.PanelWatcher(self._install_new)

    def _install_new(self) -> None:
        colors = palette.current()
        styled = [entry[0] for entry in self._installed]
        for tree in mainwindow.model_trees():
            if tree in styled:
                continue
            # In the overlay the tree floats over the model (see overlay.py).
            metrics = FLOATING if settings.overlay_enabled() else QUIET
            delegate = _FrameDelegate(tree.itemDelegate(), colors, metrics, self._rollback, tree)
            sheet = tree.styleSheet()
            delegate.problems = self._problems is not None
            tree.setItemDelegate(delegate)
            tree.setStyleSheet((sheet + "\n" if sheet else "") + NO_ROW_BAND)
            # Wider steps make the levels easier to tell apart.
            keeper = _IndentationKeeper(tree)
            clicks = _ClickMapper(tree, delegate)
            # Installed after the click mapper, so it sees the mouse first.
            line = RollbackLine(tree, delegate, self._rollback)
            self._installed.append((tree, delegate, sheet, keeper, clicks, line))
            if settings.tree_search_enabled():
                search = TreeSearch(tree, colors, metrics is FLOATING)
                if search.installed:
                    delegate.search = search
                    self._searches[tree] = search
                else:
                    search.stop()  # the tree is not in FreeCAD's tree panel

    def deactivate(self) -> None:
        if self._panels is not None:
            self._panels.stop()
            self._panels = None
        if self._watcher is not None:
            self._watcher.stop()
            self._watcher = None
        if self._problems is not None:
            self._problems.stop()
            self._problems = None
        for search in self._searches.values():
            search.stop()
        self._searches = {}
        for tree, delegate, sheet, keeper, clicks, line in self._installed:
            try:
                delegate.search = None
                line.stop()
                line.deleteLater()
                keeper.stop()
                keeper.deleteLater()
                clicks.stop()
                clicks.deleteLater()
                if tree.itemDelegate() is delegate:
                    tree.setItemDelegate(delegate.original)
                tree.setStyleSheet(sheet)
                delegate.deleteLater()
            except RuntimeError:
                pass  # the tree (and with it the delegate) was deleted meanwhile
        self._installed = []
        if self._rollback is not None:
            self._rollback.stop()
            self._rollback = None

    def _repaint(self) -> None:
        for tree, *_rest, line in self._installed:
            try:
                tree.viewport().update()
                line.update()
            except RuntimeError:
                pass  # FreeCAD rebuilt the tree meanwhile

    def _restyle(self) -> None:
        colors = palette.current()
        for tree, delegate, *_rest in self._installed:
            try:
                delegate.set_colors(colors)
                if delegate.search is not None:
                    delegate.search.set_colors(colors, delegate.search.floating)
                tree.viewport().update()
            except RuntimeError:
                pass  # FreeCAD rebuilt the tree meanwhile

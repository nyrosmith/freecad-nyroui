# SPDX-License-Identifier: MIT
"""Edit mode of the ribbon: the layout is changed directly in the ribbon.

While editing, a banner above the ribbon offers Undo, Reset, Cancel and Done,
and the page of the current tab is replaced by an edit page:

- every group shows all its commands, pinned ones first and the ones of the
  group menu dimmed behind a dashed divider; nothing collapses, the page
  scrolls horizontally instead;
- hidden tabs and groups are shown dimmed, context tabs appear as tabs;
- commands do not run: a shield over the page turns clicks into options
  (a popover at the element) and drags into moves; dragging a command across
  the divider pins or unpins it;
- "+" at the end of a group opens the command library, whose entries can be
  dragged into any group; "+ Group" at the end of the page adds a group.

All changes go to a working copy. Done hands it to the ribbon to save,
Cancel drops it. Undo restores snapshots of the working copy.
"""

import FreeCADGui as Gui
from PySide import QtCore, QtGui, QtWidgets

from ...core import commands, palette, settings
from ...core.i18n import QT_TRANSLATE_NOOP, translate
from . import model
from .buttons import BODY_HEIGHT, ROWS, CommandButton

MIME = "application/x-nyroui-command"
DROP_LINE = 3
FRAME_WIDTH = 2
FRAME_RADIUS = 5
MENU_OPACITY = 0.45
HIDDEN_OPACITY = 0.35
LIBRARY_SIZE = QtCore.QSize(340, 520)

SIZE_CHOICES = (
    ("", QT_TRANSLATE_NOOP("NyroUI", "Inherit")),
    ("large", QT_TRANSLATE_NOOP("NyroUI", "Large")),
    ("medium", QT_TRANSLATE_NOOP("NyroUI", "Medium")),
    ("small", QT_TRANSLATE_NOOP("NyroUI", "Small")),
)

COLLAPSE_CHOICES = (
    ("auto", QT_TRANSLATE_NOOP("NyroUI", "As needed")),
    ("last", QT_TRANSLATE_NOOP("NyroUI", "Last")),
    ("never", QT_TRANSLATE_NOOP("NyroUI", "Never")),
)
COLLAPSE_TIP = QT_TRANSLATE_NOOP("NyroUI", "When the window is too narrow, groups collapse into one button "
                                           "with a menu. Buttons are never shown smaller than set.")


def collapse_combo(current: str, on_change, parent) -> QtWidgets.QComboBox:
    """Choice of a group's collapse mode (model.COLLAPSE)."""
    combo = QtWidgets.QComboBox(parent)
    for key, label in COLLAPSE_CHOICES:
        combo.addItem(translate(label), key)
    combo.setCurrentIndex(max(0, combo.findData(current)))
    combo.setToolTip(translate(COLLAPSE_TIP))
    combo.activated.connect(lambda _i: on_change(combo.currentData()))
    return combo


def command_text(command_id: str) -> str:
    return commands.clean_text(commands.info(command_id).get("menuText", "")) or command_id


def _dim(widget: QtWidgets.QWidget, opacity: float) -> None:
    effect = QtWidgets.QGraphicsOpacityEffect(widget)
    effect.setOpacity(opacity)
    widget.setGraphicsEffect(effect)


# Edit page ----------------------------------------------------------------------------

class _Target:
    """A clickable element of the edit page."""

    def __init__(self, widget, kind: str, group_id: str = "", command_id: str = "", pinned: bool = True):
        self.widget = widget
        self.kind = kind  # "group", "command", "add_command" or "add_group"
        self.group_id = group_id
        self.command_id = command_id
        self.pinned = pinned


class EditPage(QtWidgets.QScrollArea):
    """Edit view of one tab. Has the interface RibbonBar expects of a page."""

    context_requested = QtCore.Signal(str, str, QtCore.QPoint)

    def __init__(self, session, tab: model.Tab, colors, parent=None):
        super().__init__(parent)
        self.setObjectName("NyroUIRibbonPage")
        self._session = session
        self._tab = tab
        self._colors = colors
        self.targets = []
        self.setFrameShape(QtWidgets.QFrame.Shape.NoFrame)
        self.setWidgetResizable(True)
        self.setVerticalScrollBarPolicy(QtCore.Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setHorizontalScrollBarPolicy(QtCore.Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        self.content = QtWidgets.QWidget(self)
        self.content.setObjectName("NyroUIRibbonPage")
        layout = QtWidgets.QHBoxLayout(self.content)
        layout.setContentsMargins(4, 0, 4, 2)
        layout.setSpacing(2)
        for n, group in enumerate(tab.groups):
            if n:
                layout.addWidget(self._separator("NyroUIGroupSeparator"))
            layout.addWidget(self._group_widget(group))
        layout.addWidget(self._separator("NyroUIGroupSeparator"))
        add_group = self._add_button(translate("+ Group"), translate("Add a group to this tab"))
        layout.addWidget(add_group, 0, QtCore.Qt.AlignmentFlag.AlignVCenter)
        self.targets.append(_Target(add_group, "add_group"))
        layout.addStretch(1)
        # Scroll instead of squeezing the buttons (which would elide their labels).
        self.content.setMinimumWidth(self.content.sizeHint().width())
        self.setWidget(self.content)
        self.shield = _Shield(self)
        self.content.installEventFilter(self)
        bar = self.horizontalScrollBar().sizeHint().height()
        self.setFixedHeight(self.content.sizeHint().height() + bar)

    # RibbonBar page interface
    def refit(self) -> None:
        self.shield.setGeometry(self.content.rect())
        self.shield.raise_()

    def eventFilter(self, watched, event) -> bool:  # noqa: N802 - Qt API
        if watched is self.content and event.type() == QtCore.QEvent.Type.Resize:
            self.refit()
        return False

    def _separator(self, name: str) -> QtWidgets.QFrame:
        line = QtWidgets.QFrame(self.content)
        line.setObjectName(name)
        line.setFrameShape(QtWidgets.QFrame.Shape.VLine)
        line.setFixedWidth(1)
        return line

    def _add_button(self, text: str, tooltip: str, parent=None) -> QtWidgets.QToolButton:
        button = QtWidgets.QToolButton(parent or self.content)
        button.setObjectName("NyroUIEditAdd")
        button.setText(text)
        button.setToolTip(tooltip)
        button.setFocusPolicy(QtCore.Qt.FocusPolicy.NoFocus)
        return button

    def _group_widget(self, group: model.Group) -> QtWidgets.QWidget:
        box = QtWidgets.QWidget(self.content)
        box.setObjectName("NyroUIRibbonGroup")
        outer = QtWidgets.QVBoxLayout(box)
        outer.setContentsMargins(4, 2, 4, 0)
        outer.setSpacing(0)
        body = QtWidgets.QWidget(box)
        body.setFixedHeight(BODY_HEIGHT)
        row = QtWidgets.QHBoxLayout(body)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(1)
        pinned = [i for i in group.items if i.pinned]
        in_menu = [i for i in group.items if not i.pinned]
        self._add_items(row, body, group, pinned, True)
        if in_menu:
            divider = QtWidgets.QFrame(body)
            divider.setObjectName("NyroUIEditMenuDivider")
            divider.setFixedWidth(6)
            divider.setToolTip(translate("Commands right of this line are only in the group menu"))
            row.addWidget(divider)
            self._add_items(row, body, group, in_menu, False)
        add = self._add_button("+", translate("Add commands to this group"), body)
        row.addWidget(add, 0, QtCore.Qt.AlignmentFlag.AlignVCenter)
        self.targets.append(_Target(add, "add_command", group.id))
        outer.addWidget(body)
        title = QtWidgets.QLabel(translate(group.title) if not group.custom else group.title, box)
        title.setObjectName("NyroUIGroupTitle")
        title.setAlignment(QtCore.Qt.AlignmentFlag.AlignCenter)
        if group.hidden:
            title.setText(translate("%s (hidden)") % title.text())
            _dim(box, HIDDEN_OPACITY)
        outer.addWidget(title)
        # Groups first: a command target inside wins in target_at.
        self.targets.insert(0, _Target(box, "group", group.id))
        return box

    def _add_items(self, row, body, group, items, pinned: bool) -> None:
        column = None
        default = settings.button_size()
        for item in items:
            size = model.effective_size(item, group, self._tab, default) if pinned else "medium"
            if not settings.show_labels() and size == "medium":
                size = "small"
            button = self._command_button(item.command, size, body)
            if not pinned:
                _dim(button, MENU_OPACITY)
            self.targets.append(_Target(button, "command", group.id, item.command, pinned))
            if size == "large":
                column = None
                row.addWidget(button, 0, QtCore.Qt.AlignmentFlag.AlignTop)
                continue
            if column is None or column.count() >= ROWS:
                column = QtWidgets.QVBoxLayout()
                column.setSpacing(0)
                column.setContentsMargins(0, 0, 0, 0)
                column.setAlignment(QtCore.Qt.AlignmentFlag.AlignTop)
                row.addLayout(column)
            column.addWidget(button, 0, QtCore.Qt.AlignmentFlag.AlignLeft)

    def _command_button(self, command_id: str, size: str, parent) -> QtWidgets.QToolButton:
        actions = commands.actions(command_id)
        if not actions:
            button = QtWidgets.QToolButton(parent)
            button.setText(command_id)
            button.setToolTip(translate("Command not available: %s") % command_id)
            button.setFixedHeight(22)
            return button
        button = CommandButton(command_id, actions, size, settings.show_labels(), self._colors, parent)
        # A picture of the command: always shown as available, never updated.
        button.disconnect_actions()
        button.setEnabled(True)
        button.setChecked(False)
        return button

    # Geometry -------------------------------------------------------------------------

    def rect_of(self, widget) -> QtCore.QRect:
        return QtCore.QRect(widget.mapTo(self.content, QtCore.QPoint(0, 0)), widget.size())

    def target_at(self, pos: QtCore.QPoint):
        found = None
        for target in self.targets:
            if self.rect_of(target.widget).contains(pos):
                found = target  # later (inner) targets win over their group
        return found

    def find(self, kind: str, group_id: str, command_id: str = ""):
        return next((t for t in self.targets if t.kind == kind and t.group_id == group_id
                     and t.command_id == command_id), None)

    def _groups(self) -> list:
        return sorted((t for t in self.targets if t.kind == "group"),
                      key=lambda t: self.rect_of(t.widget).left())

    def _line(self, x: int, top: int, height: int) -> QtCore.QRect:
        return QtCore.QRect(x - DROP_LINE // 2, top, DROP_LINE, height)

    def command_drop_at(self, pos: QtCore.QPoint, dragged: str = ""):
        """((group, anchor command, after, pinned), indicator) for a command dropped at pos."""
        groups = self._groups()
        if not groups:
            return None
        group = next((g for g in groups if pos.x() <= self.rect_of(g.widget).right()), groups[-1])
        area = self.rect_of(group.widget)
        buttons = [t for t in self.targets if t.kind == "command" and t.group_id == group.group_id]
        if not buttons:
            return (group.group_id, "", True, True), self._line(area.left() + 6, area.top() + 4, BODY_HEIGHT - 8)
        rects = {id(t): self.rect_of(t.widget) for t in buttons}
        over = next((t for t in buttons if rects[id(t)].contains(pos)), None)
        if over is None:
            over = min(buttons, key=lambda t: (rects[id(t)].center() - pos).manhattanLength())
        if over.command_id == dragged:
            return None
        rect = rects[id(over)]
        if rect.height() < BODY_HEIGHT / 2:  # small buttons stacked in rows
            after = pos.y() > rect.center().y()
            y = rect.bottom() + 1 if after else rect.top()
            line = QtCore.QRect(rect.left(), y - DROP_LINE // 2, rect.width(), DROP_LINE)
        else:
            after = pos.x() > rect.center().x()
            line = self._line(rect.right() + 1 if after else rect.left(), rect.top(), rect.height())
        return (group.group_id, over.command_id, after, over.pinned), line

    def group_drop_at(self, pos: QtCore.QPoint, dragged: str):
        """(group to insert before or "" for the end, indicator) for a dragged group."""
        groups = self._groups()
        if not groups:
            return None
        before = next((g for g in groups if pos.x() < self.rect_of(g.widget).center().x()), None)
        ids = [g.group_id for g in groups]
        index = ids.index(dragged)
        target = before.group_id if before is not None else ""
        following = ids[index + 1] if index + 1 < len(ids) else ""
        if target in (dragged, following):
            return None
        last = self.rect_of(groups[-1].widget)
        x = self.rect_of(before.widget).left() - 2 if before is not None else last.right() + 2
        return target, self._line(x, last.top() + 2, last.height() - 4)


class _Shield(QtWidgets.QWidget):
    """Covers the edit page: clicks, drags, drops, selection frame."""

    def __init__(self, page: EditPage):
        super().__init__(page.content)
        self._page = page
        self._press = None  # (position, target)
        self._dragging = False
        self._drop = None  # (target data, indicator rect)
        self.setMouseTracking(True)
        self.setAcceptDrops(True)
        self.setGeometry(page.content.rect())
        self.raise_()

    @property
    def _session(self):
        return self._page._session

    def mousePressEvent(self, event) -> None:  # noqa: N802 - Qt API
        if event.button() == QtCore.Qt.MouseButton.LeftButton:
            pos = event.position().toPoint()
            self._press = (pos, self._page.target_at(pos))
            self._dragging = False

    def mouseMoveEvent(self, event) -> None:  # noqa: N802 - Qt API
        pos = event.position().toPoint()
        if self._press is None:
            self._hover(pos)
            return
        start, target = self._press
        if target is None or target.kind not in ("command", "group"):
            return
        if not self._dragging:
            if (pos - start).manhattanLength() < QtWidgets.QApplication.startDragDistance():
                return
            self._dragging = True
            self.setCursor(QtCore.Qt.CursorShape.ClosedHandCursor)
            QtWidgets.QToolTip.hideText()
        if target.kind == "command":
            self._drop = self._page.command_drop_at(pos, target.command_id)
        else:
            self._drop = self._page.group_drop_at(pos, target.group_id)
        self.update()

    def mouseReleaseEvent(self, _event) -> None:  # noqa: N802 - Qt API
        press, drop, dragging = self._press, self._drop, self._dragging
        self._press, self._drop, self._dragging = None, None, False
        self.unsetCursor()
        self.update()
        if press is None or press[1] is None:
            return
        target = press[1]
        if not dragging:
            self._session.clicked(target)
        elif drop is not None and target.kind == "command":
            self._session.move_command(target.group_id, target.command_id, *drop[0])
        elif drop is not None:
            self._session.move_group(target.group_id, drop[0])

    def _hover(self, pos) -> None:
        target = self._page.target_at(pos)
        shape = QtCore.Qt.CursorShape
        if target is None:
            self.unsetCursor()
            self.setToolTip("")
        elif target.kind in ("add_command", "add_group"):
            self.setCursor(shape.PointingHandCursor)
            self.setToolTip(target.widget.toolTip())
        else:
            self.setCursor(shape.OpenHandCursor)
            if target.kind == "command":
                tip = command_text(target.command_id)
                if not target.pinned:
                    tip = translate("%s (in the group menu)") % tip
            else:
                tip = translate("Click for options, drag to move")
            self.setToolTip(tip)

    # Drops from the command library
    def dragEnterEvent(self, event) -> None:  # noqa: N802 - Qt API
        if event.mimeData().hasFormat(MIME):
            event.acceptProposedAction()

    def dragMoveEvent(self, event) -> None:  # noqa: N802 - Qt API
        self._drop = self._page.command_drop_at(event.position().toPoint())
        self.update()
        if self._drop is not None:
            event.acceptProposedAction()
        else:
            event.ignore()

    def dragLeaveEvent(self, _event) -> None:  # noqa: N802 - Qt API
        self._drop = None
        self.update()

    def dropEvent(self, event) -> None:  # noqa: N802 - Qt API
        drop, self._drop = self._drop, None
        self.update()
        command_id = bytes(event.mimeData().data(MIME)).decode()
        if drop is not None and command_id:
            event.acceptProposedAction()
            QtCore.QTimer.singleShot(0, lambda: self._session.add_command(command_id, *drop[0]))

    def paintEvent(self, _event) -> None:  # noqa: N802 - Qt API
        painter = QtGui.QPainter(self)
        painter.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
        accent = palette.strong_accent(self._page._colors)
        selected = self._session.selected_target(self._page)
        if selected is not None:
            rect = QtCore.QRectF(self._page.rect_of(selected.widget)).adjusted(-1, -1, 1, 1)
            fill = QtGui.QColor(accent)
            fill.setAlphaF(0.12)
            painter.setPen(QtGui.QPen(accent, FRAME_WIDTH))
            painter.setBrush(fill)
            inset = FRAME_WIDTH / 2
            painter.drawRoundedRect(rect.adjusted(inset, inset, -inset, -inset), FRAME_RADIUS, FRAME_RADIUS)
        if self._drop is not None:
            painter.setPen(QtCore.Qt.PenStyle.NoPen)
            painter.setBrush(accent)
            painter.drawRoundedRect(QtCore.QRectF(self._drop[1]), DROP_LINE / 2, DROP_LINE / 2)


# Popover ---------------------------------------------------------------------------------

class _Popover(QtWidgets.QFrame):
    """Options of one element, shown right below it; closes on outside clicks."""

    def __init__(self, title: str, parent):
        super().__init__(parent, QtCore.Qt.WindowType.Popup)
        self.setObjectName("NyroUIEditPopover")
        self.setFrameShape(QtWidgets.QFrame.Shape.StyledPanel)
        outer = QtWidgets.QVBoxLayout(self)
        outer.setContentsMargins(12, 10, 12, 10)
        heading = QtWidgets.QLabel(title, self)
        font = heading.font()
        font.setBold(True)
        heading.setFont(font)
        outer.addWidget(heading)
        self.form = QtWidgets.QFormLayout()
        self.form.setLabelAlignment(QtCore.Qt.AlignmentFlag.AlignLeft)
        outer.addLayout(self.form)
        self.actions = QtWidgets.QHBoxLayout()
        outer.addLayout(self.actions)

    def size_combo(self, current, on_change) -> None:
        combo = QtWidgets.QComboBox(self)
        for key, label in SIZE_CHOICES:
            combo.addItem(translate(label), key)
        combo.setCurrentIndex(max(0, combo.findData(current or "")))
        combo.activated.connect(lambda _i: on_change(combo.currentData() or None))
        self.form.addRow(translate("Size:"), combo)

    def check(self, text: str, checked: bool, on_change, tooltip: str = "") -> None:
        box = QtWidgets.QCheckBox(text, self)
        box.setChecked(checked)
        box.setToolTip(tooltip)
        box.toggled.connect(on_change)
        self.form.addRow("", box)

    def button(self, text: str, slot, close: bool = True) -> QtWidgets.QPushButton:
        button = QtWidgets.QPushButton(text, self)
        button.setAutoDefault(False)

        def run():
            if close:
                self.close()
            slot()
        button.clicked.connect(run)
        self.actions.addWidget(button)
        return button

    def show_below(self, global_rect: QtCore.QRect) -> None:
        self.adjustSize()
        screen = QtGui.QGuiApplication.screenAt(global_rect.center()) or QtGui.QGuiApplication.primaryScreen()
        area = screen.availableGeometry()
        x = min(max(area.left(), global_rect.left()), area.right() - self.width())
        y = global_rect.bottom() + 6
        if y + self.height() > area.bottom():
            y = global_rect.top() - self.height() - 6
        self.move(x, y)
        self.show()


# Command library ---------------------------------------------------------------------------

class _CommandList(QtWidgets.QListWidget):
    def __init__(self, parent):
        super().__init__(parent)
        self.setDragEnabled(True)
        self.setDragDropMode(QtWidgets.QAbstractItemView.DragDropMode.DragOnly)
        self.setIconSize(QtCore.QSize(16, 16))

    def mimeData(self, items):  # noqa: N802 - Qt API
        data = QtCore.QMimeData()
        if items:
            data.setData(MIME, items[0].data(QtCore.Qt.ItemDataRole.UserRole).encode())
        return data


class _Library(QtWidgets.QFrame):
    """All FreeCAD commands; drag one into a group or double-click to add it
    to the target group."""

    def __init__(self, session, parent):
        flags = QtCore.Qt.WindowType.Tool | QtCore.Qt.WindowType.FramelessWindowHint
        super().__init__(parent, flags)
        self._session = session
        self.setObjectName("NyroUIEditLibrary")
        self.setFrameShape(QtWidgets.QFrame.Shape.StyledPanel)
        layout = QtWidgets.QVBoxLayout(self)
        layout.setContentsMargins(10, 8, 10, 10)
        head = QtWidgets.QHBoxLayout()
        title = QtWidgets.QLabel(translate("Add commands"), self)
        font = title.font()
        font.setBold(True)
        title.setFont(font)
        head.addWidget(title, 1)
        close = QtWidgets.QToolButton(self)
        close.setText("✕")
        close.setAutoRaise(True)
        close.setToolTip(translate("Close"))
        close.clicked.connect(self.hide)
        head.addWidget(close)
        layout.addLayout(head)
        self.target = QtWidgets.QLabel(self)
        self.target.setWordWrap(True)
        layout.addWidget(self.target)
        self.search = QtWidgets.QLineEdit(self)
        self.search.setPlaceholderText(translate("Search"))
        self.search.setClearButtonEnabled(True)
        self.search.textChanged.connect(self._filter)
        layout.addWidget(self.search)
        self.list = _CommandList(self)
        self.list.itemDoubleClicked.connect(self._add)
        layout.addWidget(self.list, 1)
        load = QtWidgets.QPushButton(translate("Load commands of all workbenches"), self)
        load.setAutoDefault(False)
        load.clicked.connect(self._load_all)
        layout.addWidget(load)
        self._filled = False

    def open_for(self, group_title: str) -> None:
        self.target.setText(
            translate("Drag a command into any group, or double-click to add it to “%s”.") % group_title
        )
        if not self._filled:
            self._fill()
        mw = self.parentWidget()
        self.resize(LIBRARY_SIZE.width(), min(LIBRARY_SIZE.height(), mw.height() - 160))
        top_right = mw.mapToGlobal(QtCore.QPoint(mw.width() - self.width() - 16, 0))
        bar = self._session.bar
        below = bar.mapToGlobal(QtCore.QPoint(0, bar.height() + 8)).y()
        self.move(top_right.x(), below)
        self.show()
        self.raise_()
        self.search.setFocus()

    def _fill(self) -> None:
        self._filled = True
        self.list.clear()
        entries = sorted(((command_text(c), c) for c in Gui.listCommands()), key=lambda e: e[0].casefold())
        for text, command_id in entries:
            # The module prefix of the id tells same-named commands apart (Fillet of PartDesign/Part/Sketcher).
            module = command_id.split("_", 1)[0] if "_" in command_id else ""
            item = QtWidgets.QListWidgetItem("%s  \u00b7  %s" % (text, module) if module else text)
            item.setData(QtCore.Qt.ItemDataRole.UserRole, command_id)
            item.setToolTip(command_id)
            pixmap = commands.info(command_id).get("pixmap", "")
            if pixmap:
                item.setIcon(commands.pixmap_icon(pixmap))
            self.list.addItem(item)
        self._filter(self.search.text())

    def _filter(self, text: str) -> None:
        needle = text.casefold()
        for row in range(self.list.count()):
            item = self.list.item(row)
            hay = (item.text() + " " + item.toolTip()).casefold()
            item.setHidden(bool(needle) and needle not in hay)

    def _load_all(self) -> None:
        commands.ensure_loaded(sorted(Gui.listWorkbenches()))
        self._fill()

    def _add(self, item) -> None:
        self._session.add_to_target(item.data(QtCore.Qt.ItemDataRole.UserRole))


# Banner ------------------------------------------------------------------------------------

class _Banner(QtWidgets.QFrame):
    def __init__(self, session, parent):
        super().__init__(parent)
        self.setObjectName("NyroUIEditBanner")
        layout = QtWidgets.QHBoxLayout(self)
        layout.setContentsMargins(10, 4, 6, 4)
        layout.setSpacing(6)
        title = QtWidgets.QLabel(translate("Editing the ribbon"), self)
        title.setObjectName("NyroUIEditBannerTitle")
        layout.addWidget(title)
        hint = QtWidgets.QLabel(
            translate("Click: options \u00b7 Drag: move \u00b7 +: add \u00b7 Click the current tab: tab options"), self)
        hint.setObjectName("NyroUIEditBannerHint")
        layout.addWidget(hint, 1)

        def button(text, slot, tip=""):
            b = QtWidgets.QPushButton(text, self)
            b.setAutoDefault(False)
            b.setToolTip(tip)
            b.clicked.connect(slot)
            layout.addWidget(b)
            return b
        button(translate("Add commands..."), session.open_library)
        self.undo = button(translate("Undo"), session.undo)
        button(translate("Reset to default"), session.reset, translate("Use the default ribbon layout"))
        button(translate("Cancel"), lambda: session.finish(False), translate("Discard all changes"))
        done = button(translate("Done"), lambda: session.finish(True), translate("Save the changes"))
        font = done.font()
        font.setBold(True)
        done.setFont(font)


# Session ----------------------------------------------------------------------------------------

class EditSession:
    """One edit of the ribbon layout. on_finish(data or None) gets the edited
    layout as dict after Done, None after Cancel."""

    def __init__(self, bar, colors, data: dict, default_data: dict, on_finish):
        self.bar = bar
        self._colors = colors
        self.layout = model.parse(data)
        self._default = default_data
        self._on_finish = on_finish
        self._undo = []
        self.tab = None
        self.page = None
        self._selection = None  # (kind, group id, command id)
        self._target_group = ""
        self._popover = None
        self._library = None
        self._banner = _Banner(self, bar)
        bar.set_banner(self._banner)
        bar.set_editing(True)
        self._update_banner()

    # Tabs ---------------------------------------------------------------------------

    def _tabs(self) -> list:
        return [t for t in self.layout.tabs + self.layout.context_tabs
                if not t.workbench or commands.is_available(t.workbench)]

    def _tab(self, tab_id: str):
        return next((t for t in self._tabs() if t.id == tab_id), None)

    def _refresh_tabs(self) -> None:
        entries = []
        for tab in self._tabs():
            title = translate(tab.title)
            if tab in self.layout.context_tabs:
                tip = translate("Context tab: shown while such an object is being edited")
            else:
                tip = translate(tab.description) if tab.description else title
            if tab.hidden:
                tip = translate("Hidden tab") + " – " + tip
            entries.append((tab.id, title, tip))
        self.bar.set_tabs(entries)
        for tab in self._tabs():
            if tab.hidden:
                button = self.bar.tab_button(tab.id)
                if button is not None:
                    _dim(button, 0.5)

    def start(self, tab_id: str, group_id: str = "", command_id: str = "") -> None:
        self._refresh_tabs()
        tab = self._tab(tab_id) or next(iter(self._tabs()), None)
        if tab is None:
            return
        if group_id:
            self._selection = ("command" if command_id else "group", group_id, command_id)
        self.show_tab(tab.id)
        target = self.selected_target(self.page)
        if target is not None:
            QtCore.QTimer.singleShot(0, lambda: self.page.ensureWidgetVisible(target.widget))

    def show_tab(self, tab_id: str) -> None:
        tab = self._tab(tab_id)
        if tab is None:
            return
        if self.tab is None or tab.id != self.tab.id:
            if self.tab is not None:
                self._selection = None
            commands.ensure_loaded(tab.required_workbenches())
        self.tab = tab
        self._rebuild()

    def tab_clicked(self, tab_id: str) -> None:
        if self.tab is not None and tab_id == self.tab.id:
            self._tab_popover()
        else:
            self.show_tab(tab_id)

    def _rebuild(self) -> None:
        scroll = self.page.horizontalScrollBar().value() if self.page is not None else 0
        self.bar.clear_pages()
        self.page = EditPage(self, self.tab, self._colors)
        self.bar.set_page(self.tab.id, self.page)
        self.bar.show_tab(self.tab.id)
        self.page.horizontalScrollBar().setValue(scroll)
        QtCore.QTimer.singleShot(0, lambda p=self.page, s=scroll: p.horizontalScrollBar().setValue(s))

    # Model access ---------------------------------------------------------------------

    def _group(self, group_id: str):
        return next((g for g in self.tab.groups if g.id == group_id), None) if self.tab else None

    def _item(self, group_id: str, command_id: str):
        group = self._group(group_id)
        return next((i for i in group.items if i.command == command_id), None) if group else None

    def selected_target(self, page):
        if self._selection is None or page is None:
            return None
        kind, group_id, command_id = self._selection
        return page.find(kind, group_id, command_id)

    def _select(self, kind: str, group_id: str, command_id: str = "") -> None:
        self._selection = (kind, group_id, command_id)
        if kind in ("group", "command"):
            self._target_group = group_id
        if self.page is not None:
            self.page.shield.update()

    def change(self, apply) -> None:
        """Applies one change to the working copy, undoable."""
        self._undo.append(model.to_dict(self.layout))
        apply()
        self._refresh_tabs()
        if self.tab is not None:
            self.bar.show_tab(self.tab.id)
        self._rebuild()
        self._update_banner()

    def _update_banner(self) -> None:
        self._banner.undo.setEnabled(bool(self._undo))

    # Clicks ---------------------------------------------------------------------------

    def clicked(self, target) -> None:
        if target.kind == "add_group":
            self._new_group()
        elif target.kind == "add_command":
            self._select("group", target.group_id)
            self.open_library()
        elif target.kind == "group":
            self._select("group", target.group_id)
            self._group_popover(target)
        else:
            self._select("command", target.group_id, target.command_id)
            self._command_popover(target)

    def _global_rect(self, widget) -> QtCore.QRect:
        return QtCore.QRect(widget.mapToGlobal(QtCore.QPoint(0, 0)), widget.size())

    def _open_popover(self, popover: _Popover, widget) -> None:
        if self._popover is not None:
            self._popover.close()
        self._popover = popover
        popover.show_below(self._global_rect(widget))

    def _command_popover(self, target) -> None:
        item = self._item(target.group_id, target.command_id)
        if item is None:
            return
        gid, cid = target.group_id, target.command_id
        pop = _Popover(command_text(cid), self.bar)

        def set_size(size):
            self.change(lambda: setattr(self._item(gid, cid), "size", size))
        pop.size_combo(item.size, set_size)
        pop.check(translate("Show in the ribbon"), item.pinned,
                  lambda on: self.change(lambda: self._set_pinned(gid, cid, on)),
                  translate("Otherwise the command is only in the menu behind the group title"))
        pop.button(translate("Remove from group"), lambda: self.change(lambda: self._remove(gid, cid)))
        self._open_popover(pop, target.widget)

    def _group_popover(self, target) -> None:
        group = self._group(target.group_id)
        if group is None:
            return
        gid = group.id
        title = group.title if group.custom else translate(group.title)
        pop = _Popover(translate("Group “%s”") % title, self.bar)
        name = QtWidgets.QLineEdit(title, pop)

        def rename():
            text = name.text().strip()
            if text and text != title:
                self.change(lambda: self._rename(gid, text))
        name.editingFinished.connect(rename)
        pop.form.addRow(translate("Name:"), name)
        pop.size_combo(group.size, lambda size: self.change(lambda: setattr(self._group(gid), "size", size)))
        collapse = collapse_combo(group.collapse, lambda mode: self.change(
            lambda: setattr(self._group(gid), "collapse", mode)), pop)
        pop.form.addRow(translate("Collapse:"), collapse)
        pop.check(translate("Hide group"), group.hidden,
                  lambda on: self.change(lambda: setattr(self._group(gid), "hidden", on)))
        delete = pop.button(translate("Delete group"), lambda: self.change(lambda: self._delete_group(gid)))
        if not group.custom:
            delete.setEnabled(False)
            delete.setToolTip(translate("Only groups you added can be deleted; hide this one instead"))
        self._open_popover(pop, target.widget)
        if group.custom and group.title == translate("New group"):
            name.selectAll()
            name.setFocus()

    def _tab_popover(self) -> None:
        tab = self.tab
        button = self.bar.tab_button(tab.id)
        if button is None:
            return
        tid = tab.id
        pop = _Popover(translate("Tab “%s”") % translate(tab.title), self.bar)
        pop.size_combo(tab.size, lambda size: self.change(lambda: setattr(self._tab(tid), "size", size)))
        pop.check(translate("Hide tab"), tab.hidden,
                  lambda on: self.change(lambda: setattr(self._tab(tid), "hidden", on)))
        siblings = self.layout.context_tabs if tab in self.layout.context_tabs else self.layout.tabs
        index = siblings.index(tab)
        left = pop.button(translate("◀ Move left"), lambda: self.change(lambda: self._move_tab(tid, -1)))
        right = pop.button(translate("Move right ▶"), lambda: self.change(lambda: self._move_tab(tid, 1)))
        left.setEnabled(index > 0)
        right.setEnabled(index < len(siblings) - 1)
        self._open_popover(pop, button)

    # Changes ----------------------------------------------------------------------------

    def _set_pinned(self, group_id: str, command_id: str, pinned: bool) -> None:
        group, item = self._group(group_id), self._item(group_id, command_id)
        item.pinned = pinned
        if pinned and not item.size:
            item.size = next((i.size for i in group.items if i.pinned and i is not item and i.size), None)

    def _remove(self, group_id: str, command_id: str) -> None:
        group = self._group(group_id)
        group.items.remove(self._item(group_id, command_id))
        self._select("group", group_id)

    def _rename(self, group_id: str, title: str) -> None:
        # A renamed built-in group keeps its id; the new title is shown as is
        # (translate() returns unknown texts unchanged).
        self._group(group_id).title = title

    def _delete_group(self, group_id: str) -> None:
        self.tab.groups.remove(self._group(group_id))
        self._selection = None

    def _move_tab(self, tab_id: str, delta: int) -> None:
        tab = self._tab(tab_id)
        siblings = self.layout.context_tabs if tab in self.layout.context_tabs else self.layout.tabs
        index = siblings.index(tab)
        target = index + delta
        if 0 <= target < len(siblings):
            siblings[index], siblings[target] = siblings[target], siblings[index]

    def _new_group(self) -> None:
        existing = {g.id for g in self.tab.groups}
        gid, n = "custom", 1
        while gid in existing:
            n += 1
            gid = "custom%d" % n
        self.change(lambda: self.tab.groups.append(model.Group(id=gid, title=translate("New group"), custom=True)))
        self._select("group", gid)
        target = self.page.find("group", gid)
        if target is not None:
            self.page.ensureWidgetVisible(target.widget)
            QtCore.QTimer.singleShot(0, lambda: self._group_popover(target))

    def move_command(self, from_id: str, command_id: str, to_id: str, anchor: str, after: bool,
                     pinned: bool) -> None:
        def apply():
            source, target = self._group(from_id), self._group(to_id)
            item = self._item(from_id, command_id)
            source.items.remove(item)
            item.pinned = pinned
            self._insert(target, item, anchor, after)
        self.change(apply)
        self._select("command", to_id, command_id)

    def move_group(self, group_id: str, before_id: str) -> None:
        def apply():
            group = self._group(group_id)
            self.tab.groups.remove(group)
            before = self._group(before_id)
            self.tab.groups.insert(self.tab.groups.index(before) if before else len(self.tab.groups), group)
        self.change(apply)
        self._select("group", group_id)

    @staticmethod
    def _insert(group, item, anchor: str, after: bool) -> None:
        anchor_item = next((i for i in group.items if i.command == anchor), None)
        if anchor_item is None:
            group.items.append(item)
        else:
            group.items.insert(group.items.index(anchor_item) + (1 if after else 0), item)

    def add_command(self, command_id: str, group_id: str, anchor: str = "", after: bool = True,
                    pinned: bool = True) -> None:
        group = self._group(group_id)
        if group is None:
            return
        if any(i.command == command_id for i in group.items):
            self._select("command", group_id, command_id)
            return
        self.change(lambda: self._insert(self._group(group_id), model.Item(command=command_id, pinned=pinned),
                                         anchor, after))
        self._select("command", group_id, command_id)
        target = self.page.find("command", group_id, command_id)
        if target is not None:
            self.page.ensureWidgetVisible(target.widget)

    def add_to_target(self, command_id: str) -> None:
        group_id = self._target_group if self._group(self._target_group) else ""
        if not group_id and self.tab and self.tab.groups:
            group_id = self.tab.groups[-1].id
        if group_id:
            self.add_command(command_id, group_id)

    # Banner actions ---------------------------------------------------------------------

    def open_library(self) -> None:
        if self._library is None:
            self._library = _Library(self, self.bar.window())
            self._library.setStyleSheet(self.bar.styleSheet())
        group = self._group(self._target_group) or (self.tab.groups[-1] if self.tab and self.tab.groups else None)
        if group is not None:
            self._target_group = group.id
        title = (group.title if group.custom else translate(group.title)) if group is not None else ""
        self._library.open_for(title)

    def undo(self) -> None:
        if not self._undo:
            return
        tab_id = self.tab.id if self.tab else ""
        self.layout = model.parse(self._undo.pop())
        self._refresh_tabs()
        self.tab = self._tab(tab_id) or next(iter(self._tabs()), None)
        if self.tab is not None:
            self._rebuild()
        self._update_banner()

    def reset(self) -> None:
        answer = QtWidgets.QMessageBox.question(
            self.bar, translate("Reset ribbon layout"),
            translate("Replace all ribbon changes with the default layout? You can still cancel the edit afterwards."),
        )
        if answer != QtWidgets.QMessageBox.StandardButton.Yes:
            return
        tab_id = self.tab.id if self.tab else ""

        def apply():
            self.layout = model.parse(self._default)
            self.tab = self._tab(tab_id) or next(iter(self._tabs()), None)
        self.change(apply)
        self._selection = None

    def finish(self, save: bool) -> None:
        data = model.to_dict(self.layout) if save else None
        self.dispose()
        self._on_finish(data)

    def dispose(self) -> None:
        if self._popover is not None:
            self._popover.close()
            self._popover = None
        if self._library is not None:
            self._library.hide()
            self._library.deleteLater()
            self._library = None
        self.bar.set_banner(None)
        self.bar.set_editing(False)
        self.bar.clear_pages()

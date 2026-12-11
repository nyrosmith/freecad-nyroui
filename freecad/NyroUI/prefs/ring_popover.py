# SPDX-License-Identifier: MIT
"""Panels of the ring editor. Each opens next to the object or button it belongs
to, and only through a button: "+" (add) or "✎" (edit). They change the layout
directly; the editor's undo takes changes back.

- CommandPopover: which command goes on a place (search, grouped like toolbars);
  on a free place of the ring it also offers a new group.
- GroupPopover: name and icon of a group.
- WhenPopover: when a ring appears.
- NewRingPopover: where and when a new ring appears, and what it starts with.
"""

from PySide import QtCore, QtGui, QtWidgets

from ..components.ringmenu import model
from ..core import commands, context, icons, palette
from ..core.context import SELECTION_KINDS
from ..core.i18n import QT_TRANSLATE_NOOP, translate
from . import ring_conditions as rc

ROLE = QtCore.Qt.ItemDataRole.UserRole
GAP = 14  # between the object and the panel
ICON_NAMES = {
    "star": QT_TRANSLATE_NOOP("NyroUI", "Star"),
    "heart": QT_TRANSLATE_NOOP("NyroUI", "Heart"),
    "bolt": QT_TRANSLATE_NOOP("NyroUI", "Bolt"),
    "bookmark": QT_TRANSLATE_NOOP("NyroUI", "Bookmark"),
    "wrench": QT_TRANSLATE_NOOP("NyroUI", "Wrench"),
    "flag": QT_TRANSLATE_NOOP("NyroUI", "Flag"),
}


def command_text(command_id: str) -> str:
    text = commands.clean_text(commands.info(command_id).get("menuText", "")) or command_id
    return text.replace("%1", "FreeCAD")  # e.g. "About %1"


def command_icon(command_id: str):
    pixmap = commands.info(command_id).get("pixmap", "")
    return commands.pixmap_icon(pixmap) if pixmap else None


class _Popover(QtWidgets.QFrame):
    def __init__(self, parent, title: str):
        super().__init__(parent, QtCore.Qt.WindowType.Popup)
        self.setAttribute(QtCore.Qt.WidgetAttribute.WA_DeleteOnClose)
        self.setFrameShape(QtWidgets.QFrame.Shape.StyledPanel)
        self.layout_ = QtWidgets.QVBoxLayout(self)
        self.layout_.setContentsMargins(12, 10, 12, 12)
        self.layout_.setSpacing(8)
        heading = QtWidgets.QLabel(title, self)
        font = heading.font()
        font.setBold(True)
        heading.setFont(font)
        self.layout_.addWidget(heading)

    def show_beside(self, anchor: QtCore.QPoint, offset: float, right: bool) -> None:
        """Left or right of anchor (global), offset px away, inside the screen."""
        self.adjustSize()
        area = _screen_area(anchor)
        x = anchor.x() + int(offset) + GAP if right else anchor.x() - int(offset) - GAP - self.width()
        if x + self.width() > area.right() or x < area.left():
            x = anchor.x() - int(offset) - GAP - self.width() if right else anchor.x() + int(offset) + GAP
        self._move_inside(area, x, anchor.y() - 40)
        self._show()

    def show_below(self, widget: QtWidgets.QWidget) -> None:
        self.adjustSize()
        pos = widget.mapToGlobal(QtCore.QPoint(0, widget.height() + 4))
        self._move_inside(_screen_area(pos), pos.x(), pos.y())
        self._show()

    def _move_inside(self, area, x: int, y: int) -> None:
        self.move(max(area.left(), min(x, area.right() - self.width())),
                  max(area.top(), min(y, area.bottom() - self.height())))

    def _show(self) -> None:
        self.show()


class CommandPopover(_Popover):
    """Emits chosen(command_id) or new_group(), then closes."""

    chosen = QtCore.Signal(str)
    new_group = QtCore.Signal()

    def __init__(self, parent, title: str, catalog: list, offer_group: bool):
        super().__init__(parent, title)
        colors = palette.current()
        self.setFixedWidth(340)
        if offer_group:
            group = QtWidgets.QPushButton(translate("New group"), self)
            group.setIcon(icons.node_icon("star", colors.text))
            group.setToolTip(translate("A button that opens several commands of your choice"))
            group.clicked.connect(self._group)
            self.layout_.addWidget(group)
        self.search = QtWidgets.QLineEdit(self)
        self.search.setPlaceholderText(translate("Search command"))
        self.search.setClearButtonEnabled(True)
        self.search.textChanged.connect(self._filter)
        self.search.returnPressed.connect(self._choose_best)
        self.search.installEventFilter(self)
        self.layout_.addWidget(self.search)
        self.list = QtWidgets.QListWidget(self)
        self.list.setIconSize(QtCore.QSize(18, 18))
        self.list.setMinimumHeight(340)
        self.list.itemClicked.connect(self._clicked)
        self.list.itemActivated.connect(self._clicked)
        self.layout_.addWidget(self.list, 1)
        header_font = QtGui.QFont(self.font())
        header_font.setBold(True)
        header_font.setPointSizeF(header_font.pointSizeF() * 0.9)
        for title_, command_ids in catalog:
            header = QtWidgets.QListWidgetItem(title_)
            header.setFlags(QtCore.Qt.ItemFlag.NoItemFlags)
            header.setFont(header_font)
            header.setForeground(QtGui.QBrush(colors.muted_text))
            self.list.addItem(header)
            for command_id in command_ids:
                item = QtWidgets.QListWidgetItem(command_text(command_id))
                item.setData(ROLE, command_id)
                item.setToolTip(command_id)
                icon = command_icon(command_id)
                if icon is not None:
                    item.setIcon(icon)
                self.list.addItem(item)

    def _show(self) -> None:
        super()._show()
        self.search.setFocus()

    def eventFilter(self, watched, event) -> bool:  # noqa: N802 - Qt API
        # Down arrow from the search field into the list.
        if watched is self.search and event.type() == QtCore.QEvent.Type.KeyPress \
                and event.key() == QtCore.Qt.Key.Key_Down:
            shown = self._shown()
            if shown:
                self.list.setFocus()
                self.list.setCurrentItem(shown[0])
                return True
        return super().eventFilter(watched, event)

    def _shown(self) -> list:
        return [self.list.item(r) for r in range(self.list.count())
                if not self.list.item(r).isHidden() and self.list.item(r).data(ROLE)]

    def _filter(self, text: str) -> None:
        needle = text.casefold()
        header = None
        header_used = False
        for row in range(self.list.count()):
            item = self.list.item(row)
            if not item.data(ROLE):
                if header is not None:
                    header.setHidden(not header_used)
                header, header_used = item, False
                continue
            hidden = bool(needle) and needle not in (item.text() + " " + item.toolTip()).casefold()
            item.setHidden(hidden)
            header_used = header_used or not hidden
        if header is not None:
            header.setHidden(not header_used)

    def _choose_best(self) -> None:
        """Enter takes a command whose name starts with the text ("fil" -> Fillet), else the first."""
        needle = self.search.text().casefold()
        shown = self._shown()
        best = [i for i in shown if i.text().casefold().startswith(needle)] or shown
        if best:
            self._clicked(best[0])

    def _clicked(self, item) -> None:
        command_id = item.data(ROLE)
        if command_id:
            self.close()
            self.chosen.emit(command_id)

    def _group(self) -> None:
        self.close()
        self.new_group.emit()


class GroupPopover(_Popover):
    """Emits renamed(text) while typing and icon_chosen(value); None asks for an SVG file."""

    renamed = QtCore.Signal(str)
    icon_chosen = QtCore.Signal(object)

    def __init__(self, parent, name: str, icon: str, focus_name: bool = False):
        super().__init__(parent, translate("Group"))
        colors = palette.current()
        self._focus_name = focus_name
        form = QtWidgets.QFormLayout()
        self.name = QtWidgets.QLineEdit(name, self)
        self.name.textEdited.connect(lambda text: text.strip() and self.renamed.emit(text.strip()))
        self.name.returnPressed.connect(self.close)
        form.addRow(translate("Name:"), self.name)
        icon_row = QtWidgets.QHBoxLayout()
        icon_row.setSpacing(4)
        group = QtWidgets.QButtonGroup(self)
        entries = [("", translate("Auto"), translate("Icon of the first command"), None)]
        entries += [(n, "", translate(ICON_NAMES.get(n, n)), icons.node_icon(n, colors.text)) for n in icons.NODE_ICONS]
        for value, text, tooltip, qicon in entries:
            button = _icon_button(text, tooltip, self)
            if qicon is not None:
                button.setIcon(qicon)
            button.setChecked(value == icon)
            button.clicked.connect(lambda _checked=False, v=value: self.icon_chosen.emit(v))
            group.addButton(button)
            icon_row.addWidget(button)
        svg = _icon_button(translate("SVG…"), translate("Choose an SVG file"), self)
        svg.setChecked(bool(icon) and icon not in icons.NODE_ICONS)
        svg.clicked.connect(self._svg)
        group.addButton(svg)
        icon_row.addWidget(svg)
        form.addRow(translate("Icon:"), icon_row)
        self.layout_.addLayout(form)

    def _show(self) -> None:
        super()._show()
        if self._focus_name:
            self.name.setFocus()
            self.name.selectAll()

    def _svg(self) -> None:
        self.close()  # a file dialog cannot open above a popup
        self.icon_chosen.emit(None)


class WhenPopover(_Popover):
    """Edits the conditions of ring in place; emits changed() after each edit."""

    changed = QtCore.Signal()

    def __init__(self, parent, ring: model.RingContext):
        super().__init__(parent, translate("When does this ring appear?"))
        self._ring = ring
        self.setFixedWidth(360)
        form = QtWidgets.QFormLayout()
        form.addRow(translate("Workbench:"), QtWidgets.QLabel(
            ", ".join(rc.workbench_title(w) for w in ring.workbenches) or translate("Every workbench"), self))
        self.edit_mode = QtWidgets.QComboBox(self)
        self.edit_mode.addItem(translate("Not editing"), "")
        self.edit_mode.addItem(translate("Editing a sketch"), rc.SKETCH)
        for edit_type in ring.edit_types:
            if edit_type != rc.SKETCH:
                self.edit_mode.addItem(translate("Editing: %s") % edit_type, edit_type)
        self.edit_mode.setCurrentIndex(max(0, self.edit_mode.findData(ring.edit_types[0] if ring.edit_types else "")))
        form.addRow(translate("Edit mode:"), self.edit_mode)
        self.selection = QtWidgets.QComboBox(self)
        for key in (None,) + SELECTION_KINDS:
            self.selection.addItem(translate(rc.SELECTION_LABELS[key]), key)
        self.selection.setCurrentIndex(max(0, self.selection.findData(ring.selection)))
        form.addRow(translate("Selection:"), self.selection)
        types_row = QtWidgets.QHBoxLayout()
        self.types = QtWidgets.QLineEdit(", ".join(ring.object_types), self)
        self.types.setPlaceholderText(translate("Any type"))
        self.types.setToolTip(translate("FreeCAD type names, separated by commas; subtypes count as well"))
        types_row.addWidget(self.types, 1)
        take = QtWidgets.QPushButton(translate("From selection"), self)
        take.setToolTip(translate("Take the types of the objects selected in FreeCAD"))
        take.clicked.connect(self._types_from_selection)
        types_row.addWidget(take)
        form.addRow(translate("Object type:"), types_row)
        count_row = QtWidgets.QHBoxLayout()
        self.min_count = _count_box(self, ring.min_count)
        self.max_count = _count_box(self, ring.max_count)
        count_row.addWidget(self.min_count)
        count_row.addWidget(QtWidgets.QLabel("–", self))
        count_row.addWidget(self.max_count)
        form.addRow(translate("Selected:"), count_row)
        self.body = QtWidgets.QComboBox(self)
        for key, label in rc.BODY_LABELS:
            self.body.addItem(translate(label), key)
        self.body.setCurrentIndex(max(0, self.body.findData(ring.active_body)))
        form.addRow(translate("Body active:"), self.body)
        self.layout_.addLayout(form)
        for combo in (self.edit_mode, self.selection, self.body):
            combo.currentIndexChanged.connect(self._apply)
        self.types.editingFinished.connect(self._apply)
        self.min_count.valueChanged.connect(self._apply)
        self.max_count.valueChanged.connect(self._apply)

    def _types_from_selection(self) -> None:
        types = list(dict.fromkeys(o.TypeId for o in context.situation().objects))
        if types:
            self.types.setText(", ".join(types))
            self._apply()

    def _apply(self, *_args) -> None:
        ring = self._ring
        edit_type = self.edit_mode.currentData()
        ring.edit_types = [edit_type] if edit_type else []
        ring.selection = self.selection.currentData()
        ring.object_types = [t.strip() for t in self.types.text().split(",") if t.strip()]
        low, high = self.min_count.value(), self.max_count.value()
        ring.min_count = None if low < 0 else low
        ring.max_count = None if high < 0 else max(high, low)
        ring.active_body = self.body.currentData()
        self.changed.emit()


class NewRingPopover(_Popover):
    """Emits create(workbench or "", conditions dict, with_tools) and closes."""

    create = QtCore.Signal(str, object, bool)

    def __init__(self, parent, workbench: str):
        super().__init__(parent, translate("New ring"))
        self.setFixedWidth(360)
        form = QtWidgets.QFormLayout()
        self.workbench = QtWidgets.QComboBox(self)
        self.workbench.addItem(translate("Every workbench"), "")
        for name in rc.own_workbenches():
            self.workbench.addItem(rc.workbench_title(name), name)
        self.workbench.setCurrentIndex(max(0, self.workbench.findData(workbench)))
        form.addRow(translate("Appears in:"), self.workbench)
        self.when = QtWidgets.QComboBox(self)
        for conditions, label in rc.WHEN_CHOICES:
            self.when.addItem(translate(label), conditions)
        now = context.situation()
        if now.selection != "none":
            current = {"selection": now.selection}
            if now.selection == "object":
                current["object_types"] = list(dict.fromkeys(o.TypeId for o in now.objects))
            text = rc.condition_text(model.RingContext(id="", title="", **current), with_scope=False)
            self.when.addItem(translate("Like the current selection: %s") % text, current)
        form.addRow(translate("When:"), self.when)
        self.content = QtWidgets.QComboBox(self)
        self.content.addItem(translate("Empty"), False)
        self.content.addItem(translate("The tools of the workbench"), True)
        form.addRow(translate("Starts with:"), self.content)
        self.layout_.addLayout(form)
        row = QtWidgets.QHBoxLayout()
        row.addStretch(1)
        create = QtWidgets.QPushButton(translate("Create"), self)
        create.setDefault(True)
        create.clicked.connect(self._create)
        row.addWidget(create)
        self.layout_.addLayout(row)
        self.workbench.currentIndexChanged.connect(self._update)
        self._update()

    def _update(self, *_args) -> None:
        # The tools of "every workbench" do not exist.
        has_tools = bool(self.workbench.currentData())
        self.content.model().item(1).setEnabled(has_tools)
        if not has_tools:
            self.content.setCurrentIndex(0)

    def _create(self) -> None:
        self.close()
        self.create.emit(self.workbench.currentData(), dict(self.when.currentData()), self.content.currentData())


def _screen_area(pos: QtCore.QPoint) -> QtCore.QRect:
    screen = QtGui.QGuiApplication.screenAt(pos) or QtGui.QGuiApplication.primaryScreen()
    return screen.availableGeometry()


def _icon_button(text: str, tooltip: str, parent) -> QtWidgets.QToolButton:
    button = QtWidgets.QToolButton(parent)
    button.setText(text)
    button.setToolTip(tooltip)
    button.setCheckable(True)
    button.setIconSize(QtCore.QSize(18, 18))
    button.setMinimumSize(30, 30)
    return button


def _count_box(parent, value) -> QtWidgets.QSpinBox:
    box = QtWidgets.QSpinBox(parent)
    box.setRange(-1, 99)
    box.setSpecialValueText(translate("any"))
    box.setValue(-1 if value is None else value)
    return box

# SPDX-License-Identifier: MIT
"""Panels of the ring editor. Each opens next to the object or button it belongs
to, and only through a button: "+" (add) or "✎" (edit). They change the layout
directly; the editor's undo takes changes back.

- CommandPopover: which command goes on a place (search, grouped like toolbars);
  on a free place of the ring it also offers a new group.
- GroupPopover: name and icon of a group.
- SpecialCasePopover: the extra conditions of a new special case.
"""

from PySide import QtCore, QtGui, QtWidgets

from ..core import commands, context, icons, palette
from ..core.i18n import QT_TRANSLATE_NOOP, translate
from . import ring_conditions as rc

ROLE = QtCore.Qt.ItemDataRole.UserRole
OTHER = "\0other"  # type entry that shows the free type field
GAP = 14  # between the object and the panel
ICON_NAMES = {
    "star": QT_TRANSLATE_NOOP("NyroUI", "Star"),
    "heart": QT_TRANSLATE_NOOP("NyroUI", "Heart"),
    "bolt": QT_TRANSLATE_NOOP("NyroUI", "Bolt"),
    "bookmark": QT_TRANSLATE_NOOP("NyroUI", "Bookmark"),
    "wrench": QT_TRANSLATE_NOOP("NyroUI", "Wrench"),
    "flag": QT_TRANSLATE_NOOP("NyroUI", "Flag"),
    "more": QT_TRANSLATE_NOOP("NyroUI", "More"),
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


class SpecialCasePopover(_Popover):
    """Conditions a special case adds to its situation; emits create(conditions dict, copy) and closes.

    Only what the tree position does not say already: which object type, how
    many, and (in Part Design) an active body."""

    create = QtCore.Signal(object, bool)
    TYPES = (
        ("", QT_TRANSLATE_NOOP("NyroUI", "Any type")),
        (rc.SKETCH, QT_TRANSLATE_NOOP("NyroUI", "Sketch")),
        ("PartDesign::Body", QT_TRANSLATE_NOOP("NyroUI", "Body")),
        ("PartDesign::Feature", QT_TRANSLATE_NOOP("NyroUI", "Feature")),
        ("Part::Part2DObject", QT_TRANSLATE_NOOP("NyroUI", "2D profile")),
        (OTHER, QT_TRANSLATE_NOOP("NyroUI", "Other type\u2026")),
    )
    COUNTS = (
        ((None, None), QT_TRANSLATE_NOOP("NyroUI", "Any number")),
        ((None, 1), QT_TRANSLATE_NOOP("NyroUI", "Exactly one")),
        ((2, None), QT_TRANSLATE_NOOP("NyroUI", "Two or more")),
    )

    def __init__(self, parent, key: str, situation_label: str, body: bool):
        super().__init__(parent, translate("Special case of “%s”") % situation_label)
        self._key = key
        self.setFixedWidth(380)
        form = QtWidgets.QFormLayout()
        self.type = QtWidgets.QComboBox(self)
        for type_id, label in self.TYPES:
            self.type.addItem(translate(label), type_id)
        self.other = QtWidgets.QLineEdit(self)
        self.other.setPlaceholderText(translate("FreeCAD type, e.g. Part::Feature"))
        take = QtWidgets.QPushButton(translate("From selection"), self)
        take.setToolTip(translate("Take the type of the object selected in FreeCAD"))
        take.setAutoDefault(False)
        take.clicked.connect(self._from_selection)
        self.other_row = QtWidgets.QWidget(self)
        other = QtWidgets.QHBoxLayout(self.other_row)
        other.setContentsMargins(0, 0, 0, 0)
        other.addWidget(self.other, 1)
        other.addWidget(take)
        self.count = QtWidgets.QComboBox(self)
        for value, label in self.COUNTS:
            self.count.addItem(translate(label), value)
        self.body = QtWidgets.QCheckBox(translate("Only while a body is active"), self)
        self.content = QtWidgets.QComboBox(self)
        self.content.addItem(translate("A copy of the ring of this situation"), True)
        self.content.addItem(translate("Empty"), False)
        if key in ("object", "any"):
            form.addRow(translate("Object type:"), self.type)
            form.addRow("", self.other_row)
        if key != "none":
            form.addRow(translate("How many:"), self.count)
        if body:
            form.addRow("", self.body)
        form.addRow(translate("Starts with:"), self.content)
        self.layout_.addLayout(form)
        row = QtWidgets.QHBoxLayout()
        self.problem = QtWidgets.QLabel(self)
        self.problem.setStyleSheet("color: %s" % palette.current().muted_text.name())
        row.addWidget(self.problem, 1)
        self.create_button = QtWidgets.QPushButton(translate("Create"), self)
        self.create_button.setDefault(True)
        self.create_button.clicked.connect(self._create)
        row.addWidget(self.create_button)
        self.layout_.addLayout(row)
        for signal in (self.type.currentIndexChanged, self.count.currentIndexChanged,
                       self.body.toggled, self.other.textChanged):
            signal.connect(self._update)
        self._update()

    def conditions(self) -> dict:
        found = {"selection": self._key} if self._key not in ("any",) else {"min_count": 1}
        type_id = self.type.currentData()
        if type_id == OTHER:
            type_id = self.other.text().strip()
        if type_id and self._key in ("object", "any"):
            found["object_types"] = [type_id]
        low, high = self.count.currentData() if self._key != "none" else (None, None)
        if low is not None:
            found["min_count"] = low
        if high is not None:
            found["max_count"] = high
        if self.body.isChecked():
            found["active_body"] = True
        return found

    def _from_selection(self) -> None:
        types = list(dict.fromkeys(o.TypeId for o in context.situation().objects))
        if types:
            self.other.setText(types[0])

    def _update(self, *_args) -> None:
        self.other_row.setVisible(self.type.currentData() == OTHER)
        plain = {"selection": self._key} if self._key != "any" else {"min_count": 1}
        empty = self.conditions() == plain
        self.problem.setText(translate("Choose at least one condition.") if empty else "")
        self.create_button.setEnabled(not empty)
        self.adjustSize()

    def _create(self) -> None:
        self.close()
        self.create.emit(self.conditions(), self.content.currentData())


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

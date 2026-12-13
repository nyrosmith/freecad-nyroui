# SPDX-License-Identifier: MIT
"""The parameter page of the card: all named parameters of the active
document (variable sets, aliased spreadsheet cells, named sketch dimensions),
editable in place; reference dimensions are shown read only.

Enter applies a value and recomputes (one undo step); "=..." makes it an
expression; Up/Down change a number by one (Shift: ten). The tooltip of a
parameter lists where it is used; unused ones are dimmed. "+ Parameter" adds
a variable to the document's variable set (created on first use).
Follows the document through a document observer, no polling.
"""

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtCore, QtGui, QtWidgets

from ..core import mainwindow, palette, parameters
from ..core.i18n import translate

FONT_SCALE = 0.92  # as the model tree and the card
FILTER_FROM = 10  # parameters from which the filter field is shown
REFRESH_MS = 60
EXPRESSION_MARK = "ƒ "
ROLE = QtCore.Qt.ItemDataRole.UserRole


class _Observer:
    """Any change that can alter the list or a value."""

    def __init__(self, on_change):
        self._on_change = on_change

    def _changed(self, *_args):
        self._on_change()

    slotCreatedObject = slotDeletedObject = _changed  # noqa: N815 - FreeCAD API
    slotRecomputedDocument = slotUndoDocument = slotRedoDocument = _changed  # noqa: N815
    slotActivateDocument = slotDeletedDocument = _changed  # noqa: N815

    def slotChangedObject(self, obj, prop):  # noqa: N802 - FreeCAD API
        if (prop in ("Label", "ExpressionEngine") or obj.TypeId in (parameters.VARSET, parameters.SHEET)
                or (prop == "Constraints" and obj.TypeId == parameters.SKETCH)):
            self._on_change()

    def slotAppendDynamicProperty(self, _obj, _prop):  # noqa: N802 - FreeCAD API
        self._on_change()

    def slotRemoveDynamicProperty(self, _obj, _prop):  # noqa: N802 - FreeCAD API
        self._on_change()


class _ValueEditor(QtWidgets.QLineEdit):
    """Line editor of a value: Up/Down step numbers and apply at once."""

    def __init__(self, parent, param, on_error):
        super().__init__(parent)
        self._param = param
        self._on_error = on_error
        self.setText(param.edit_text())
        self.selectAll()

    def keyPressEvent(self, event) -> None:  # noqa: N802 - Qt API
        key = event.key()
        if key in (QtCore.Qt.Key.Key_Up, QtCore.Qt.Key.Key_Down) and not self.text().startswith("="):
            large = bool(event.modifiers() & QtCore.Qt.KeyboardModifier.ShiftModifier)
            direction = 1 if key == QtCore.Qt.Key.Key_Up else -1
            try:
                # Apply what was typed first, then step from there.
                if self.text().strip() != self._param.value_text():
                    parameters.set_text(self._param, self.text())
                parameters.step(self._param, direction, large)
                self.setText(self._param.value_text())
                self.selectAll()
            except ValueError as exc:
                self._on_error(str(exc))
            return
        super().keyPressEvent(event)


class _Delegate(QtWidgets.QStyledItemDelegate):
    def __init__(self, view):
        super().__init__(view.tree)
        self._view = view

    def createEditor(self, parent, _option, index):  # noqa: N802 - Qt API
        param = self._view.param_at(index)
        if param is None or index.column() != 1 or not param.editable:
            return None
        return _ValueEditor(parent, param, self._view.show_error)

    def setEditorData(self, _editor, _index) -> None:  # noqa: N802 - Qt API
        pass  # the editor starts with the parameter's own text

    def setModelData(self, editor, _model, index) -> None:  # noqa: N802 - Qt API
        param = self._view.param_at(index)
        if param is None:
            return
        text = editor.text()
        if text.strip() == param.edit_text():
            return
        try:
            parameters.set_text(param, text)
            self._view.show_error("")
        except ValueError as exc:
            self._view.show_error("%s: %s" % (param.name, exc))
        self._view.schedule_refresh()


class _AddDialog(QtWidgets.QDialog):
    def __init__(self, parent):
        super().__init__(parent)
        self.setWindowTitle(translate("Add parameter"))
        form = QtWidgets.QFormLayout(self)
        self.name = QtWidgets.QLineEdit(self)
        self.name.setPlaceholderText(translate("e.g. Wall"))
        form.addRow(translate("Name:"), self.name)
        self.kind = QtWidgets.QComboBox(self)
        for type_id, label, default in parameters.TYPES:
            self.kind.addItem(translate(label), (type_id, default))
        form.addRow(translate("Type:"), self.kind)
        self.value = QtWidgets.QLineEdit(self)
        form.addRow(translate("Value:"), self.value)
        self.error = QtWidgets.QLabel(self)
        self.error.setWordWrap(True)
        self.error.hide()
        form.addRow(self.error)
        buttons = QtWidgets.QDialogButtonBox(
            QtWidgets.QDialogButtonBox.StandardButton.Ok | QtWidgets.QDialogButtonBox.StandardButton.Cancel, self
        )
        buttons.accepted.connect(self._accept)
        buttons.rejected.connect(self.reject)
        form.addRow(buttons)
        self.kind.currentIndexChanged.connect(self._default_value)
        self._default_value()
        self.error.setStyleSheet("color: %s;" % _error_color().name())

    def _default_value(self) -> None:
        self.value.setText(self.kind.currentData()[1])

    def _accept(self) -> None:
        try:
            parameters.add(App.ActiveDocument, self.name.text(), self.kind.currentData()[0], self.value.text())
        except ValueError as exc:
            self.error.setText(str(exc))
            self.error.show()
            return
        self.accept()


def _error_color() -> QtGui.QColor:
    return QtGui.QColor("#e5484d") if palette.current().is_dark else QtGui.QColor("#d93036")


class ParameterView(QtWidgets.QWidget):
    """Page of the card. Created hidden; start() when shown, stop() when hidden
    or removed, so nothing observes the document while it is not visible."""

    def __init__(self, parent):
        super().__init__(parent)
        self.setObjectName("NyroUIParameterView")
        self._params = {}  # Parameter.key -> Parameter
        self._observer = None
        self._view_connection = None
        self._timer = QtCore.QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.setInterval(REFRESH_MS)
        self._timer.timeout.connect(self.refresh)

        layout = QtWidgets.QVBoxLayout(self)
        layout.setContentsMargins(6, 4, 6, 6)
        layout.setSpacing(4)
        top = QtWidgets.QHBoxLayout()
        top.setSpacing(4)
        self.filter = QtWidgets.QLineEdit(self)
        self.filter.setPlaceholderText(translate("Filter"))
        self.filter.setClearButtonEnabled(True)
        self.filter.textChanged.connect(self._apply_filter)
        top.addWidget(self.filter, 1)
        top.addStretch(0)
        self.add_button = QtWidgets.QToolButton(self)
        self.add_button.setObjectName("NyroUIParameterAdd")
        self.add_button.setText(translate("+ Parameter"))
        self.add_button.setToolTip(translate("Adds a named value that any field can use with =Name"))
        self.add_button.clicked.connect(self._add)
        top.addWidget(self.add_button)
        layout.addLayout(top)

        self.tree = QtWidgets.QTreeWidget(self)
        self.tree.setObjectName("NyroUIParameterTree")
        self.tree.setColumnCount(2)
        self.tree.setHeaderHidden(True)
        self.tree.setRootIsDecorated(False)
        self.tree.setIndentation(0)
        self.tree.setUniformRowHeights(True)
        self.tree.setEditTriggers(
            QtWidgets.QAbstractItemView.EditTrigger.DoubleClicked
            | QtWidgets.QAbstractItemView.EditTrigger.SelectedClicked
            | QtWidgets.QAbstractItemView.EditTrigger.EditKeyPressed
        )
        self.tree.setItemDelegate(_Delegate(self))
        self.tree.header().setStretchLastSection(True)
        self.tree.header().setSectionResizeMode(0, QtWidgets.QHeaderView.ResizeMode.ResizeToContents)
        self.tree.setContextMenuPolicy(QtCore.Qt.ContextMenuPolicy.CustomContextMenu)
        self.tree.customContextMenuRequested.connect(self._context_menu)
        self.tree.itemClicked.connect(self._clicked)
        layout.addWidget(self.tree, 1)

        self.empty = QtWidgets.QLabel(self)
        self.empty.setWordWrap(True)
        self.empty.setAlignment(QtCore.Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(self.empty, 1)

        self.status = QtWidgets.QLabel(self)
        self.status.setWordWrap(True)
        layout.addWidget(self.status)
        for widget in (self.filter, self.add_button, self.tree, self.empty, self.status):
            font = QtGui.QFont(widget.font())
            font.setPointSizeF(font.pointSizeF() * FONT_SCALE)
            widget.setFont(font)
        self._error = ""
        self.restyle()

    # Lifecycle ---------------------------------------------------------------------------

    def start(self) -> None:
        if self._observer is None:
            self._observer = _Observer(self.schedule_refresh)
            App.addDocumentObserver(self._observer)
            self._view_connection = mainwindow.connect_view_activated(lambda *_a: self.schedule_refresh())
        self.refresh()

    def stop(self) -> None:
        self._timer.stop()
        if self._observer is not None:
            App.removeDocumentObserver(self._observer)
            self._observer = None
        mainwindow.disconnect(self._view_connection)
        self._view_connection = None

    def schedule_refresh(self) -> None:
        self._timer.start()

    # Content -----------------------------------------------------------------------------

    def refresh(self) -> None:
        if self.tree.state() == QtWidgets.QAbstractItemView.State.EditingState:
            self._timer.start()  # after the edit
            return
        doc = App.ActiveDocument
        found = parameters.sources(doc)
        total = sum(len(params) for _source, params in found)
        current = self._current_key()
        scroll = self.tree.verticalScrollBar().value()
        self.tree.clear()
        self._params = {}
        colors = palette.current()
        muted = QtGui.QBrush(colors.muted_text)
        for source, params in found:
            if not params:
                continue
            heading = QtWidgets.QTreeWidgetItem([source.Label, ""])
            heading.setFlags(QtCore.Qt.ItemFlag.ItemIsEnabled)
            font = QtGui.QFont(self.tree.font())
            font.setBold(True)
            heading.setFont(0, font)
            heading.setForeground(0, muted)
            self.tree.addTopLevelItem(heading)
            heading.setFirstColumnSpanned(True)
            for param in params:
                item = self._item(param, muted)
                heading.addChild(item)
                if param.key == current:
                    self.tree.setCurrentItem(item)
            heading.setExpanded(True)
        self.tree.verticalScrollBar().setValue(scroll)
        self.filter.setVisible(total >= FILTER_FROM)
        has_doc = doc is not None
        self.add_button.setEnabled(has_doc)
        self.tree.setVisible(total > 0)
        self.empty.setVisible(total == 0)
        self.empty.setText(
            translate("No parameters yet.\n\nAdd one with “+ Parameter” and use it in any field "
                      "with =Name, e.g. =Wall * 2.") if has_doc else translate("No document open.")
        )
        self._apply_filter()
        self._show_status()

    def _item(self, param, muted) -> QtWidgets.QTreeWidgetItem:
        try:
            value = param.value_text()
        except Exception:
            value = "?"
        expression = param.expression()
        item = QtWidgets.QTreeWidgetItem([param.name, (EXPRESSION_MARK + value) if expression else value])
        flags = QtCore.Qt.ItemFlag.ItemIsEnabled | QtCore.Qt.ItemFlag.ItemIsSelectable
        if param.editable:
            flags |= QtCore.Qt.ItemFlag.ItemIsEditable
        else:
            item.setForeground(1, muted)  # a reference dimension: shown, not edited
        item.setFlags(flags)
        used = parameters.users(param)
        lines = [param.name]
        if param.description():
            lines.append(param.description())
        if expression:
            lines.append("= " + expression)
        lines.append(translate("Used by: %s") % ", ".join(used) if used else translate("Not used yet"))
        for column in (0, 1):
            item.setToolTip(column, "\n".join(lines))
        if not used:
            item.setForeground(0, muted)
        self._params[param.key] = param
        item.setData(0, ROLE, param.key)
        return item

    def param_at(self, index):
        item = self.tree.itemFromIndex(index)
        return self._param_of(item)

    def _param_of(self, item):
        return self._params.get(item.data(0, ROLE)) if item is not None else None

    def _current_key(self):
        item = self.tree.currentItem()
        return item.data(0, ROLE) if item is not None else None

    def _apply_filter(self) -> None:
        text = self.filter.text().strip().lower() if self.filter.isVisible() else ""
        for i in range(self.tree.topLevelItemCount()):
            heading = self.tree.topLevelItem(i)
            shown = 0
            for j in range(heading.childCount()):
                child = heading.child(j)
                hidden = bool(text) and text not in child.text(0).lower()
                child.setHidden(hidden)
                shown += not hidden
            heading.setHidden(shown == 0)

    # Interaction -------------------------------------------------------------------------

    def _clicked(self, item, column) -> None:
        param = self._param_of(item)
        if column == 1 and param is not None and param.editable:
            self.tree.editItem(item, 1)

    def show_error(self, text: str) -> None:
        self._error = text
        self._show_status()

    def _show_status(self) -> None:
        colors = palette.current()
        if self._error:
            self.status.setText(self._error)
            self.status.setStyleSheet("color: %s;" % _error_color().name())
        else:
            self.status.setText(translate("Enter applies, Up/Down change by 1 (Shift: 10), =… makes an expression"))
            self.status.setStyleSheet("color: %s;" % colors.muted_text.name())
        self.status.setVisible(self.tree.isVisible() or bool(self._error))

    def _add(self) -> None:
        if App.ActiveDocument is None:
            return
        _AddDialog(mainwindow.main_window()).exec()
        self.refresh()

    def _context_menu(self, pos) -> None:
        item = self.tree.itemAt(pos)
        param = self._param_of(item)
        if param is None:
            return
        menu = QtWidgets.QMenu(self.tree)
        used = parameters.users(param)
        show = menu.addAction(translate("Select users"))
        show.setEnabled(bool(used))
        show.triggered.connect(lambda: _select_users(param.source.Document, used))
        copy = menu.addAction(translate("Copy reference"))
        copy.setToolTip(translate("For a field: =%s") % _reference(param))
        copy.triggered.connect(lambda: QtWidgets.QApplication.clipboard().setText(_reference(param)))
        if param.removable:
            menu.addSeparator()
            remove = menu.addAction(translate("Remove"))
            remove.setEnabled(not used)
            remove.triggered.connect(lambda: (parameters.remove(param), self.refresh()))
        menu.exec(self.tree.viewport().mapToGlobal(pos))

    # Look --------------------------------------------------------------------------------

    def restyle(self) -> None:
        colors = palette.current()
        surface = palette.elevated(colors)
        accent = palette.strong_accent(colors)
        self.setStyleSheet(
            "#NyroUIParameterView { background: transparent; }"
            " #NyroUIParameterTree { background: transparent; border: none; }"
            " #NyroUIParameterTree::item { padding: 3px 2px; }"
            " #NyroUIParameterTree::item:hover { background: %(hover)s; }"
            " #NyroUIParameterTree::item:selected { background: %(selected)s; color: %(text)s; }"
            " #NyroUIParameterTree QLineEdit { border: 1px solid %(accent)s; border-radius: 3px; padding: 0 3px;"
            " margin: 0; background: %(surface)s; color: %(text)s; }"
            " #NyroUIParameterAdd { border: none; border-radius: 4px; padding: 3px 8px; color: #ffffff;"
            " background: %(accent)s; font-weight: 600; }"
            " #NyroUIParameterAdd:hover { background: %(accent_hover)s; }"
            " #NyroUIParameterAdd:disabled { background: %(button)s; color: %(muted)s; }"
            % {
                "hover": palette.mix(surface, colors.text, 0.07).name(),
                "selected": palette.mix(surface, accent, 0.25).name(),
                "text": colors.text.name(),
                "accent": accent.name(),
                "accent_hover": accent.lighter(115).name(),
                "button": palette.mix(surface, colors.text, 0.07).name(),
                "muted": colors.muted_text.name(),
                "surface": surface.name(),
            }
        )
        self.empty.setStyleSheet("color: %s;" % colors.muted_text.name())
        self._show_status()


def _reference(param) -> str:
    label = param.source.Label
    source = label if parameters.NAME.match(label) else "<<%s>>" % label
    return "%s.%s" % (source, param.path)


def _select_users(doc, used: list) -> None:
    Gui.Selection.clearSelection()
    labels = {entry.split(".", 1)[0] for entry in used}
    for obj in doc.Objects:
        if obj.Label in labels:
            Gui.Selection.addSelection(doc.Name, obj.Name)

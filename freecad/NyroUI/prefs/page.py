# SPDX-License-Identifier: MIT
"""Nyro UI page in FreeCAD's preferences dialog."""

import FreeCADGui as Gui
from PySide import QtCore, QtGui, QtWidgets

from .. import command_ids as ids, mode
from ..components.ribbon import component as ribbon_component
from ..components.ringmenu import component as ringmenu_component
from ..core import commands, settings
from ..core.i18n import QT_TRANSLATE_NOOP, translate

SIZE_LABELS = (
    ("large", QT_TRANSLATE_NOOP("NyroUI", "Large")),
    ("medium", QT_TRANSLATE_NOOP("NyroUI", "Medium")),
    ("small", QT_TRANSLATE_NOOP("NyroUI", "Small")),
)


THEME_LABELS = (
    ("auto", QT_TRANSLATE_NOOP("NyroUI", "Automatic (follows FreeCAD theme)")),
    ("dark", QT_TRANSLATE_NOOP("NyroUI", "Dark")),
    ("light", QT_TRANSLATE_NOOP("NyroUI", "Light")),
    ("off", QT_TRANSLATE_NOOP("NyroUI", "Off (keep FreeCAD theme)")),
)

RING_MOUSE_LABELS = (
    ("none", QT_TRANSLATE_NOOP("NyroUI", "None")),
    ("back", QT_TRANSLATE_NOOP("NyroUI", "Side button (back)")),
    ("forward", QT_TRANSLATE_NOOP("NyroUI", "Side button (forward)")),
)


class ShortcutField:
    """Key sequence editor for one Nyro UI command with conflict check.

    The shortcut itself is stored by FreeCAD like any command shortcut.
    """

    def __init__(self, command_id: str, parent):
        self.command_id = command_id
        self.edit = QtWidgets.QKeySequenceEdit(parent)
        self.edit.setMaximumSequenceLength(1)
        self.default = QtWidgets.QPushButton(translate("Default"), parent)
        self.default.clicked.connect(
            lambda: self.edit.setKeySequence(QtGui.QKeySequence(ids.DEFAULT_SHORTCUTS[command_id]))
        )
        self.hint = QtWidgets.QLabel(parent)
        self.hint.setWordWrap(True)
        self.edit.keySequenceChanged.connect(self.check)

    def add_to(self, form: QtWidgets.QFormLayout, label: str) -> None:
        row = QtWidgets.QHBoxLayout()
        row.addWidget(self.edit, 1)
        row.addWidget(self.default)
        column = QtWidgets.QVBoxLayout()
        column.addLayout(row)
        column.addWidget(self.hint)
        self.hint.hide()
        form.addRow(label, column)

    def text(self) -> str:
        return self.edit.keySequence().toString(QtGui.QKeySequence.SequenceFormat.PortableText)

    def check(self) -> bool:
        conflicts = commands.shortcut_conflicts(self.text(), ignore=self.command_id)
        self.hint.setText(
            translate("Already used by: %s. The shortcut will not be changed.") % ", ".join(conflicts)
            if conflicts else ""
        )
        self.hint.setVisible(bool(conflicts))
        return not conflicts

    def load(self) -> None:
        command = Gui.Command.get(self.command_id)
        self.edit.setKeySequence(QtGui.QKeySequence(command.getShortcut() if command else ""))
        self.check()

    def save(self) -> None:
        command = Gui.Command.get(self.command_id)
        if command is not None and self.check() and self.text() != command.getShortcut():
            command.setShortcut(self.text())


class NyroUIPreferencesPage:
    """FreeCAD calls loadSettings()/saveSettings() and shows self.form."""

    def __init__(self, parent=None):
        self.form = QtWidgets.QWidget(parent)
        self.form.setWindowTitle(translate("Nyro UI"))
        layout = QtWidgets.QVBoxLayout(self.form)
        self._forms = []

        form = self._group(layout, translate("General"))
        self.enabled = QtWidgets.QCheckBox(translate("Use Nyro UI"), self.form)
        form.addRow("", self.enabled)
        self.toggle_shortcut = ShortcutField(ids.TOGGLE, self.form)
        self.toggle_shortcut.add_to(form, translate("Switch interfaces:"))
        self.search_shortcut = ShortcutField(ids.SEARCH, self.form)
        self.search_shortcut.add_to(form, translate("Search command:"))

        form = self._group(layout, translate("Appearance"))
        self.theme = self._combo(THEME_LABELS)
        form.addRow(translate("Theme:"), self.theme)

        form = self._group(layout, translate("Ribbon"))
        self.size = self._combo(SIZE_LABELS)
        form.addRow(translate("Default button size:"), self.size)
        self.labels = QtWidgets.QCheckBox(translate("Show button labels"), self.form)
        form.addRow("", self.labels)
        self.unpinned = QtWidgets.QCheckBox(
            translate("Also show unpinned commands when there is room"), self.form
        )
        form.addRow("", self.unpinned)
        self.auto_hide = QtWidgets.QCheckBox(translate("Auto-hide ribbon (show only the tab row)"), self.form)
        form.addRow("", self.auto_hide)
        form.addRow(translate("Layout:"), self._buttons((
            (QT_TRANSLATE_NOOP("NyroUI", "Edit layout..."), self._edit_layout),
            (QT_TRANSLATE_NOOP("NyroUI", "Import..."), self._import_layout),
            (QT_TRANSLATE_NOOP("NyroUI", "Export..."), self._export_layout),
            (QT_TRANSLATE_NOOP("NyroUI", "Reset to default"), self._reset_layout),
        )))

        form = self._group(layout, translate("Ring menu"))
        self.ring_shortcut = ShortcutField(ids.RING_MENU, self.form)
        self.ring_shortcut.add_to(form, translate("Shortcut:"))
        self.ring_mouse = self._combo(RING_MOUSE_LABELS)
        form.addRow(translate("Mouse button:"), self.ring_mouse)
        form.addRow(translate("Menus:"), self._buttons((
            (QT_TRANSLATE_NOOP("NyroUI", "Edit ring menus..."), self._edit_ring),
            (QT_TRANSLATE_NOOP("NyroUI", "Reset ring menus"), self._reset_ring),
        )))

        form = self._group(layout, translate("Panels"))
        self.overlay = QtWidgets.QCheckBox(
            translate("Show model tree, properties and tasks as overlay panels over the 3D view"), self.form
        )
        form.addRow("", self.overlay)
        self.timeline = QtWidgets.QCheckBox(
            translate("Show the feature timeline of the active PartDesign body below the 3D view"), self.form
        )
        form.addRow("", self.timeline)

        layout.addSpacing(12)
        form = self._group(layout, translate("Recovery"))
        explanation = QtWidgets.QLabel(
            translate("If the interface is in an unusable state: turns Nyro UI off and shows "
                      "the menu bar and all standard toolbars again."), self.form
        )
        explanation.setWordWrap(True)
        form.addRow("", explanation)
        form.addRow("", self._buttons(((QT_TRANSLATE_NOOP("NyroUI", "Restore original interface"),
                                        self._restore_original),)))
        layout.addStretch(1)
        self._align_label_columns()

    def _group(self, layout, title: str) -> QtWidgets.QFormLayout:
        box = QtWidgets.QGroupBox(title, self.form)
        form = QtWidgets.QFormLayout(box)
        form.setFieldGrowthPolicy(QtWidgets.QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow)
        form.setLabelAlignment(QtCore.Qt.AlignmentFlag.AlignLeft | QtCore.Qt.AlignmentFlag.AlignVCenter)
        layout.addWidget(box)
        self._forms.append(form)
        return form

    def _combo(self, entries) -> QtWidgets.QComboBox:
        combo = QtWidgets.QComboBox(self.form)
        for key, label in entries:
            combo.addItem(translate(label), key)
        return combo

    def _buttons(self, entries) -> QtWidgets.QHBoxLayout:
        row = QtWidgets.QHBoxLayout()
        for text, slot in entries:
            button = QtWidgets.QPushButton(translate(text), self.form)
            button.clicked.connect(slot)
            row.addWidget(button)
        row.addStretch(1)
        return row

    def _align_label_columns(self) -> None:
        """Same label column width in all groups, so all fields start at one line."""
        labels = []
        for form in self._forms:
            for row in range(form.rowCount()):
                item = form.itemAt(row, QtWidgets.QFormLayout.ItemRole.LabelRole)
                if item is None:
                    # Rows without a label (check boxes, buttons) get an empty one,
                    # otherwise groups without labels start their fields further left.
                    form.setWidget(row, QtWidgets.QFormLayout.ItemRole.LabelRole, QtWidgets.QLabel(self.form))
                    item = form.itemAt(row, QtWidgets.QFormLayout.ItemRole.LabelRole)
                if item is not None and isinstance(item.widget(), QtWidgets.QLabel):
                    labels.append(item.widget())
        width = max((label.sizeHint().width() for label in labels), default=0)
        for label in labels:
            label.setMinimumWidth(width)

    # FreeCAD preference page API -----------------------------------------------

    def loadSettings(self):  # noqa: N802 - FreeCAD API
        self.enabled.setChecked(mode.instance().is_active)
        self.toggle_shortcut.load()
        self.search_shortcut.load()
        self.ring_shortcut.load()
        self.ring_mouse.setCurrentIndex(max(0, self.ring_mouse.findData(settings.ring_mouse_button())))
        self.theme.setCurrentIndex(max(0, self.theme.findData(settings.theme())))
        self.size.setCurrentIndex(max(0, self.size.findData(settings.button_size())))
        self.labels.setChecked(settings.show_labels())
        self.unpinned.setChecked(settings.show_unpinned())
        self.auto_hide.setChecked(settings.auto_hide())
        self.overlay.setChecked(settings.overlay_enabled())
        self.timeline.setChecked(settings.timeline_enabled())

    def saveSettings(self):  # noqa: N802 - FreeCAD API
        settings.set_theme(self.theme.currentData())
        settings.set_button_size(self.size.currentData())
        settings.set_show_labels(self.labels.isChecked())
        settings.set_show_unpinned(self.unpinned.isChecked())
        settings.set_auto_hide(self.auto_hide.isChecked())
        settings.set_overlay_enabled(self.overlay.isChecked())
        settings.set_timeline_enabled(self.timeline.isChecked())
        settings.set_ring_mouse_button(self.ring_mouse.currentData())
        self.toggle_shortcut.save()
        self.search_shortcut.save()
        self.ring_shortcut.save()
        ui = mode.instance()
        if self.enabled.isChecked() and not ui.is_active:
            ui.activate()
        elif not self.enabled.isChecked() and ui.is_active:
            ui.deactivate()
        else:
            ui.reload()

    # Layout ----------------------------------------------------------------------------

    def _edit_layout(self) -> None:
        from .layout_editor import LayoutEditor

        if LayoutEditor(self.form).exec():
            mode.instance().reload()

    def _import_layout(self) -> None:
        path, _ = QtWidgets.QFileDialog.getOpenFileName(
            self.form, translate("Import ribbon layout"), "", translate("Ribbon layout (*.json)")
        )
        if not path:
            return
        try:
            ribbon_component.store().import_from(path)
        except (OSError, ValueError) as exc:
            QtWidgets.QMessageBox.warning(self.form, translate("Import failed"), str(exc))
            return
        mode.instance().reload()

    def _export_layout(self) -> None:
        path, _ = QtWidgets.QFileDialog.getSaveFileName(
            self.form, translate("Export ribbon layout"), "ribbon.json", translate("Ribbon layout (*.json)")
        )
        if not path:
            return
        store = ribbon_component.store()
        try:
            store.export_to(path, store.load())
        except OSError as exc:
            QtWidgets.QMessageBox.warning(self.form, translate("Export failed"), str(exc))

    def _reset_layout(self) -> None:
        answer = QtWidgets.QMessageBox.question(
            self.form,
            translate("Reset ribbon layout"),
            translate("Discard all ribbon layout changes and use the default layout?"),
        )
        if answer == QtWidgets.QMessageBox.StandardButton.Yes:
            ribbon_component.store().reset()
            mode.instance().reload()

    def _edit_ring(self) -> None:
        from .ring_editor import RingEditor

        if RingEditor(self.form).exec():
            mode.instance().reload()

    def _reset_ring(self) -> None:
        answer = QtWidgets.QMessageBox.question(
            self.form,
            translate("Reset ring menus"),
            translate("Discard all ring menu changes and use the default ring menus?"),
        )
        if answer == QtWidgets.QMessageBox.StandardButton.Yes:
            ringmenu_component.store().reset()
            mode.instance().reload()

    def _restore_original(self) -> None:
        mode.instance().restore_original()
        self.enabled.setChecked(False)

# SPDX-License-Identifier: MIT
"""Nyro UI pages in FreeCAD's preferences dialog (group "Nyro UI").

Four pages: General (on/off, appearance, all shortcuts, profile, recovery), Ribbon
(display and layout), Ring menu and Slicer. FreeCAD calls saveSettings() of every
page it created; the changes are applied once afterwards (_apply_later).
"""

import os
import sys
import weakref

import FreeCADGui as Gui
from PySide import QtCore, QtGui, QtWidgets

from .. import command_ids as ids, mode
from ..components.ribbon import component as ribbon_component
from ..components.ringmenu import component as ringmenu_component
from ..core import commands, settings
from ..core.i18n import QT_TRANSLATE_NOOP, translate
from . import profile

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
        self.edit.setKeySequence(QtGui.QKeySequence(commands.shortcut(self.command_id)))
        self.check()

    def save(self) -> None:
        if self.check():
            commands.set_shortcut(self.command_id, self.text())


# Applying changes ---------------------------------------------------------------

_pending = {"scheduled": False, "enabled": None}


def _apply_later(enabled=None) -> None:
    """Applies the saved settings once, after all pages have saved theirs.
    enabled: True/False from the General page, None to keep the current mode."""
    if enabled is not None:
        _pending["enabled"] = enabled
    if not _pending["scheduled"]:
        _pending["scheduled"] = True
        QtCore.QTimer.singleShot(0, _apply)


def _apply() -> None:
    enabled = _pending["enabled"]
    _pending.update(scheduled=False, enabled=None)
    ui = mode.instance()
    if enabled is True and not ui.is_active:
        ui.activate()
    elif enabled is False and ui.is_active:
        ui.deactivate()
    else:
        ui.reload()


def _copy_diagnostics() -> None:
    from .. import diagnostics

    diagnostics.copy_to_clipboard()


def _shortcut_text(command_id: str) -> str:
    text = commands.shortcut(command_id)
    native = QtGui.QKeySequence(text).toString(QtGui.QKeySequence.SequenceFormat.NativeText)
    return native or translate("none")


# Pages ------------------------------------------------------------------------------

# Pages that are open in the preferences dialog: after a profile import or a
# reset they show the new values, otherwise OK would save the old ones again.
_open_pages = weakref.WeakSet()


def _reload_open_pages() -> None:
    for page in list(_open_pages):
        try:
            page.loadSettings()
        except RuntimeError:
            pass  # dialog already closed


class _HeightForWidth(QtCore.QObject):
    """Keeps a page at least as tall as its layout needs at its width.

    FreeCAD's preferences dialog puts the page in a scroll area, which sizes
    it by its minimum height. That ignores the extra height of word-wrapped
    labels (height for width), so rows were squeezed and overlapped, e.g.
    when a shortcut conflict hint appears."""

    def __init__(self, page: QtWidgets.QWidget):
        super().__init__(page)
        self._page = page
        page.installEventFilter(self)

    def eventFilter(self, watched, event) -> bool:  # noqa: N802 - Qt API
        # getattr: events still arrive while the page is destroyed, after Python dropped _page.
        if watched is getattr(self, "_page", None) and event.type() in (QtCore.QEvent.Type.Resize,
                                                       QtCore.QEvent.Type.LayoutRequest):
            layout = self._page.layout()
            height = layout.heightForWidth(self._page.width()) if layout.hasHeightForWidth() else -1
            if height > 0 and self._page.minimumHeight() != height:
                self._page.setMinimumHeight(height)
        return False


class _Page:
    """Common layout of a page: titled groups whose label columns line up.
    FreeCAD calls loadSettings()/saveSettings() and shows self.form."""

    title = ""

    def __init__(self, parent=None):
        _open_pages.add(self)
        self.form = QtWidgets.QWidget(parent)
        self.form.setWindowTitle(translate(self.title))
        self._layout = QtWidgets.QVBoxLayout(self.form)
        self._forms = []
        self._build()
        self._layout.addStretch(1)
        self._align_label_columns()
        self._height_keeper = _HeightForWidth(self.form)

    def _build(self) -> None:
        raise NotImplementedError

    def _group(self, title: str) -> QtWidgets.QFormLayout:
        box = QtWidgets.QGroupBox(title, self.form)
        form = QtWidgets.QFormLayout(box)
        form.setFieldGrowthPolicy(QtWidgets.QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow)
        form.setLabelAlignment(QtCore.Qt.AlignmentFlag.AlignLeft | QtCore.Qt.AlignmentFlag.AlignVCenter)
        self._layout.addWidget(box)
        self._forms.append(form)
        return form

    def _combo(self, entries) -> QtWidgets.QComboBox:
        combo = QtWidgets.QComboBox(self.form)
        for key, label in entries:
            combo.addItem(translate(label), key)
        return combo

    def _check(self, text: str, tooltip: str = "") -> QtWidgets.QCheckBox:
        box = QtWidgets.QCheckBox(text, self.form)
        box.setToolTip(tooltip)
        return box

    def _buttons(self, entries, primary: bool = False) -> QtWidgets.QHBoxLayout:
        row = QtWidgets.QHBoxLayout()
        for text, slot in entries:
            button = QtWidgets.QPushButton(translate(text), self.form)
            button.clicked.connect(slot)
            if primary:
                button.setDefault(False)
                button.setAutoDefault(False)
                button.setMinimumHeight(button.sizeHint().height() + 8)
                button.setMinimumWidth(button.sizeHint().width() + 40)
                font = button.font()
                font.setBold(True)
                button.setFont(font)
            row.addWidget(button)
        row.addStretch(1)
        return row

    def _note(self, text: str) -> QtWidgets.QLabel:
        label = QtWidgets.QLabel(text, self.form)
        label.setWordWrap(True)
        return label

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

    def _confirm(self, title: str, question: str) -> bool:
        answer = QtWidgets.QMessageBox.question(self.form, title, question)
        return answer == QtWidgets.QMessageBox.StandardButton.Yes


def _profile_filter() -> str:
    return translate("Nyro UI profile (*.%s)") % profile.EXTENSION


class _ImportDialog(QtWidgets.QDialog):
    """Which parts of a profile to import; all that the file contains by default."""

    def __init__(self, data: dict, parent=None):
        super().__init__(parent)
        self.setWindowTitle(translate("Import profile"))
        layout = QtWidgets.QVBoxLayout(self)
        layout.addWidget(QtWidgets.QLabel(translate("Replace these parts with the ones from the file:"), self))
        self._boxes = {}
        for section, label in profile.SECTIONS:
            box = QtWidgets.QCheckBox(translate(label), self)
            box.setChecked(section in data)
            box.setEnabled(section in data)
            if section not in data:
                box.setToolTip(translate("Not contained in the file"))
            layout.addWidget(box)
            self._boxes[section] = box
        buttons = QtWidgets.QDialogButtonBox(
            QtWidgets.QDialogButtonBox.StandardButton.Ok | QtWidgets.QDialogButtonBox.StandardButton.Cancel, self
        )
        buttons.button(QtWidgets.QDialogButtonBox.StandardButton.Ok).setText(translate("Import"))
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    @classmethod
    def choose(cls, data: dict, parent) -> list:
        dialog = cls(data, parent)
        if not dialog.exec():
            return []
        return [section for section, box in dialog._boxes.items() if box.isChecked()]


class NyroUIPrefsGeneral(_Page):
    """On/off, appearance, all Nyro UI shortcuts, recovery."""

    title = QT_TRANSLATE_NOOP("NyroUI", "General")

    def _build(self) -> None:
        form = self._group(translate("Nyro UI"))
        self.enabled = self._check(translate("Use Nyro UI"))
        form.addRow("", self.enabled)

        form = self._group(translate("Appearance"))
        self.theme = self._combo(THEME_LABELS)
        form.addRow(translate("Theme:"), self.theme)
        self.tree_style = self._check(
            translate("Framed model tree items"),
            translate("Show each model tree item in a frame, with hover and selection inside it"),
        )
        form.addRow(translate("Model tree:"), self.tree_style)
        self.tree_search = self._check(
            translate("Search field above the model tree"),
            translate("Highlights the items whose name contains the text, e.g. in large models. "
                      "Needs the framed model tree items"),
        )
        form.addRow("", self.tree_search)
        self.tree_style.toggled.connect(self.tree_search.setEnabled)

        form = self._group(translate("Panels"))
        self.overlay = self._check(
            translate("Overlay panels"),
            translate("Show model tree, properties and tasks as overlay panels over the 3D view"),
        )
        form.addRow(translate("Side panels:"), self.overlay)
        self.parameter_card = self._check(
            translate("Parameters in the card"),
            translate("A page “Parameters” in the card on the right lists the variables of the document "
                      "(variable sets, spreadsheet aliases) to change them in place. Needs the overlay panels"),
        )
        form.addRow("", self.parameter_card)
        self.overlay.toggled.connect(self.parameter_card.setEnabled)

        form = self._group(translate("3D view"))
        self.selection_info = self._check(
            translate("Measures of the selection"),
            translate("Shows length, diameter, area, distance or angle of the selected geometry "
                      "at the bottom of the 3D view; a click on a value copies it"),
        )
        form.addRow(translate("Selection:"), self.selection_info)
        self.feature_preview = self._check(
            translate("Preview features"),
            translate("Hovering or selecting a feature in the model tree shows what it does in the 3D view: "
                      "added material green, removed material red"),
        )
        form.addRow(translate("Model tree:"), self.feature_preview)
        self.error_hints = self._check(
            translate("Explain recompute errors"),
            translate("After a failed recompute: names the object that caused it in plain words, with a button "
                      "that usually fixes it, at the top of the 3D view; marks it in the model tree"),
        )
        form.addRow(translate("Errors:"), self.error_hints)
        self.pin_image = self._check(
            translate("Pin images to sketches"),
            translate("The command “Pin image” in the Edit Sketch tab: an image follows the sketch's geometry, "
                      "so constraining the sketch scales and aligns the image"),
        )
        form.addRow(translate("Images:"), self.pin_image)

        form = self._group(translate("Shortcuts"))
        self.toggle_shortcut = ShortcutField(ids.TOGGLE, self.form)
        self.toggle_shortcut.add_to(form, translate("Switch interfaces:"))
        self.search_shortcut = ShortcutField(ids.SEARCH, self.form)
        self.search_shortcut.add_to(form, translate("Search command:"))
        self.ring_shortcut = ShortcutField(ids.RING_MENU, self.form)
        self.ring_shortcut.add_to(form, translate("Ring menu:"))
        self.isolate_shortcut = ShortcutField(ids.ISOLATE, self.form)
        self.isolate_shortcut.add_to(form, translate("Isolate:"))

        form = self._group(translate("Profile"))
        form.addRow("", self._note(
            translate("Settings, ribbon layout, ring menus and shortcuts as one file, "
                      "e.g. to use the same setup on another computer.")
        ))
        form.addRow("", self._buttons((
            (QT_TRANSLATE_NOOP("NyroUI", "Export profile..."), self._export_profile),
            (QT_TRANSLATE_NOOP("NyroUI", "Import profile..."), self._import_profile),
            (QT_TRANSLATE_NOOP("NyroUI", "Reset everything..."), self._reset_everything),
        )))

        form = self._group(translate("Recovery"))
        form.addRow("", self._note(
            translate("If the interface is in an unusable state: turns Nyro UI off and shows "
                      "the menu bar and all standard toolbars again.")
        ))
        form.addRow("", self._buttons(((QT_TRANSLATE_NOOP("NyroUI", "Restore original interface"),
                                        self._restore_original),)))
        form.addRow("", self._note(
            translate("For a bug report: copies the versions of FreeCAD, Nyro UI, Qt and the system "
                      "and the Nyro UI settings to the clipboard.")
        ))
        form.addRow("", self._buttons(((QT_TRANSLATE_NOOP("NyroUI", "Copy diagnostics"),
                                        _copy_diagnostics),)))

    def loadSettings(self):  # noqa: N802 - FreeCAD API
        self.enabled.setChecked(mode.instance().is_active)
        self.theme.setCurrentIndex(max(0, self.theme.findData(settings.theme())))
        self.overlay.setChecked(settings.overlay_enabled())
        self.parameter_card.setChecked(settings.parameter_card_enabled())
        self.parameter_card.setEnabled(self.overlay.isChecked())
        self.tree_style.setChecked(settings.tree_style_enabled())
        self.tree_search.setChecked(settings.tree_search_enabled())
        self.tree_search.setEnabled(self.tree_style.isChecked())
        self.selection_info.setChecked(settings.selection_info_enabled())
        self.error_hints.setChecked(settings.error_hints_enabled())
        self.feature_preview.setChecked(settings.feature_preview_enabled())
        self.pin_image.setChecked(settings.command_enabled(ids.PIN_IMAGE))
        self.toggle_shortcut.load()
        self.search_shortcut.load()
        self.ring_shortcut.load()
        self.isolate_shortcut.load()

    def saveSettings(self):  # noqa: N802 - FreeCAD API
        settings.set_theme(self.theme.currentData())
        settings.set_overlay_enabled(self.overlay.isChecked())
        settings.set_parameter_card_enabled(self.parameter_card.isChecked())
        settings.set_tree_style_enabled(self.tree_style.isChecked())
        settings.set_tree_search_enabled(self.tree_search.isChecked())
        settings.set_selection_info_enabled(self.selection_info.isChecked())
        settings.set_error_hints_enabled(self.error_hints.isChecked())
        settings.set_feature_preview_enabled(self.feature_preview.isChecked())
        settings.set_command_enabled(ids.PIN_IMAGE, self.pin_image.isChecked())
        self.toggle_shortcut.save()
        self.search_shortcut.save()
        self.ring_shortcut.save()
        self.isolate_shortcut.save()
        _apply_later(self.enabled.isChecked())

    def _export_profile(self) -> None:
        path, _ = QtWidgets.QFileDialog.getSaveFileName(
            self.form, translate("Export profile"), "nyroui-profile." + profile.EXTENSION, _profile_filter()
        )
        if not path:
            return
        try:
            profile.export_to(path)
        except OSError as exc:
            QtWidgets.QMessageBox.warning(self.form, translate("Export failed"), str(exc))

    def _import_profile(self) -> None:
        path, _ = QtWidgets.QFileDialog.getOpenFileName(
            self.form, translate("Import profile"), "", _profile_filter()
        )
        if not path:
            return
        try:
            data = profile.read(path)
        except (OSError, ValueError) as exc:
            QtWidgets.QMessageBox.warning(self.form, translate("Import failed"), str(exc))
            return
        sections = _ImportDialog.choose(data, self.form)
        if not sections:
            return
        skipped = profile.apply(data, sections)
        _reload_open_pages()
        mode.instance().reload()
        if skipped:
            QtWidgets.QMessageBox.information(
                self.form, translate("Import profile"),
                translate("These shortcuts were not changed because other commands use them: %s")
                % ", ".join(skipped),
            )

    def _reset_everything(self) -> None:
        if self._confirm(translate("Reset everything"),
                         translate("Reset all Nyro UI settings, the ribbon layout, the ring menus and the "
                                   "shortcuts to their defaults?")):
            profile.reset_all()
            _reload_open_pages()
            mode.instance().reload()

    def _restore_original(self) -> None:
        mode.instance().restore_original()
        self.enabled.setChecked(False)


class NyroUIPrefsRibbon(_Page):
    """How the ribbon is shown and what it contains."""

    title = QT_TRANSLATE_NOOP("NyroUI", "Ribbon")

    def _build(self) -> None:
        form = self._group(translate("Display"))
        self.size = self._combo(SIZE_LABELS)
        form.addRow(translate("Default button size:"), self.size)
        self.labels = self._check(translate("Show button labels"))
        form.addRow(translate("Buttons:"), self.labels)
        self.unpinned = self._check(translate("Also show unpinned commands when there is room"))
        form.addRow("", self.unpinned)
        self.auto_hide = self._check(translate("Auto-hide ribbon (show only the tab row)"))
        form.addRow(translate("Behavior:"), self.auto_hide)

        form = self._group(translate("Layout"))
        edit_row = self._buttons((
            (QT_TRANSLATE_NOOP("NyroUI", "Edit ribbon..."), self._edit_layout),
        ), primary=True)
        self.edit_button = edit_row.itemAt(0).widget()
        form.addRow("", edit_row)
        form.addRow("", self._note(
            translate("Tabs, groups and commands are edited directly in the ribbon; this closes the "
                      "settings. Also available as \u201cCustomize ribbon...\u201d in the ribbon's context menu.")
        ))
        form.addRow("", self._buttons((
            (QT_TRANSLATE_NOOP("NyroUI", "Reset layout to default"), self._reset_layout),
        )))

    def loadSettings(self):  # noqa: N802 - FreeCAD API
        ribbon_on = mode.instance().active_component("ribbon") is not None
        self.edit_button.setEnabled(ribbon_on)
        self.edit_button.setToolTip("" if ribbon_on else translate("Turn on Nyro UI to edit the ribbon"))
        self.size.setCurrentIndex(max(0, self.size.findData(settings.button_size())))
        self.labels.setChecked(settings.show_labels())
        self.unpinned.setChecked(settings.show_unpinned())
        self.auto_hide.setChecked(settings.auto_hide())

    def saveSettings(self):  # noqa: N802 - FreeCAD API
        settings.set_button_size(self.size.currentData())
        settings.set_show_labels(self.labels.isChecked())
        settings.set_show_unpinned(self.unpinned.isChecked())
        settings.set_auto_hide(self.auto_hide.isChecked())
        _apply_later()

    def _edit_layout(self) -> None:
        """Closes the preferences (saving them, as OK does) and starts the edit mode."""
        dialog = self.form.window()
        QtCore.QTimer.singleShot(0, lambda: Gui.runCommand(ids.CUSTOMIZE_RIBBON))
        if isinstance(dialog, QtWidgets.QDialog):
            dialog.accept()

    def _reset_layout(self) -> None:
        if self._confirm(translate("Reset ribbon layout"),
                         translate("Discard all ribbon layout changes and use the default layout?")):
            ribbon_component.store().reset()
            mode.instance().reload()


class NyroUIPrefsRingMenu(_Page):
    """Mouse button and contents of the ring menus."""

    title = QT_TRANSLATE_NOOP("NyroUI", "Ring menu")

    def _build(self) -> None:
        form = self._group(translate("Ring menu"))
        self.shortcut = QtWidgets.QLabel(self.form)
        form.addRow(translate("Shortcut:"), self.shortcut)
        self.mouse = self._combo(RING_MOUSE_LABELS)
        form.addRow(translate("Mouse button:"), self.mouse)
        form.addRow(translate("Menus:"), self._buttons((
            (QT_TRANSLATE_NOOP("NyroUI", "Edit ring menus..."), self._edit_ring),
            (QT_TRANSLATE_NOOP("NyroUI", "Reset ring menus"), self._reset_ring),
        )))

    def loadSettings(self):  # noqa: N802 - FreeCAD API
        # The shortcut is edited on the General page together with the others.
        self.shortcut.setText("%s  (%s)" % (_shortcut_text(ids.RING_MENU), translate("change under General")))
        self.mouse.setCurrentIndex(max(0, self.mouse.findData(settings.ring_mouse_button())))

    def saveSettings(self):  # noqa: N802 - FreeCAD API
        settings.set_ring_mouse_button(self.mouse.currentData())
        _apply_later()

    def _edit_ring(self) -> None:
        from .ring_editor import RingEditor

        if RingEditor(self.form).exec():
            mode.instance().reload()

    def _reset_ring(self) -> None:
        if self._confirm(translate("Reset ring menus"),
                         translate("Discard all ring menu changes and use the default ring menus?")):
            ringmenu_component.store().reset()
            mode.instance().reload()


class _ElidedLabel(QtWidgets.QLabel):
    """A one-line label that shortens its text in the middle instead of growing."""

    def __init__(self, text: str, parent):
        super().__init__(parent)
        self._full = text
        self.setTextFormat(QtCore.Qt.TextFormat.PlainText)
        self.setMinimumWidth(1)
        self.setToolTip(text)

    def set_full_text(self, text: str) -> None:
        self._full = text
        self.setToolTip(text)
        self._elide()

    def resizeEvent(self, event) -> None:  # noqa: N802 - Qt API
        super().resizeEvent(event)
        self._elide()

    def sizeHint(self) -> QtCore.QSize:  # noqa: N802 - Qt API
        return QtCore.QSize(1, super().sizeHint().height())

    def _elide(self) -> None:
        self.setText(self.fontMetrics().elidedText(self._full, QtCore.Qt.TextElideMode.ElideMiddle, self.width()))


def _short_path(path: str) -> str:
    home = os.path.expanduser("~")
    return "~" + path[len(home):] if path.startswith(home) else path


class _SlicerRow(QtWidgets.QWidget):
    """One slicer in the list: its icon, name and program."""

    def __init__(self, entry, parent):
        from .. import slicer, slicer_dialog

        super().__init__(parent)
        layout = QtWidgets.QHBoxLayout(self)
        layout.setContentsMargins(6, 5, 6, 5)
        layout.setSpacing(10)
        icon = QtWidgets.QLabel(self)
        icon.setPixmap(slicer_dialog.slicer_icon(entry, 28).pixmap(28, 28))
        layout.addWidget(icon)
        column = QtWidgets.QVBoxLayout()
        column.setSpacing(0)
        name = QtWidgets.QLabel(entry.name, self)
        name.setTextFormat(QtCore.Qt.TextFormat.PlainText)
        font = name.font()
        font.setBold(True)
        name.setFont(font)
        column.addWidget(name)
        program = slicer.program_path(entry)
        path = _ElidedLabel(_short_path(program) if program else " ".join(entry.command), self)
        muted = path.palette()
        muted.setColor(QtGui.QPalette.ColorRole.WindowText,
                       muted.color(QtGui.QPalette.ColorGroup.Disabled, QtGui.QPalette.ColorRole.WindowText))
        path.setPalette(muted)
        column.addWidget(path)
        layout.addLayout(column, 1)


class NyroUIPrefsSlicer(_Page):
    """Open in slicer: on/off, the slicers, format and folder."""

    title = QT_TRANSLATE_NOOP("NyroUI", "Slicer")

    def _build(self) -> None:
        from .. import slicer

        form = self._group(translate("Open in slicer"))
        self.enabled = self._check(translate("Show “Open in slicer” in the ribbon, ring menu and search"))
        form.addRow("", self.enabled)
        form.addRow("", self._note(translate(
            "Opens the selected bodies, or all visible solids, in your slicer in one step. "
            "It sends what you see, also changes that are not saved yet.")))

        form = self._group(translate("Slicers"))
        self.list = QtWidgets.QListWidget(self.form)
        self.list.setMinimumHeight(130)
        self.list.setHorizontalScrollBarPolicy(QtCore.Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.list.itemDoubleClicked.connect(lambda _item: self._rename())
        self.list.currentRowChanged.connect(self._update_buttons)
        form.addRow("", self.list)
        row = self._buttons((
            (QT_TRANSLATE_NOOP("NyroUI", "Add..."), self._add),
            (QT_TRANSLATE_NOOP("NyroUI", "Find installed"), self._find),
            (QT_TRANSLATE_NOOP("NyroUI", "Rename..."), self._rename),
            (QT_TRANSLATE_NOOP("NyroUI", "Remove"), self._remove),
        ))
        self.rename_button = row.itemAt(2).widget()
        self.remove_button = row.itemAt(3).widget()
        form.addRow("", row)

        form = self._group(translate("Files"))
        self.format = QtWidgets.QComboBox(self.form)
        for fmt, (label, _ext) in slicer.FORMATS.items():
            self.format.addItem(label, fmt)
        form.addRow(translate("Format:"), self.format)
        folder_row = QtWidgets.QHBoxLayout()
        self.folder = _ElidedLabel("", self.form)
        folder_row.addWidget(self.folder, 1)
        change = QtWidgets.QPushButton(translate("Change..."), self.form)
        change.clicked.connect(self._change_folder)
        folder_row.addWidget(change)
        self.default_folder = QtWidgets.QPushButton(translate("Default"), self.form)
        self.default_folder.clicked.connect(lambda: self._set_folder(""))
        folder_row.addWidget(self.default_folder)
        form.addRow(translate("Folder:"), folder_row)
        form.addRow("", self._note(translate(
            "Format and slicer are remembered from the last send. Each send overwrites the file "
            "of the same name in this folder.")))

    # List ------------------------------------------------------------------------------

    def _fill(self, select: int = 0) -> None:
        self.list.clear()
        for entry in self._slicers:
            item = QtWidgets.QListWidgetItem(self.list)
            row = _SlicerRow(entry, self.list)
            item.setSizeHint(row.sizeHint())
            self.list.setItemWidget(item, row)
        if self._slicers:
            self.list.setCurrentRow(max(0, min(select, len(self._slicers) - 1)))
        self._update_buttons()

    def _update_buttons(self, *_args) -> None:
        has = 0 <= self.list.currentRow() < len(self._slicers)
        self.rename_button.setEnabled(has)
        self.remove_button.setEnabled(has)

    def _add(self) -> None:
        from .. import slicer

        title = translate("Choose the slicer program")
        if sys.platform == "darwin":
            path = QtWidgets.QFileDialog.getExistingDirectory(self.form, title, "/Applications")
        else:
            file_filter = translate("Programs (*.exe)") if sys.platform == "win32" else ""
            path, _ = QtWidgets.QFileDialog.getOpenFileName(self.form, title, os.path.expanduser("~"), file_filter)
        if path:
            self._append(slicer.slicer_for_program(path))

    def _append(self, entry) -> bool:
        if entry in self._slicers:
            return False
        names = {s.name for s in self._slicers}
        base, number = entry.name, 2
        while entry.name in names:
            entry.name = "%s (%d)" % (base, number)
            number += 1
        self._slicers.append(entry)
        self._fill(len(self._slicers) - 1)
        return True

    def _find(self) -> None:
        from .. import slicer

        added = [entry.name for entry in slicer.detect() if self._append(entry)]
        QtWidgets.QMessageBox.information(
            self.form, translate("Find installed"),
            translate("Added: %s") % ", ".join(added) if added else translate("No other slicer found."))

    def _rename(self) -> None:
        index = self.list.currentRow()
        if not 0 <= index < len(self._slicers):
            return
        name, ok = QtWidgets.QInputDialog.getText(self.form, translate("Rename slicer"), translate("Name:"),
                                                  text=self._slicers[index].name)
        name = name.strip()
        if ok and name and name not in {s.name for i, s in enumerate(self._slicers) if i != index}:
            self._slicers[index].name = name
            self._fill(index)

    def _remove(self) -> None:
        index = self.list.currentRow()
        if 0 <= index < len(self._slicers):
            del self._slicers[index]
            self._fill(index)

    # Folder ----------------------------------------------------------------------------

    def _set_folder(self, path: str) -> None:
        from .. import slicer

        self._folder = path
        self.folder.set_full_text(_short_path(path or slicer.default_folder()))
        self.default_folder.setEnabled(bool(path))

    def _change_folder(self) -> None:
        from .. import slicer

        path = QtWidgets.QFileDialog.getExistingDirectory(
            self.form, translate("Folder for the files opened in the slicer"), self._folder or slicer.default_folder())
        if path:
            self._set_folder(path)

    # Settings --------------------------------------------------------------------------

    def loadSettings(self):  # noqa: N802 - FreeCAD API
        from .. import slicer

        self.enabled.setChecked(settings.command_enabled(ids.SEND_TO_SLICER))
        self._slicers = slicer.configured()
        self._fill()
        index = self.format.findData(settings.slicer_format() or slicer.DEFAULT_FORMAT)
        self.format.setCurrentIndex(max(0, index))
        self._set_folder(settings.slicer_folder())

    def saveSettings(self):  # noqa: N802 - FreeCAD API
        from .. import slicer

        changed = self.enabled.isChecked() != settings.command_enabled(ids.SEND_TO_SLICER)
        settings.set_command_enabled(ids.SEND_TO_SLICER, self.enabled.isChecked())
        slicer.store(self._slicers)
        settings.set_slicer_format(self.format.currentData())
        settings.set_slicer_folder(self._folder)
        if changed:  # ribbon and ring menu show or leave out the command
            _apply_later()


# Order of the pages in the dialog; the PREFS_PAGE_* indices in command_ids refer to it.
PAGES = (NyroUIPrefsGeneral, NyroUIPrefsRibbon, NyroUIPrefsRingMenu, NyroUIPrefsSlicer)

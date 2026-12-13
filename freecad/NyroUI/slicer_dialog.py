# SPDX-License-Identifier: MIT
"""Open in slicer: the card and the flow around it (recompute, export,
launch, confirmation). Works with and without Nyro UI switched on.

The card is a frameless, rounded window near the mouse pointer: what is sent
as chips, the slicers as tiles, the format as a segmented choice, the folder
as a quiet footer, and one button that names the target.
"""

import os
import sys

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtCore, QtGui, QtWidgets

from . import mode, slicer
from .core import mainwindow, palette, settings
from .core.i18n import translate

MARGIN = 14  # room for the shadow around the card
RADIUS = 10
SHADOW_STEPS = 6
TILE_WIDTH = 104
TILE_HEIGHT = 86
ICON_SIZE = 36
MAX_CHIPS = 4
TOAST_MS = 3500

# Monogram colors of known slicers (their brand hue), others get one from their name.
_BRAND_COLORS = {
    "PrusaSlicer": "#ed6b21",
    "OrcaSlicer": "#009688",
    "Bambu Studio": "#00ae42",
    "UltiMaker Cura": "#196ef0",
    "SuperSlicer": "#c0392b",
    "ElegooSlicer": "#3d5afe",
}
_HASH_COLORS = ("#8e44ad", "#d35400", "#16a085", "#2c3e50", "#c2185b", "#5d4037")


# Icons ----------------------------------------------------------------------------------

def _initials(name: str) -> str:
    capitals = [c for c in name if c.isupper()]
    if len(capitals) >= 2:
        return capitals[0] + capitals[1]
    words = name.split()
    if len(words) >= 2:
        return (words[0][0] + words[1][0]).upper()
    return name[:2].upper() or "?"


def _monogram(name: str, size: int) -> QtGui.QPixmap:
    base = name.split(" (")[0]  # "OrcaSlicer (2)" keeps the color of OrcaSlicer
    color = _BRAND_COLORS.get(base)
    if color is None:
        color = _HASH_COLORS[sum(base.encode("utf-8")) % len(_HASH_COLORS)]
    ratio = QtWidgets.QApplication.instance().devicePixelRatio()
    pixmap = QtGui.QPixmap(int(size * ratio), int(size * ratio))
    pixmap.setDevicePixelRatio(ratio)
    pixmap.fill(QtCore.Qt.GlobalColor.transparent)
    painter = QtGui.QPainter(pixmap)
    painter.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
    painter.setPen(QtCore.Qt.PenStyle.NoPen)
    painter.setBrush(QtGui.QColor(color))
    painter.drawRoundedRect(QtCore.QRectF(0, 0, size, size), size * 0.28, size * 0.28)
    font = painter.font()
    font.setBold(True)
    font.setPixelSize(int(size * 0.38))
    painter.setFont(font)
    painter.setPen(QtGui.QColor("#ffffff"))
    painter.drawText(QtCore.QRectF(0, 0, size, size), QtCore.Qt.AlignmentFlag.AlignCenter, _initials(base))
    painter.end()
    return pixmap


def slicer_icon(entry: slicer.Slicer, size: int = ICON_SIZE) -> QtGui.QIcon:
    """The app's own icon where the system has one (Windows, macOS, flatpak), else a monogram."""
    path = slicer.flatpak_icon(entry)
    if path:
        return QtGui.QIcon(path)
    program = slicer.program_path(entry)
    if program and sys.platform in ("win32", "darwin") and os.path.exists(program):
        icon = QtWidgets.QFileIconProvider().icon(QtCore.QFileInfo(program))
        if not icon.isNull():
            return icon
    return QtGui.QIcon(_monogram(entry.name, size))


def _object_icon(obj) -> QtGui.QIcon:
    try:
        return obj.ViewObject.Icon
    except Exception:
        return QtGui.QIcon()


def _short_path(path: str) -> str:
    home = os.path.expanduser("~")
    return "~" + path[len(home):] if path.startswith(home) else path


# The card -------------------------------------------------------------------------------

class _Tile(QtWidgets.QToolButton):
    double_clicked = QtCore.Signal()

    def mouseDoubleClickEvent(self, event) -> None:  # noqa: N802 - Qt API
        self.double_clicked.emit()


class SendCard(QtWidgets.QDialog):
    def __init__(self, parent, objects: list, failed: list, unsaved: bool, isolated: bool = False):
        super().__init__(parent)
        self.setObjectName("NyroUISlicerCard")
        self.setWindowFlags(QtCore.Qt.WindowType.Dialog | QtCore.Qt.WindowType.FramelessWindowHint
                            | QtCore.Qt.WindowType.NoDropShadowWindowHint)
        self.setAttribute(QtCore.Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setWindowTitle(translate("Open in slicer"))
        self._slicers = slicer.configured()
        self._folder = settings.slicer_folder()
        self._colors = palette.current()

        outer = QtWidgets.QVBoxLayout(self)
        outer.setContentsMargins(MARGIN + 18, MARGIN + 14, MARGIN + 18, MARGIN + 16)
        outer.setSpacing(0)

        header = QtWidgets.QHBoxLayout()
        title = QtWidgets.QLabel(translate("Open in slicer"), self)
        title.setObjectName("NyroUISlicerTitle")
        header.addWidget(title, 1)
        close = QtWidgets.QToolButton(self)
        close.setObjectName("NyroUISlicerClose")
        close.setText("✕")
        close.setToolTip(translate("Close (Esc)"))
        close.clicked.connect(self.reject)
        header.addWidget(close)
        outer.addLayout(header)
        outer.addSpacing(8)
        outer.addLayout(self._chips(objects))

        notes = self._notes(failed, unsaved, isolated)
        if notes is not None:
            outer.addSpacing(10)
            outer.addWidget(notes)

        # The choice of slicer is shown only when there is one to make (none or several);
        # with a single slicer the send button names it.
        self._slicer_part = QtWidgets.QWidget(self)
        part = QtWidgets.QVBoxLayout(self._slicer_part)
        part.setContentsMargins(0, 16, 0, 0)
        part.setSpacing(6)
        part.addWidget(self._section(translate("Slicer")))
        self._tiles_box = QtWidgets.QWidget(self._slicer_part)
        self._tiles_layout = QtWidgets.QHBoxLayout(self._tiles_box)
        self._tiles_layout.setContentsMargins(0, 0, 0, 0)
        self._tiles_layout.setSpacing(8)
        part.addWidget(self._tiles_box)
        outer.addWidget(self._slicer_part)
        self._tile_group = QtWidgets.QButtonGroup(self)
        self._tile_group.setExclusive(True)
        self._tile_group.idToggled.connect(self._update_send)

        outer.addSpacing(16)
        outer.addWidget(self._section(translate("Format")))
        outer.addSpacing(6)
        outer.addWidget(self._formats())

        outer.addSpacing(20)
        footer = QtWidgets.QHBoxLayout()
        footer.setSpacing(8)
        self._folder_button = QtWidgets.QToolButton(self)
        self._folder_button.setObjectName("NyroUISlicerFolder")
        self._folder_button.setCursor(QtCore.Qt.CursorShape.PointingHandCursor)
        self._folder_button.clicked.connect(self._change_folder)
        footer.addWidget(self._folder_button)
        footer.addStretch(1)
        cancel = QtWidgets.QPushButton(translate("Cancel"), self)
        cancel.setObjectName("NyroUISlicerCancel")
        cancel.setAutoDefault(False)
        cancel.clicked.connect(self.reject)
        footer.addWidget(cancel)
        self._send = QtWidgets.QPushButton(self)
        self._send.setObjectName("NyroUISlicerSend")
        self._send.setDefault(True)
        self._send.clicked.connect(self.accept)
        footer.addWidget(self._send)
        outer.addLayout(footer)

        self._fill_tiles(settings.last_slicer())
        self._show_folder()
        self._restyle()

    # Parts ----------------------------------------------------------------------------

    def _section(self, text: str) -> QtWidgets.QLabel:
        label = QtWidgets.QLabel(text.upper(), self)
        label.setObjectName("NyroUISlicerSection")
        return label

    def _chips(self, objects: list) -> QtWidgets.QHBoxLayout:
        row = QtWidgets.QHBoxLayout()
        row.setSpacing(6)
        for obj in objects[:MAX_CHIPS]:
            chip = QtWidgets.QToolButton(self)
            chip.setObjectName("NyroUISlicerChip")
            chip.setToolButtonStyle(QtCore.Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
            chip.setIcon(_object_icon(obj))
            chip.setIconSize(QtCore.QSize(16, 16))
            chip.setText(obj.Label)
            chip.setFocusPolicy(QtCore.Qt.FocusPolicy.NoFocus)
            chip.setAttribute(QtCore.Qt.WidgetAttribute.WA_TransparentForMouseEvents)
            row.addWidget(chip)
        if len(objects) > MAX_CHIPS:
            more = QtWidgets.QLabel(translate("+%d more") % (len(objects) - MAX_CHIPS), self)
            more.setObjectName("NyroUISlicerMuted")
            row.addWidget(more)
        row.addStretch(1)
        return row

    def _notes(self, failed: list, unsaved: bool, isolated: bool):
        lines = []
        if failed:
            names = ", ".join(o.Label for o in failed)
            lines.append(("error", translate("%s could not be recomputed: the slicer gets the last shape "
                                             "that worked, not your latest change.") % names))
        if isolated:
            lines.append(("info", translate("Isolated view: only the isolated objects are opened.")))
        if unsaved:
            lines.append(("info", translate("Opens what you see, including unsaved changes.")))
        if not lines:
            return None
        box = QtWidgets.QWidget(self)
        layout = QtWidgets.QVBoxLayout(box)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(4)
        for tone, text in lines:
            label = QtWidgets.QLabel(("⚠  " if tone == "error" else "•  ") + text, box)
            label.setTextFormat(QtCore.Qt.TextFormat.PlainText)
            label.setWordWrap(True)
            label.setObjectName("NyroUISlicerError" if tone == "error" else "NyroUISlicerMuted")
            layout.addWidget(label)
        return box

    def _formats(self) -> QtWidgets.QWidget:
        box = QtWidgets.QFrame(self)
        box.setObjectName("NyroUISlicerSegments")
        layout = QtWidgets.QHBoxLayout(box)
        layout.setContentsMargins(2, 2, 2, 2)
        layout.setSpacing(2)
        self._format_group = QtWidgets.QButtonGroup(self)
        current = settings.slicer_format() or slicer.DEFAULT_FORMAT
        for index, (fmt, (label, _ext)) in enumerate(slicer.FORMATS.items()):
            button = QtWidgets.QToolButton(box)
            button.setObjectName("NyroUISlicerSegment")
            button.setText(label)
            button.setCheckable(True)
            button.setChecked(fmt == current)
            button.setProperty("format", fmt)
            button.setCursor(QtCore.Qt.CursorShape.PointingHandCursor)
            button.setSizePolicy(QtWidgets.QSizePolicy.Policy.Expanding, QtWidgets.QSizePolicy.Policy.Fixed)
            self._format_group.addButton(button, index)
            layout.addWidget(button)
        if self._format_group.checkedButton() is None:
            self._format_group.button(0).setChecked(True)
        return box

    # Slicer tiles ---------------------------------------------------------------------

    def _fill_tiles(self, current_name: str) -> None:
        for button in self._tile_group.buttons():
            self._tile_group.removeButton(button)
        while self._tiles_layout.count():
            item = self._tiles_layout.takeAt(0)
            if item.widget() is not None:
                item.widget().deleteLater()
        names = [s.name for s in self._slicers]
        selected = names.index(current_name) if current_name in names else 0
        for index, entry in enumerate(self._slicers):
            tile = self._tile(entry.name, slicer_icon(entry))
            tile.setCheckable(True)
            tile.setToolTip(" ".join(entry.command))
            tile.double_clicked.connect(self.accept)
            self._tile_group.addButton(tile, index)
            tile.setChecked(index == selected)
            self._tiles_layout.addWidget(tile)
        add = self._tile(translate("Add slicer"), self._plus_icon())
        add.setObjectName("NyroUISlicerAdd")
        add.setToolTip(translate("Choose the program of a slicer"))
        add.clicked.connect(self._add)
        self._tiles_layout.addWidget(add)
        self._tiles_layout.addStretch(1)
        self._slicer_part.setVisible(len(self._slicers) != 1)
        self._update_send()

    def _plus_icon(self) -> QtGui.QIcon:
        ratio = self.devicePixelRatioF()
        pixmap = QtGui.QPixmap(int(ICON_SIZE * ratio), int(ICON_SIZE * ratio))
        pixmap.setDevicePixelRatio(ratio)
        pixmap.fill(QtCore.Qt.GlobalColor.transparent)
        painter = QtGui.QPainter(pixmap)
        painter.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
        pen = QtGui.QPen(self._colors.muted_text, 2)
        pen.setCapStyle(QtCore.Qt.PenCapStyle.RoundCap)
        painter.setPen(pen)
        middle, arm = ICON_SIZE / 2, ICON_SIZE * 0.22
        painter.drawLine(QtCore.QPointF(middle - arm, middle), QtCore.QPointF(middle + arm, middle))
        painter.drawLine(QtCore.QPointF(middle, middle - arm), QtCore.QPointF(middle, middle + arm))
        painter.end()
        return QtGui.QIcon(pixmap)

    def _tile(self, text: str, icon: QtGui.QIcon) -> _Tile:
        tile = _Tile(self._tiles_box)
        tile.setObjectName("NyroUISlicerTile")
        tile.setToolButtonStyle(QtCore.Qt.ToolButtonStyle.ToolButtonTextUnderIcon)
        tile.setIcon(icon)
        tile.setIconSize(QtCore.QSize(ICON_SIZE, ICON_SIZE))
        tile.setText(text)
        tile.setFixedSize(TILE_WIDTH, TILE_HEIGHT)
        tile.setCursor(QtCore.Qt.CursorShape.PointingHandCursor)
        return tile

    def _current(self):
        index = self._tile_group.checkedId()
        return self._slicers[index] if 0 <= index < len(self._slicers) else None

    def _update_send(self, *_args) -> None:
        entry = self._current()
        self._send.setEnabled(entry is not None)
        self._send.setText(translate("Open in %s") % entry.name if entry else translate("Open"))

    def _add(self) -> None:
        title = translate("Choose the slicer program")
        if sys.platform == "darwin":
            path = QtWidgets.QFileDialog.getExistingDirectory(self, title, "/Applications")  # .app is a folder
        else:
            file_filter = translate("Programs (*.exe)") if sys.platform == "win32" else ""
            path, _ = QtWidgets.QFileDialog.getOpenFileName(self, title, os.path.expanduser("~"), file_filter)
        if not path:
            return
        entry = slicer.slicer_for_program(path)
        if entry in self._slicers:
            self._fill_tiles(self._slicers[self._slicers.index(entry)].name)
            return
        names = {s.name for s in self._slicers}
        base, number = entry.name, 2
        while entry.name in names:  # two versions of the same slicer
            entry.name = "%s (%d)" % (base, number)
            number += 1
        self._slicers.append(entry)
        slicer.store(self._slicers)
        self._fill_tiles(entry.name)
        self.adjustSize()

    # Folder ---------------------------------------------------------------------------

    def folder_path(self) -> str:
        return self._folder or slicer.default_folder()

    def _show_folder(self) -> None:
        path = self.folder_path()
        text = self._folder_button.fontMetrics().elidedText(
            _short_path(path), QtCore.Qt.TextElideMode.ElideMiddle, 220)
        self._folder_button.setText("\U0001F4C1  " + text)
        self._folder_button.setToolTip(translate("Files are saved in %s. Click to change.") % path)

    def _change_folder(self) -> None:
        path = QtWidgets.QFileDialog.getExistingDirectory(
            self, translate("Folder for the files opened in the slicer"), self.folder_path())
        if path:
            self._folder = path
            self._show_folder()

    # Result ---------------------------------------------------------------------------

    def chosen(self):
        """(slicer, format id, folder), remembered for the next time."""
        entry = self._current()
        fmt = self._format_group.checkedButton().property("format")
        settings.set_last_slicer(entry.name)
        settings.set_slicer_format(fmt)
        settings.set_slicer_folder(self._folder)
        return entry, fmt, self.folder_path()

    # Placement and look ---------------------------------------------------------------

    def place_near(self, point: QtCore.QPoint) -> None:
        """Below the point, centered on it, inside the screen."""
        self.adjustSize()
        screen = QtGui.QGuiApplication.screenAt(point) or QtGui.QGuiApplication.primaryScreen()
        area = screen.availableGeometry()
        x = point.x() - self.width() // 2
        y = point.y() + 12 - MARGIN
        if y + self.height() > area.bottom():
            y = point.y() - self.height() - 12 + MARGIN
        x = max(area.left(), min(x, area.right() - self.width()))
        y = max(area.top(), min(y, area.bottom() - self.height()))
        self.move(x, y)

    def _card_rect(self) -> QtCore.QRectF:
        return QtCore.QRectF(self.rect()).adjusted(MARGIN, MARGIN - 4, -MARGIN, -MARGIN - 2)

    def paintEvent(self, _event) -> None:  # noqa: N802 - Qt API
        painter = QtGui.QPainter(self)
        painter.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
        card = self._card_rect()
        painter.setPen(QtCore.Qt.PenStyle.NoPen)
        shadow = QtGui.QColor(0, 0, 0, 120 if self._colors.is_dark else 60)
        for step in range(SHADOW_STEPS, 0, -1):
            color = QtGui.QColor(shadow)
            color.setAlphaF(shadow.alphaF() * (1 - step / (SHADOW_STEPS + 1)) / 3)
            painter.setBrush(color)
            grow = step * (MARGIN - 2) / SHADOW_STEPS
            painter.drawRoundedRect(card.adjusted(-grow, -grow + 3, grow, grow + 3), RADIUS + grow, RADIUS + grow)
        painter.setBrush(palette.elevated(self._colors))
        painter.setPen(QtGui.QPen(self._colors.border, 1))
        painter.drawRoundedRect(card.adjusted(0.5, 0.5, -0.5, -0.5), RADIUS, RADIUS)

    def _restyle(self) -> None:
        c = self._colors
        accent = palette.strong_accent(c)
        tint = palette.mix(palette.elevated(c), accent, 0.16)
        error = QtGui.QColor("#e5484d") if c.is_dark else QtGui.QColor("#d93036")
        title_size = max(13, round(self.font().pointSizeF() * 1.25))
        self.setStyleSheet(
            "#NyroUISlicerTitle { color: %(text)s; font-weight: 600; font-size: %(title)dpt; }"
            " #NyroUISlicerSection { color: %(muted)s; font-weight: 600; font-size: 8pt;"
            " letter-spacing: 1px; }"
            " #NyroUISlicerMuted { color: %(muted)s; }"
            " #NyroUISlicerError { color: %(error)s; }"
            " #NyroUISlicerClose { color: %(muted)s; border: none; border-radius: 6px; padding: 2px 7px;"
            " background: transparent; }"
            " #NyroUISlicerClose:hover { background: %(hover)s; color: %(text)s; }"
            " #NyroUISlicerChip { color: %(text)s; background: %(chip)s; border: none; border-radius: 11px;"
            " padding: 3px 10px 3px 6px; }"
            " #NyroUISlicerTile { color: %(text)s; background: transparent; border: 1px solid %(border)s;"
            " border-radius: 8px; padding: 8px 4px 6px 4px; }"
            " #NyroUISlicerTile:hover { background: %(hover)s; }"
            " #NyroUISlicerTile:checked { background: %(tint)s; border: 2px solid %(accent)s; }"
            " #NyroUISlicerAdd { color: %(muted)s; background: transparent; border: 1px dashed %(border)s;"
            " border-radius: 8px; }"
            " #NyroUISlicerAdd:hover { color: %(text)s; border-color: %(accent)s; }"
            " #NyroUISlicerSegments { background: %(chip)s; border: none; border-radius: 8px; }"
            " #NyroUISlicerSegment { color: %(text)s; background: transparent; border: none;"
            " border-radius: 6px; padding: 5px 12px; }"
            " #NyroUISlicerSegment:hover { background: %(hover)s; }"
            " #NyroUISlicerSegment:checked { color: #ffffff; background: %(accent)s; font-weight: 600; }"
            " #NyroUISlicerFolder { color: %(muted)s; background: transparent; border: none;"
            " border-radius: 6px; padding: 4px 6px; }"
            " #NyroUISlicerFolder:hover { color: %(text)s; background: %(hover)s; }"
            " #NyroUISlicerCancel { color: %(text)s; background: transparent; border: none;"
            " border-radius: 6px; padding: 6px 14px; }"
            " #NyroUISlicerCancel:hover { background: %(hover)s; }"
            " #NyroUISlicerSend { color: #ffffff; background: %(accent)s; border: none; border-radius: 6px;"
            " padding: 6px 16px; font-weight: 600; }"
            " #NyroUISlicerSend:hover { background: %(accent_hover)s; }"
            " #NyroUISlicerSend:disabled { background: %(chip)s; color: %(muted)s; }"
            % {
                "text": c.text.name(), "muted": c.muted_text.name(), "border": c.border.name(),
                "hover": c.hover.name(), "accent": accent.name(), "tint": tint.name(), "error": error.name(),
                "chip": palette.mix(palette.elevated(c), c.text, 0.07).name(),
                "accent_hover": accent.lighter(112).name(), "title": title_size,
            }
        )


# Flow -----------------------------------------------------------------------------------

def _confirm(message: str) -> None:
    """A short pill over the 3D view; the status bar where there is no 3D view."""
    App.Console.PrintMessage("Nyro UI: %s\n" % message)
    view = mainwindow.active_3d_view()
    if view is None:
        status_bar = mainwindow.main_window().statusBar()
        if status_bar is not None:
            status_bar.showMessage(message, TOAST_MS)
        return
    from .components import hud

    pill = hud.Hud(hud.TOP)
    pill.add_icon("✓")
    pill.add_text(message)
    pill.show_over(view)
    QtCore.QTimer.singleShot(TOAST_MS, pill.stop)


def _isolated_objects(doc) -> list:
    isolate = mode.instance().active_component("isolate")
    return isolate.isolated_objects(doc) if isolate is not None else []


def send() -> None:
    parent = mainwindow.main_window()
    doc = App.ActiveDocument
    if doc is None:
        return
    pointer = QtGui.QCursor.pos()
    unsaved = mainwindow.document_modified()
    # The slicer gets what is on screen, so changes still waiting for a recompute go first.
    if any("Touched" in o.State for o in doc.Objects):
        doc.recompute()
    # Without a selection an isolated view stands for what is meant: what is on screen.
    selection = Gui.Selection.getSelection(doc.Name)
    isolated = [] if selection else _isolated_objects(doc)
    objects = slicer.objects_to_send(doc, selection or isolated)
    if not objects:
        QtWidgets.QMessageBox.information(parent, translate("Open in slicer"),
                                          translate("There is no solid to open. Select a body or a solid, "
                                                    "or show the ones to print."))
        return
    card = SendCard(parent, objects, slicer.failed_objects(objects), unsaved, bool(isolated))
    card.place_near(pointer)
    if card.exec() != QtWidgets.QDialog.DialogCode.Accepted:
        return
    entry, fmt, folder = card.chosen()
    QtWidgets.QApplication.setOverrideCursor(QtCore.Qt.CursorShape.WaitCursor)
    try:
        path = slicer.export(doc, objects, fmt, folder)
    except Exception as exc:
        QtWidgets.QApplication.restoreOverrideCursor()
        QtWidgets.QMessageBox.warning(parent, translate("Export failed"), str(exc))
        return
    QtWidgets.QApplication.restoreOverrideCursor()
    if not slicer.launch(entry, path):
        QtWidgets.QMessageBox.warning(
            parent, translate("Open in slicer"),
            translate("%s could not be started. The file was saved as:\n%s") % (entry.name, path))
        return
    if len(objects) == 1:
        _confirm(translate("%s opened in %s") % (objects[0].Label, entry.name))
    else:
        _confirm(translate("%d objects opened in %s") % (len(objects), entry.name))

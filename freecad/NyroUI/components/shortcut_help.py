# SPDX-License-Identifier: MIT
"""Panel that explains Nyro UI's keyboard shortcuts.

Shown once when Nyro UI is activated for the first time and on demand via the
help button in the ribbon. The shortcuts are read from FreeCAD, so the panel
always shows the keys that are actually configured.
"""

from PySide import QtCore, QtGui, QtWidgets

from .. import command_ids as ids
from ..core import commands, mainwindow, palette
from ..core.i18n import QT_TRANSLATE_NOOP, translate

ENTRIES = (
    (ids.TOGGLE, QT_TRANSLATE_NOOP("NyroUI", "Switch between Nyro UI and the original FreeCAD interface")),
    (ids.SEARCH, QT_TRANSLATE_NOOP("NyroUI", "Search and run any command")),
    (ids.RING_MENU, QT_TRANSLATE_NOOP("NyroUI", "Ring menu with commands for the current selection (hold, point, release)")),
    (ids.ISOLATE, QT_TRANSLATE_NOOP("NyroUI", "Show only the selection; again or Esc shows everything")),
)
AUTO_CLOSE_MS = 20000

_panel = None


def _shortcut_text(command_id: str) -> str:
    sequence = QtGui.QKeySequence(commands.shortcut(command_id))
    text = sequence.toString(QtGui.QKeySequence.SequenceFormat.NativeText)
    return text or translate("no shortcut")


def show() -> None:
    """Shows the panel at the top center of the main window."""
    global _panel
    close()
    mw = mainwindow.main_window()
    colors = palette.current()
    panel = QtWidgets.QFrame(mw)
    panel.setObjectName("NyroUIShortcutHelp")
    panel.setStyleSheet(
        "#NyroUIShortcutHelp { background: %s; border: 1px solid %s; border-radius: 8px; }"
        "#NyroUIShortcutHelp QLabel { color: %s; background: transparent; }"
        "#NyroUIShortcutHelp QLabel#key { color: %s; font-weight: bold; padding: 2px 8px;"
        " border: 1px solid %s; border-radius: 4px; }"
        % (colors.window.name(), colors.accent.name(), colors.text.name(),
           colors.text.name(), colors.border.name())
    )
    layout = QtWidgets.QGridLayout(panel)
    layout.setContentsMargins(16, 12, 16, 12)
    layout.setHorizontalSpacing(12)
    title = QtWidgets.QLabel("<b>%s</b>" % translate("Nyro UI keyboard shortcuts"), panel)
    layout.addWidget(title, 0, 0, 1, 2)
    for row, (command_id, text) in enumerate(ENTRIES, start=1):
        key = QtWidgets.QLabel(_shortcut_text(command_id), panel)
        key.setObjectName("key")
        key.setAlignment(QtCore.Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(key, row, 0)
        layout.addWidget(QtWidgets.QLabel(translate(text), panel), row, 1)
    note = QtWidgets.QLabel(translate("Shortcuts can be changed in the Nyro UI settings."), panel)
    layout.addWidget(note, len(ENTRIES) + 1, 0, 1, 2)
    ok = QtWidgets.QPushButton(translate("OK"), panel)
    ok.clicked.connect(close)
    layout.addWidget(ok, len(ENTRIES) + 2, 1, QtCore.Qt.AlignmentFlag.AlignRight)
    panel.adjustSize()
    central = mw.centralWidget()
    top_left = central.mapTo(mw, QtCore.QPoint((central.width() - panel.width()) // 2, 16))
    panel.move(top_left)
    panel.show()
    panel.raise_()
    QtCore.QTimer.singleShot(AUTO_CLOSE_MS, lambda p=panel: _close_if(p))
    _panel = panel


def _close_if(panel) -> None:
    if panel is _panel:
        close()


def close() -> None:
    global _panel
    if _panel is not None:
        try:
            _panel.hide()
            _panel.deleteLater()
        except RuntimeError:
            pass
    _panel = None

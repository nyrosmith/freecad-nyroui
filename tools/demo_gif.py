# SPDX-License-Identifier: MIT
"""Records the README demo (docs/images/demo.gif): FreeCAD's start page, the
PartDesign example opened in the classic interface, Nyro UI switched on, its
highlights, a fillet too large fixed in the error pill, editing the ribbon
and the ring menus, and back to classic. Record with LANG=en_US.UTF-8.

Run inside FreeCAD under a virtual X server with a fresh profile (first start
dialog, no notifications), Nyro UI switched off:

    tools/tests/reset_profile.sh
    tools/tests/run.sh tools/tests/setup_no_notifications.py
    tools/tests/run.sh tools/demo_gif.py 1280x800

Recording and input helpers: tools/gif_tools.py. Environment:
NYROUI_DEMO_OUT = output file.
"""

import importlib.util
import os

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtCore, QtGui, QtWidgets
from PySide6.QtTest import QTest

_spec = importlib.util.spec_from_file_location(
    "gif_tools", os.path.join(os.path.dirname(os.path.abspath(__file__)), "gif_tools.py"))
gif = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(gif)

OUT = os.environ.get("NYROUI_DEMO_OUT", os.path.join(os.getcwd(), "docs", "images", "demo.gif"))
mw = Gui.getMainWindow()
rec = gif.Recorder(width=960)
glide, xdo, visible = gif.glide, gif.xdo, gif.visible


def click(widget, local, double=False):
    yield from gif.click(rec, widget, local, double)


def gl_widget():
    from freecad.NyroUI.core import mainwindow
    return mainwindow.view3d_mouse_widgets()[0]


def tree():
    from freecad.NyroUI.core import mainwindow
    return mainwindow.model_trees()[0]


def rollback_handle():
    line = tree().findChild(QtWidgets.QWidget, "NyroUIRollbackLine")
    for _body, y, handle, _right in line._lines():
        return QtCore.QPoint(handle, y)
    return None


def drag_rollback(to_label):
    view = tree().viewport()
    start = rollback_handle()
    item = tree().findItems(to_label, QtCore.Qt.MatchFlag.MatchExactly | QtCore.Qt.MatchFlag.MatchRecursive)[0]
    end = QtCore.QPoint(start.x(), tree().visualItemRect(item).center().y() + 4)
    yield from glide(view.mapToGlobal(start))
    yield 200
    xdo("mousedown", "1")
    yield 100
    yield from glide(view.mapToGlobal(end), 900)
    yield 150
    xdo("mouseup", "1")


# --- the demo ---------------------------------------------------------------------------------

def prepare():
    from freecad.NyroUI import mode
    from freecad.NyroUI.core import settings
    if mode.instance().is_active:
        mode.instance().deactivate()
    settings.set_shortcut_help_shown(True)
    mw.setGeometry(QtGui.QGuiApplication.primaryScreen().geometry())
    done = visible(QtWidgets.QPushButton, text="Done")  # first start dialog
    if done is not None:
        done.click()
    # The start page lists this script as a recent file; show it without.
    recent = App.ParamGet("User parameter:BaseApp/Preferences/RecentFiles")
    for kind, name, _value in recent.GetContents() or []:
        if name.startswith("MRU"):
            recent.RemString(name)
    for window in mw.findChildren(QtWidgets.QMdiSubWindow):
        if window.windowTitle().startswith("Start"):
            window.close()
    yield 1500
    Gui.runCommand("Start_Start")
    yield 2500
    QtGui.QCursor.setPos(mw.mapToGlobal(QtCore.QPoint(700, 250)))
    yield 500


def demo():
    yield from prepare()
    rec.start()
    rec.caption = "FreeCAD after start"
    yield 1500

    # Open the PartDesign example from the start page.
    cards = [v for v in mw.findChildren(QtWidgets.QAbstractItemView)
             if v.isVisible() and v.metaObject().className() == "StartGui::FileCardView"]
    examples = cards[-1]
    model = examples.model()
    index = next(model.index(r, 0) for r in range(model.rowCount())
                 if "PartDesignExample" in str(model.index(r, 0).data(QtCore.Qt.ItemDataRole.ToolTipRole)))
    scroll = examples.parentWidget()
    while scroll is not None and not isinstance(scroll, QtWidgets.QScrollArea):
        scroll = scroll.parentWidget()
    yield from glide(examples.viewport().mapToGlobal(examples.visualRect(index).center()) - QtCore.QPoint(0, 200))
    if scroll is not None:
        bar = scroll.verticalScrollBar()
        start, end = bar.value(), bar.maximum()
        for step in range(1, 16):
            bar.setValue(start + (end - start) * step // 15)
            yield 30
    yield 300
    yield from click(examples.viewport(), examples.visualRect(index).center())
    rec.caption = "FreeCAD as you know it"
    yield 3000
    if App.ActiveDocument is None:  # the card did not open it
        App.openDocument(App.getResourceDir() + "examples/PartDesignExample.FCStd")
        yield 2000
    yield 2000

    # Switch Nyro UI on.
    rec.caption = "One shortcut: Nyro UI"
    yield 600
    Gui.runCommand("NyroUI_Toggle")
    yield 1500
    mw.activateWindow()  # keyboard focus for the search; no window manager under Xvfb
    # The search loads the layout's workbenches on first focus; do it while
    # the interface is still switching, not during the search scene.
    visible(QtWidgets.QLineEdit, "NyroUISearch").setFocus()
    yield 2500
    # Loading workbenches can rebuild the ribbon: look the field up again.
    visible(QtWidgets.QLineEdit, "NyroUISearch").clearFocus()
    yield 500

    rec.caption = "Tabs by task, not by workbench"
    for label in ("Sketch", "Solid"):
        yield from click(visible(QtWidgets.QAbstractButton, "NyroUITab", label), QtCore.QPoint(20, 10))
        yield 900

    rec.caption = "Find any command by name"
    search = visible(QtWidgets.QLineEdit, "NyroUISearch")
    yield from click(search, QtCore.QPoint(40, search.height() // 2))
    yield 300
    search = visible(QtWidgets.QLineEdit, "NyroUISearch")
    search.setFocus()
    for char in "chamfer":
        QTest.keyClick(search, char)
        yield 130
    log("search results visible: %s" % any(w.objectName() == "NyroUISearchResults" and w.isVisible()
                                            for w in QtWidgets.QApplication.topLevelWidgets()))
    yield 2400
    search.clear()
    search.clearFocus()
    yield 500

    rec.caption = "The right tools at your cursor"
    view = gl_widget()
    face = QtCore.QPoint(view.width() // 2, view.height() // 2 + 140)
    yield from click(view, face)
    yield 500
    yield from ring_menu(view, face)

    rec.caption = "Double-click a face to edit its feature"
    yield from click(view, face, double=True)
    yield 2500
    if Gui.Control.activeDialog():
        Gui.Control.closeDialog()
    if Gui.ActiveDocument and Gui.ActiveDocument.getInEdit():
        Gui.ActiveDocument.resetEdit()
    yield 1000

    rec.caption = "Drag to roll back the history"
    yield from drag_rollback("Revolution")
    yield 1500
    yield from drag_rollback("Groove002")
    yield 600

    yield from fillet_fix()

    rec.caption = "Make it yours: edit the ribbon"
    yield from customize_ribbon()

    rec.caption = "\u2026and the ring menus"
    yield from ring_editor()

    rec.caption = "Back to classic FreeCAD any time"
    yield 800
    Gui.runCommand("NyroUI_Toggle")
    yield 2200
    Gui.runCommand("NyroUI_Toggle")
    rec.caption = "Nyro UI for FreeCAD"
    yield 2500
    rec.stop()
    rec.write_gif(OUT)


def pill_button(prefix):
    pill = next((w for w in mw.findChildren(QtWidgets.QFrame, "NyroUIHud") if w.isVisible() and w.y() < 200), None)
    if pill is None:
        return None, None
    return pill, next((b for b in pill.findChildren(QtWidgets.QToolButton)
                       if b.isVisible() and b.text().startswith(prefix)), None)


def fillet_fix():
    """A fillet too large on the largest round edge of the part: the pill
    offers the largest radius that works, one click uses it. The camera
    zooms in on the pill meanwhile."""
    doc = App.ActiveDocument
    tip = doc.Body.Tip
    round_edges = [(e.Curve.Radius, "Edge%d" % (n + 1)) for n, e in enumerate(tip.Shape.Edges)
                   if e.Curve.TypeId == "Part::GeomCircle" and e.isClosed()]
    if not round_edges:
        log("no round edge")
        return
    radius, edge = max(round_edges)
    rec.caption = "Fillet too large? FreeCAD only says it failed"
    fillet = doc.Body.newObject("PartDesign::Fillet", "Fillet")
    fillet.Base = (tip, [edge])
    fillet.Radius = round(radius * 3)
    doc.recompute()
    waited = 0
    while pill_button("Use")[1] is None and waited < 5000:
        yield 100
        waited += 100
    pill, button = pill_button("Use")
    log("fillet on %s (r %.1f): %s, button %s" % (edge, radius, fillet.getStatusString(), button is not None))
    if button is None:
        return
    yield 1200
    full = QtCore.QRect(mw.mapToGlobal(QtCore.QPoint(0, 0)), mw.size())
    width = min(full.width(), max(860, pill.width() + 60))
    height = width * full.height() // full.width()
    center = pill.mapToGlobal(pill.rect().center()).x()
    left = max(full.left(), min(full.right() - width, center - width // 2))
    top = pill.mapToGlobal(QtCore.QPoint(0, 0)).y() - 30
    rec.crop = full
    yield from gif.pan(rec, QtCore.QRect(left, top, width, height))
    rec.caption = "Nyro UI finds the largest radius that works"
    yield from glide(button.mapToGlobal(button.rect().center()), 900)
    yield 1500
    yield from click(button, button.rect().center())
    rec.caption = "One click: fixed"
    yield 2200
    yield from gif.pan(rec, full)
    rec.crop = None
    yield 300


def ring_menu(view, face):
    QtGui.QCursor.setPos(view.mapToGlobal(face))
    Gui.runCommand("NyroUI_RingMenu")
    yield 300
    popup = QtWidgets.QApplication.activePopupWidget()
    log("ring popup: %r" % popup)
    yield 1500
    if popup is not None:
        # Point at the buttons one after the other: the center names each one.
        center = popup.mapToGlobal(popup.rect().center())
        for angle in (-90, 0):
            import math
            target = center + QtCore.QPoint(int(70 * math.cos(math.radians(angle))),
                                            int(70 * math.sin(math.radians(angle))))
            yield from glide(target, 400)
            yield 700
        popup.close()
    Gui.Selection.clearSelection()
    yield 600


def customize_ribbon():
    yield 300
    Gui.runCommand("NyroUI_CustomizeRibbon")
    yield 2800
    cancel = visible(QtWidgets.QAbstractButton, text="Cancel")
    log("edit mode cancel button: %r" % cancel)
    if cancel is not None:
        yield from click(cancel, cancel.rect().center())
    yield 800


def ring_editor():
    from freecad.NyroUI.prefs.ring_editor import RingEditor
    editor = RingEditor(mw)
    editor.show()
    editor.move(mw.geometry().center() - editor.rect().center())
    yield 1500
    tree = editor.tree
    target = None
    for i in range(tree.topLevelItemCount()):
        top = tree.topLevelItem(i)
        if top.text(0) == "Part Design":
            for j in range(top.childCount()):
                row = top.child(j)
                if row.text(0).startswith("Object selected") and row.childCount() > 1:
                    target = row.child(1)
    if target is not None:
        yield from click(tree.viewport(), tree.visualItemRect(target).center())
    yield 2400
    editor.reject()
    yield 600


def log(text):
    path = os.environ.get("NYROUI_DEMO_LOG")
    if path:
        with open(path, "a") as stream:
            stream.write(text + "\n")


QtCore.QTimer.singleShot(5000, lambda: gif.run(demo()))

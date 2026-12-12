# SPDX-License-Identifier: MIT
"""Creates the screenshots of the README (docs/images).

Run inside FreeCAD under a virtual X server, once per theme:

    xvfb-run -a -s "-screen 0 1600x1000x24" "$FREECAD" tools/screenshots.py

Environment: NYROUI_SHOT_THEME = dark | light, NYROUI_SHOT_OUT = output folder.
Uses the active FreeCAD profile; use a separate test profile (FREECAD_USER_HOME).
"""

import os

import FreeCAD as App
import FreeCADGui as Gui
import Part
from PySide import QtCore, QtGui, QtWidgets

THEME = os.environ.get("NYROUI_SHOT_THEME", "dark")
OUT = os.environ.get("NYROUI_SHOT_OUT", os.path.join(os.getcwd(), "docs", "images"))
os.makedirs(OUT, exist_ok=True)
mw = Gui.getMainWindow()


def shot(name, rect=None):
    QtWidgets.QApplication.processEvents()
    image = QtGui.QGuiApplication.primaryScreen().grabWindow(0)
    (image.copy(*rect) if rect else image).save(os.path.join(OUT, "%s_%s.png" % (THEME, name)))


def view_center():
    view = mw.centralWidget()
    return view.mapToGlobal(view.rect().center())


def build_model():
    doc = App.newDocument("Bracket")
    body = doc.addObject("PartDesign::Body", "Body")
    Gui.activeDocument().activeView().setActiveObject("pdbody", body)
    box = body.newObject("PartDesign::AdditiveBox", "Box")
    box.Length, box.Width, box.Height = 80, 50, 14
    doc.recompute()
    vertical = ["Edge%d" % (n + 1) for n, e in enumerate(box.Shape.Edges)
                if abs(e.Vertexes[0].Point.z - e.Vertexes[1].Point.z) > 1]
    fillet = body.newObject("PartDesign::Fillet", "Fillet")
    fillet.Base = (box, vertical)
    fillet.Radius = 8
    doc.recompute()
    top = max(range(len(fillet.Shape.Faces)), key=lambda i: fillet.Shape.Faces[i].CenterOfMass.z)
    sketch = body.newObject("Sketcher::SketchObject", "Sketch")
    sketch.AttachmentSupport = [(fillet, "Face%d" % (top + 1))]
    sketch.MapMode = "FlatFace"
    for x in (15, 65):
        sketch.addGeometry(Part.Circle(App.Vector(x, 25, 0), App.Vector(0, 0, 1), 6))
    doc.recompute()
    pocket = body.newObject("PartDesign::Pocket", "Pocket")
    pocket.Profile = sketch
    pocket.Type = "ThroughAll"
    doc.recompute()
    Gui.activeDocument().activeView().viewIsometric()
    Gui.SendMsgToActiveView("ViewFit")
    return doc


def s_setup():
    from freecad.NyroUI import mode
    from freecad.NyroUI.core import settings
    settings.set_shortcut_help_shown(True)
    if mode.instance().is_active:
        mode.instance().deactivate()
    App.ParamGet("User parameter:BaseApp/Preferences/Mod/NyroUI").SetString("Theme", THEME)
    geometry = QtGui.QGuiApplication.primaryScreen().geometry()
    mw.setGeometry(0, 0, geometry.width(), geometry.height())
    mode.instance().activate()


def s_model():
    build_model()


def s_select():
    # One face only: shows the properties without coloring the whole part.
    shape = App.ActiveDocument.Pocket.Shape
    top = max(range(len(shape.Faces)), key=lambda i: shape.Faces[i].CenterOfMass.z)
    Gui.Selection.clearSelection()
    Gui.Selection.addSelection("Bracket", "Body", "Pocket.Face%d" % (top + 1))


def s_overview():
    shot("overview")
    shot("ribbon", (0, 0, mw.width(), ribbon_height()))


def s_ring():
    Gui.Selection.clearSelection()
    Gui.Selection.addSelection("Bracket", "Body", "Pocket.Face3")
    QtGui.QCursor.setPos(view_center())
    Gui.runCommand("NyroUI_RingMenu")


def s_ring_shot():
    shot("ring")
    center = view_center()
    shot("ring_zoom", (center.x() - 380, center.y() - 250, 760, 500))
    popup = QtWidgets.QApplication.activePopupWidget()
    if popup is not None:
        popup.close()
    Gui.Selection.clearSelection()


def s_search():
    Gui.runCommand("NyroUI_Search")


def s_search_type():
    from PySide6.QtTest import QTest
    QTest.keyClicks(mw.findChild(QtWidgets.QLineEdit, "NyroUISearch"), "pattern")


def s_search_shot():
    shot("search")
    shot("search_zoom", (mw.width() - 820, 0, 820, 330))
    field = mw.findChild(QtWidgets.QLineEdit, "NyroUISearch")
    field.clear()
    field.clearFocus()
    Gui.activeDocument().setEdit(App.ActiveDocument.Sketch)


def s_sketch_fit():
    Gui.SendMsgToActiveView("ViewFit")


def s_sketch():
    shot("sketch")
    Gui.activeDocument().resetEdit()


def ribbon_height():
    bar = mw.findChild(QtWidgets.QWidget, "NyroUIRibbon")
    return bar.mapTo(mw, QtCore.QPoint(0, bar.height())).y() if bar is not None else 140


def command_button(command_id):
    from freecad.NyroUI.components.ribbon.buttons import CommandButton
    bar = mw.findChild(QtWidgets.QWidget, "NyroUIRibbon")
    return [b for b in bar.findChildren(CommandButton) if b.command_id == command_id and b.isVisible()][0]


def s_pin():
    """Right click on a ribbon command: pin, move to the group menu, customize."""
    button = command_button("PartDesign_Pad")
    corner = button.mapTo(mw, QtCore.QPoint(0, 0))

    def grab_menu():
        shot("pin", (max(0, corner.x() - 160), 0, 620, ribbon_height() + 120))
        menu = QtWidgets.QApplication.activePopupWidget()
        if menu is not None:
            menu.close()
    QtCore.QTimer.singleShot(1200, grab_menu)
    local = button.rect().center()
    QtWidgets.QApplication.sendEvent(button, QtGui.QContextMenuEvent(
        QtGui.QContextMenuEvent.Reason.Mouse, local, button.mapToGlobal(local)))


def s_rollback():
    body = App.ActiveDocument.Body
    body.Tip = App.ActiveDocument.Fillet
    App.ActiveDocument.recompute()
    Gui.Selection.clearSelection()


def s_rollback_shot():
    shot("rollback", (0, ribbon_height(), 460, 250))
    App.ActiveDocument.Body.Tip = App.ActiveDocument.Pocket
    App.ActiveDocument.recompute()


def s_tree_search():
    from freecad.NyroUI import mode
    from freecad.NyroUI.core import settings
    settings.set_tree_search_enabled(True)
    mode.instance().reload()


def s_tree_search_type():
    from PySide6.QtTest import QTest
    field = mw.findChild(QtWidgets.QLineEdit, "NyroUITreeSearch")
    field.setFocus()
    QTest.keyClicks(field, "ket")


def s_tree_search_shot():
    from freecad.NyroUI import mode
    from freecad.NyroUI.core import settings
    shot("tree_search", (0, ribbon_height(), 420, 340))
    settings.set_tree_search_enabled(False)
    mode.instance().reload()


def s_ribbon_edit():
    Gui.runCommand("NyroUI_CustomizeRibbon")


def s_ribbon_edit_shot():
    shot("ribbon_edit", (0, 0, mw.width(), ribbon_height() + 60))
    for button in mw.findChildren(QtWidgets.QPushButton):
        if button.isVisible() and button.text() == "Cancel":
            button.click()
            break


def s_ring_editor():
    from freecad.NyroUI.prefs.ring_editor import RingEditor
    editor = RingEditor(mw)
    editor.resize(1180, 760)
    editor.show()
    editor._open("PartDesignWorkbench", "object", next(
        r for r in editor._layout.contexts if r.id == "sketch"))
    QtCore.QTimer.singleShot(1500, lambda: (editor.grab().save(os.path.join(OUT, "%s_ring_editor.png" % THEME)),
                                            editor.reject()))


def s_quit():
    for name in list(App.listDocuments()):
        App.closeDocument(name)
    QtWidgets.QApplication.instance().quit()


STEPS = [s_setup, s_model, s_select, s_overview, s_ring, s_ring_shot, s_search, s_search_type, s_search_shot,
         s_sketch_fit, s_sketch, s_pin, s_rollback, s_rollback_shot, s_tree_search, s_tree_search_type,
         s_tree_search_shot, s_ribbon_edit, s_ribbon_edit_shot, s_ring_editor, s_quit]


def run(index=0):
    if index < len(STEPS):
        try:
            STEPS[index]()
        except Exception:  # keep going, a missing picture is visible anyway
            import traceback
            traceback.print_exc()
        QtCore.QTimer.singleShot(3000, lambda: run(index + 1))


QtCore.QTimer.singleShot(4000, run)

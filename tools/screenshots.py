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

# Images the docs actually use; other shots are skipped so no unused files pile up.
USED = {
    "dark": {"overview", "ribbon", "ring_zoom", "search_zoom", "edit_group_menu", "edit_group", "rollback",
             "tree_search", "selection_info", "errors_zoom", "parameters", "ribbon_edit", "ring_editor",
             "isolate", "slicer"},
    "light": {"overview"},
}


def path_for(name):
    """Output path of an image, or None if the docs do not use it for this theme."""
    if name not in USED.get(THEME, ()):
        return None
    return os.path.join(OUT, "%s_%s.png" % (THEME, name))


def shot(name, rect=None):
    path = path_for(name)
    if not path:
        return
    QtWidgets.QApplication.processEvents()
    image = QtGui.QGuiApplication.primaryScreen().grabWindow(0)
    (image.copy(*rect) if rect else image).save(path)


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


def s_group_menu():
    """Right click on an entry of a group menu: the menu stays open, Edit group."""
    bar = mw.findChild(QtWidgets.QWidget, "NyroUIRibbon")
    button = [b for b in bar.findChildren(QtWidgets.QToolButton)
              if b.objectName() == "NyroUIGroupMenu" and b.isVisible() and b.text().startswith("Modify")][0]
    corner = button.mapTo(mw, QtCore.QPoint(0, 0))

    def choose():
        shot("edit_group_menu", (max(0, corner.x() - 120), 0, 560, ribbon_height() + 215))
        menu = QtWidgets.QApplication.activePopupWidget()
        entry = [a for a in menu.actions() if a.text().startswith("Edit group")][0]
        menu.setActiveAction(entry)
        QtWidgets.QApplication.sendEvent(menu, QtGui.QKeyEvent(
            QtCore.QEvent.Type.KeyPress, QtCore.Qt.Key.Key_Return, QtCore.Qt.KeyboardModifier.NoModifier))

    def right_click():
        menu = QtWidgets.QApplication.activePopupWidget()
        entry = [a for a in menu.actions() if "Defeaturing" in a.text()][0]
        local = QtCore.QPointF(menu.actionGeometry(entry).center())
        for kind in (QtCore.QEvent.Type.MouseButtonPress, QtCore.QEvent.Type.MouseButtonRelease):
            QtWidgets.QApplication.sendEvent(menu, QtGui.QMouseEvent(
                kind, local, QtCore.QPointF(menu.mapToGlobal(local)), QtCore.Qt.MouseButton.RightButton,
                QtCore.Qt.MouseButton.RightButton, QtCore.Qt.KeyboardModifier.NoModifier))
        QtCore.QTimer.singleShot(1000, choose)
    QtCore.QTimer.singleShot(1000, right_click)
    button.showMenu()


def s_group_edit_shot():
    from freecad.NyroUI import mode
    editor = mode.instance().active_component("ribbon")._edit
    area = editor.panel.geometry().adjusted(-200, 0, 200, 40)
    area.setTop(0)
    shot("edit_group", (max(0, area.left()), 0, min(mw.width(), area.right()) - max(0, area.left()), area.bottom()))
    editor.finish(False)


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


def s_measure():
    shape = App.ActiveDocument.Pocket.Shape
    top = max(e.CenterOfMass.z for e in shape.Edges)
    circle = next(n for n, e in enumerate(shape.Edges)
                  if type(e.Curve).__name__ == "Circle" and abs(e.Curve.Radius - 6) < 1e-6
                  and abs(e.CenterOfMass.z - top) < 1e-6)
    Gui.Selection.clearSelection()
    Gui.Selection.addSelection("Bracket", "Body", "Pocket.Edge%d" % (circle + 1))


def s_measure_shot():
    pill = [w for w in mw.findChildren(QtWidgets.QFrame, "NyroUIHud") if w.isVisible()]
    center = view_center()
    bottom = pill[0].mapToGlobal(QtCore.QPoint(0, pill[0].height())).y() + 16 if pill else mw.height() - 60
    shot("selection_info", (center.x() - 420, center.y() - 220, 840, bottom - (center.y() - 220)))
    Gui.Selection.clearSelection()


def s_error():
    # A fillet larger than the part: the fillet fails, the sketch on it and the pocket follow.
    App.ActiveDocument.Fillet.Radius = 30
    App.ActiveDocument.recompute()


def s_error_shot():
    # The error GIFs (fillet_fix.gif, error_fixes.gif) are recorded by tools/error_gif.py.
    shot("errors")
    shot("errors_zoom", (0, ribbon_height(), min(mw.width(), 1250), 300))


def s_error_fixed():
    App.ActiveDocument.Fillet.Radius = 8
    App.ActiveDocument.recompute()


def s_isolate():
    # A feature: its body see-through, the volume the pocket removes in red. Through all would
    # draw that volume far beyond the part, so the pocket gets the plate's depth for the picture.
    doc = App.ActiveDocument
    doc.Pocket.Type, doc.Pocket.Length = "Length", 14
    doc.recompute()
    Gui.Selection.clearSelection()
    Gui.Selection.addSelection(App.ActiveDocument.Pocket)
    Gui.runCommand("NyroUI_Isolate")
    Gui.Selection.clearSelection()


def s_isolate_shot():
    view = mw.centralWidget()
    corner = view.mapToGlobal(QtCore.QPoint(0, 0))
    pill = [w for w in mw.findChildren(QtWidgets.QFrame, "NyroUIHud") if w.isVisible()]
    bottom = pill[0].mapToGlobal(QtCore.QPoint(0, pill[0].height())).y() + 16 if pill else view.height()
    shot("isolate", (corner.x(), corner.y(), view.width(), bottom - corner.y()))
    Gui.runCommand("NyroUI_Isolate")
    App.ActiveDocument.Pocket.Type = "ThroughAll"
    App.ActiveDocument.recompute()


def s_slicer():
    from freecad.NyroUI import slicer, slicer_dialog
    # Fixed entries, so the picture does not depend on what is installed on this machine.
    slicer.store([slicer.Slicer("PrusaSlicer", ["prusa-slicer"]), slicer.Slicer("OrcaSlicer", ["orca-slicer"]),
                  slicer.Slicer("Bambu Studio", ["bambu-studio"]), slicer.Slicer("UltiMaker Cura", ["cura"])])
    from freecad.NyroUI.core import settings
    settings.set_slicer_folder(os.path.expanduser("~/3D prints"))  # shown in the card, not written
    doc = App.ActiveDocument
    objects = slicer.objects_to_send(doc, [doc.Body])
    card = slicer_dialog.SendCard(mw, objects, [], False)
    card.place_near(view_center())
    card.show()
    global slicer_card
    slicer_card = card


def s_slicer_shot():
    card = slicer_card
    corner = card.mapToGlobal(QtCore.QPoint(0, 0))
    shot("slicer", (corner.x(), corner.y(), card.width(), card.height()))
    card.reject()


def s_parameters():
    doc = App.ActiveDocument
    params = doc.addObject("App::VarSet", "Parameters")
    params.addProperty("App::PropertyLength", "Thickness", "Base", "Plate thickness")
    params.addProperty("App::PropertyLength", "Corner", "Base", "Corner radius")
    params.addProperty("App::PropertyLength", "Spare", "Base")
    params.Thickness, params.Corner, params.Spare = 14, 8, 3
    doc.Box.setExpression("Height", "Parameters.Thickness")
    doc.Fillet.setExpression("Radius", "Parameters.Corner")
    import Sketcher
    for index, name in ((0, "HoleLeft"), (1, "HoleRight")):  # named sketch dimensions show up too
        doc.Sketch.addConstraint(Sketcher.Constraint("Diameter", index, 12))
        doc.Sketch.renameConstraint(doc.Sketch.ConstraintCount - 1, name)
    doc.recompute()
    header = mw.findChild(QtWidgets.QWidget, "NyroUIPanelCardHeader")
    header.findChild(QtWidgets.QToolButton, "NyroUIPanelCardParams").click()


def s_parameters_edit():
    tree = mw.findChild(QtWidgets.QTreeWidget, "NyroUIParameterTree")
    heading = tree.topLevelItem(0)
    item = next(heading.child(i) for i in range(heading.childCount()) if heading.child(i).text(0) == "Thickness")
    tree.setCurrentItem(item)
    tree.editItem(item, 1)
    QtWidgets.QApplication.processEvents()
    editors = [e for e in tree.findChildren(QtWidgets.QLineEdit) if e.isVisible()]
    if editors:
        editors[-1].setText("20 mm")


def s_parameters_shot():
    view = mw.findChild(QtWidgets.QWidget, "NyroUIParameterView")
    corner = view.mapToGlobal(QtCore.QPoint(0, 0))
    shot("parameters", (corner.x() - 760, corner.y() - 60, view.width() + 790, 420))
    header = mw.findChild(QtWidgets.QWidget, "NyroUIPanelCardHeader")
    next(b for b in header.findChildren(QtWidgets.QToolButton) if b.text() == "Data").click()


def s_ribbon_edit():
    Gui.runCommand("NyroUI_CustomizeRibbon")


def s_ribbon_edit_shot():
    shot("ribbon_edit", (0, 0, mw.width(), ribbon_height() + 60))
    for button in mw.findChildren(QtWidgets.QPushButton):
        if button.isVisible() and button.text() == "Cancel":
            button.click()
            break


def s_ring_editor():
    path = path_for("ring_editor")
    if not path:
        return
    from freecad.NyroUI.prefs.ring_editor import RingEditor
    editor = RingEditor(mw)
    editor.resize(1180, 760)
    editor.show()
    editor._open("PartDesignWorkbench", "object", next(
        r for r in editor._layout.contexts if r.id == "sketch"))
    QtCore.QTimer.singleShot(1500, lambda: (editor.grab().save(path),
                                            editor.reject()))


def s_quit():
    for name in list(App.listDocuments()):
        App.closeDocument(name)
    QtWidgets.QApplication.instance().quit()


STEPS = [s_setup, s_model, s_select, s_overview, s_ring, s_ring_shot, s_search, s_search_type, s_search_shot,
         s_sketch_fit, s_sketch, s_group_menu, s_group_edit_shot, s_rollback, s_rollback_shot, s_tree_search, s_tree_search_type,
         s_tree_search_shot, s_measure, s_measure_shot, s_error, s_error_shot, s_error_fixed,
         s_isolate, s_isolate_shot, s_slicer, s_slicer_shot,
         s_parameters, s_parameters_edit, s_parameters_shot, s_ribbon_edit, s_ribbon_edit_shot, s_ring_editor, s_quit]


def run(index=0):
    if index < len(STEPS):
        try:
            STEPS[index]()
        except Exception:  # keep going, a missing picture is visible anyway
            import traceback
            traceback.print_exc()
        QtCore.QTimer.singleShot(3000, lambda: run(index + 1))


QtCore.QTimer.singleShot(4000, run)

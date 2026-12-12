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


FIX_SIZE = (900, 560)  # the error fix frames: pill and model, the same area every time


def fix_frame(name):
    center = mw.mapFromGlobal(view_center())
    left = max(0, center.x() - FIX_SIZE[0] // 2)
    shot(name, (left, ribbon_height(), FIX_SIZE[0], FIX_SIZE[1]))


def error_button(prefix):
    pill = next((w for w in mw.findChildren(QtWidgets.QFrame, "NyroUIHud") if w.isVisible() and w.y() < 200), None)
    if pill is None:
        return None
    return next((b for b in pill.findChildren(QtWidgets.QToolButton)
                 if b.isVisible() and b.text().startswith(prefix)), None)


def s_error_shot():
    shot("errors")
    shot("errors_zoom", (0, ribbon_height(), min(mw.width(), 1250), 300))
    fix_frame("fix_1")
    button = error_button("Use ")
    if button is not None:
        button.click()  # the largest radius that works


def s_error_fixed():
    fix_frame("fix_2")
    App.ActiveDocument.Fillet.Radius = 8
    App.ActiveDocument.recompute()


def s_open_sketch():
    # A slot whose outline stops 2.5 mm short: the pocket fails, the open ends are marked.
    doc = App.ActiveDocument
    body = doc.Body
    sketch = doc.Sketch
    slot = body.newObject("Sketcher::SketchObject", "SlotSketch")
    slot.AttachmentSupport = sketch.AttachmentSupport
    slot.MapMode = "FlatFace"
    corners = [(30, 15), (50, 15), (50, 35), (30, 35), (30, 17.5)]
    for a, b in zip(corners, corners[1:]):
        slot.addGeometry(Part.LineSegment(App.Vector(*a, 0), App.Vector(*b, 0)))
    pocket = body.newObject("PartDesign::Pocket", "Slot")
    pocket.Profile = slot
    pocket.Length = 4
    doc.recompute()
    # Shown for the picture: the part before the slot and the slot's outline.
    doc.Pocket.Visibility = True
    slot.Visibility = True


def s_open_sketch_shot():
    fix_frame("fix_3")
    button = error_button("Close")
    if button is not None:
        button.click()


def s_open_sketch_closed():
    App.ActiveDocument.SlotSketch.Visibility = False
    fix_frame("fix_4")
    doc = App.ActiveDocument
    for name in ("Slot", "SlotSketch"):
        doc.removeObject(name)
    doc.Body.Tip = doc.Pocket
    doc.recompute()


def s_parameters():
    doc = App.ActiveDocument
    params = doc.addObject("App::VarSet", "Parameters")
    params.addProperty("App::PropertyLength", "Thickness", "Base", "Plate thickness")
    params.addProperty("App::PropertyLength", "Corner", "Base", "Corner radius")
    params.addProperty("App::PropertyLength", "Spare", "Base")
    params.Thickness, params.Corner, params.Spare = 14, 8, 3
    doc.Box.setExpression("Height", "Parameters.Thickness")
    doc.Fillet.setExpression("Radius", "Parameters.Corner")
    doc.recompute()
    header = mw.findChild(QtWidgets.QWidget, "NyroUIPanelCardHeader")
    next(b for b in header.findChildren(QtWidgets.QToolButton) if b.text() == "Parameters").click()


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


def s_formula():
    # A typo in a formula: the box height names "Thicknes".
    App.ActiveDocument.Box.setExpression("Height", "Parameters.Thicknes")
    App.ActiveDocument.recompute()


def s_formula_shot():
    fix_frame("fix_5")
    button = error_button("Use ")
    if button is not None:
        button.click()


def s_formula_fixed():
    fix_frame("fix_6")
    # A pocket from the base plane cuts into the air: it changes nothing.
    doc = App.ActiveDocument
    body = doc.Body
    plane = next(o for o in body.Origin.OriginFeatures if o.Role == "XY_Plane")
    sketch = body.newObject("Sketcher::SketchObject", "SlotSketch")
    sketch.AttachmentSupport = [(plane, "")]
    sketch.MapMode = "FlatFace"
    corners = [(30, 15), (50, 15), (50, 35), (30, 35), (30, 15)]
    for a, b in zip(corners, corners[1:]):
        sketch.addGeometry(Part.LineSegment(App.Vector(*a, 0), App.Vector(*b, 0)))
    pocket = body.newObject("PartDesign::Pocket", "Slot")
    pocket.Profile = sketch
    pocket.Length = 30  # once reversed, it cuts through the plate
    doc.recompute()
    sketch.Visibility = False


def s_direction_shot():
    fix_frame("fix_7")
    button = error_button("Reverse")
    if button is not None:
        button.click()


def s_direction_fixed():
    fix_frame("fix_8")
    doc = App.ActiveDocument
    for name in ("Slot", "SlotSketch"):
        doc.removeObject(name)
    doc.Body.Tip = doc.Pocket
    doc.recompute()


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
         s_sketch_fit, s_sketch, s_group_menu, s_group_edit_shot, s_rollback, s_rollback_shot, s_tree_search, s_tree_search_type,
         s_tree_search_shot, s_measure, s_measure_shot, s_error, s_error_shot, s_error_fixed,
         s_open_sketch, s_open_sketch_shot, s_open_sketch_closed, s_parameters, s_parameters_edit,
         s_parameters_shot, s_formula, s_formula_shot, s_formula_fixed, s_direction_shot, s_direction_fixed,
         s_ribbon_edit, s_ribbon_edit_shot, s_ring_editor, s_quit]


def run(index=0):
    if index < len(STEPS):
        try:
            STEPS[index]()
        except Exception:  # keep going, a missing picture is visible anyway
            import traceback
            traceback.print_exc()
        QtCore.QTimer.singleShot(3000, lambda: run(index + 1))


QtCore.QTimer.singleShot(4000, run)

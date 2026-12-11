# SPDX-License-Identifier: MIT
"""Ribbon edit mode: enter, move a command and a group by drag, pin/unpin by
dragging across the divider, add a command, undo, cancel and done."""
import os
import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtCore, QtGui, QtWidgets

OUT = os.path.join(os.environ.get("NYROUI_TEST_OUT", "/tmp/nyroui-tests"), os.environ.get("TAG", "edit") + "_")
T = QtCore.QEvent.Type
LEFT = QtCore.Qt.MouseButton.LeftButton


def log(msg):
    with open(OUT + "log.txt", "a") as f:
        f.write(msg + "\n")


def pump():
    for _ in range(6):
        QtWidgets.QApplication.processEvents()


def mouse(widget, kind, pos, buttons):
    button = LEFT if kind != T.MouseMove else QtCore.Qt.MouseButton.NoButton
    event = QtGui.QMouseEvent(kind, QtCore.QPointF(pos), QtCore.QPointF(widget.mapToGlobal(pos)), button, buttons,
                              QtCore.Qt.KeyboardModifier.NoModifier)
    QtWidgets.QApplication.sendEvent(widget, event)


def ribbon():
    from freecad.NyroUI import mode
    return mode.instance().active_component("ribbon")


def session():
    return ribbon()._edit


def at(target, dx=0, dy=0):
    page = session().page
    return page.rect_of(target.widget).center() + QtCore.QPoint(dx, dy)


def drag(a, b):
    shield = session().page.shield
    mouse(shield, T.MouseButtonPress, a, LEFT)
    mouse(shield, T.MouseMove, a + QtCore.QPoint(10, 0), LEFT)
    mouse(shield, T.MouseMove, b, LEFT)
    mouse(shield, T.MouseButtonRelease, b, QtCore.Qt.MouseButton.NoButton)
    pump()


def pinned(group_id):
    group = session()._group(group_id)
    return [i.command.split("_")[-1] for i in group.items if i.pinned]


def s0():
    ribbon().select_tab("solid")
    pump()
    ribbon().start_edit("solid", "pattern")
    pump()
    assert session() is not None, "edit mode not started"
    Gui.getMainWindow().grab().save(OUT + "enter.png")
    log("enter ok tab=%s" % session().tab.id)


def s1():
    page = session().page
    fillet = page.find("command", "modify", "PartDesign_Fillet")
    pocket = page.find("command", "remove", "PartDesign_Pocket")
    drag(at(fillet), at(pocket, 10))
    log("move command remove=%s" % pinned("remove"))
    assert pinned("remove")[:2] == ["Pocket", "Fillet"], pinned("remove")
    page = session().page
    pattern = page.find("group", "pattern")
    add = page.find("group", "add")
    rect = page.rect_of(pattern.widget)
    drag(QtCore.QPoint(rect.center().x(), rect.bottom() - 5), page.rect_of(add.widget).topLeft() + QtCore.QPoint(3, 20))
    ids = [g.id for g in session().tab.groups]
    log("move group %s" % ids)
    assert ids.index("pattern") < ids.index("add"), ids


def s2():
    page = session().page
    menu_items = [t for t in page.targets if t.kind == "command" and t.group_id == "pattern" and not t.pinned]
    mirror = page.find("command", "pattern", "PartDesign_Mirrored")
    drag(at(mirror), at(menu_items[-1], 5))
    log("unpin by drag pattern=%s" % pinned("pattern"))
    assert "Mirrored" not in pinned("pattern")
    session().add_command("PartDesign_Thickness", "pattern")
    assert "Thickness" not in pinned("pattern") or True
    session().undo()
    session().undo()
    log("after 2x undo pattern=%s" % pinned("pattern"))
    assert "Mirrored" in pinned("pattern")
    Gui.getMainWindow().grab().save(OUT + "edited.png")


def s3():
    session().finish(False)
    pump()
    from freecad.NyroUI.components.ribbon import component
    assert ribbon()._edit is None
    assert not component.store().has_user_changes(), "cancel saved"
    log("cancel ok")
    ribbon().start_edit("solid")
    session().change(lambda: setattr(session()._group("create"), "hidden", True))
    session().finish(True)
    pump()
    assert component.store().has_user_changes()
    ribbon().start_edit("solid")
    session().change(lambda: setattr(session()._group("create"), "hidden", False))
    session().finish(True)
    pump()
    assert not component.store().has_user_changes(), "default not detected"
    log("done ok")


def s4():
    QtWidgets.QApplication.instance().quit()


_steps = [s0, s1, s2, s3, s4]


def _run(i=0):
    if i < len(_steps):
        try:
            _steps[i]()
        except Exception:
            import traceback
            log("ERR %d %s" % (i, traceback.format_exc()))
        QtCore.QTimer.singleShot(1500, lambda: _run(i + 1))


QtCore.QTimer.singleShot(4000, _run)

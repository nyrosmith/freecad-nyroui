# SPDX-License-Identifier: MIT
# Ribbon context menu: unpin by right click on a button, pin again from the
# group menu (the command must not run), disabled button, empty area,
# "Customize ribbon..." starts the edit mode. Run with an English UI and
# the default layout. Env: TAG (default "ctx"), NYROUI_TEST_OUT.
import os, json, FreeCAD as App, FreeCADGui as Gui
from PySide import QtCore, QtGui, QtWidgets
from PySide6.QtTest import QTest
TAG=os.environ.get("TAG","ctx"); OUT=os.environ.get("NYROUI_TEST_OUT","/tmp/nyroui-tests")+"/"; os.makedirs(OUT, exist_ok=True)
mw=Gui.getMainWindow(); app=QtWidgets.QApplication.instance()
def shot(n, h=330):
    app.processEvents(); img=QtGui.QGuiApplication.primaryScreen().grabWindow(0); img.copy(0,0,img.width(),h).save(OUT+TAG+"_"+n+".png")
def log(m): open(OUT+TAG+"_log.txt","a").write(m+"\n")
def bar(): return mw.findChild(QtWidgets.QWidget,"NyroUIRibbon")
def tabbtn(n): return [b for b in bar().findChildren(QtWidgets.QToolButton) if b.objectName()=="NyroUITab" and b.text()==n][0]
def visible_cmds():
    from freecad.NyroUI.components.ribbon.buttons import CommandButton
    page=bar().body.currentWidget()
    return [b.command_id for b in page.findChildren(CommandButton) if b.isVisible()]
def btn(cid):
    from freecad.NyroUI.components.ribbon.buttons import CommandButton
    return [b for b in bar().body.currentWidget().findChildren(CommandButton) if b.command_id==cid and b.isVisible()][0]
def rclick(w, local=None):
    local = local or w.rect().center()
    ev=QtGui.QContextMenuEvent(QtGui.QContextMenuEvent.Reason.Mouse, local, w.mapToGlobal(local))
    app.sendEvent(w, ev)
def popup_texts():
    m=app.activePopupWidget()
    return [a.text() for a in m.actions()] if isinstance(m, QtWidgets.QMenu) else None
def choose(text, name):
    """Screenshot of the open menu, then triggers the entry `text` (None: just close)."""
    def f():
        shot(name); m=app.activePopupWidget(); log("%s menu: %s" % (name, popup_texts()))
        if not isinstance(m, QtWidgets.QMenu):
            log("ERR %s: no menu open" % name); return
        hit=[a for a in m.actions() if a.text()==text]
        menus=[w for w in app.topLevelWidgets() if isinstance(w, QtWidgets.QMenu) and w.isVisible()]
        log("%s open menus: %d" % (name, len(menus)))
        if hit:
            # Choose like a user (the ribbon acts on what exec() returns).
            m.setActiveAction(hit[0]); QTest.keyClick(m, QtCore.Qt.Key_Return)
        else:
            m.close()
            if text is not None: log("ERR no entry %r" % text)
    return f
def user_layout():
    from freecad.NyroUI.components.ribbon.component import store
    s=store(); return json.load(open(s.user_path)) if s.has_user_changes() else None
def item_state(tab,group,cmd):
    d=user_layout()
    for t in d["tabs"]+d.get("context_tabs",[]):
        if t["id"]==tab:
            for g in t["groups"]:
                if g["id"]==group:
                    for i in g["items"]:
                        if i["command"]==cmd: return i
s=[]
def s0():
    from freecad.NyroUI import mode
    if not mode.instance().is_active: mode.instance().activate()
    App.newDocument("T"); g=QtGui.QGuiApplication.primaryScreen().geometry(); mw.setGeometry(0,0,g.width(),g.height())
s.append(s0)
s.append(lambda: log("command registered: %s" % ("NyroUI_CustomizeRibbon" in Gui.listCommands())))
s.append(lambda: tabbtn("Solid").click())
# 1. unpin Revolve via right click on its button
def a1():
    log("before: %s" % visible_cmds())
    QtCore.QTimer.singleShot(600, choose("Move to group menu", "1_button"))
    rclick(btn("PartDesign_Revolution"))
s.append(a1)
def a2():
    log("after unpin: %s | json %s" % (visible_cmds(), item_state("solid","add","PartDesign_Revolution")))
    if "PartDesign_Revolution" in visible_cmds(): log("ERR revolve still visible")
    shot("2_after_unpin", 170)
s.append(a2)
# 3. right click Revolve in the Add menu -> pin again
def a3():
    b=[x for x in bar().body.currentWidget().findChildren(QtWidgets.QToolButton) if x.objectName()=="NyroUIGroupMenu" and x.isVisible() and x.text().startswith("Add")][0]
    def inmenu():
        m=app.activePopupWidget(); log("add menu: %s" % popup_texts())
        act=[a for a in m.actions() if a.text()=="Revolution" or "Revol" in a.text()][0]
        r=m.actionGeometry(act); p=r.center()
        shot("3_menu")
        QtCore.QTimer.singleShot(600, choose("Pin to ribbon", "3_menu_ctx"))
        for t in (QtCore.QEvent.Type.MouseButtonPress, QtCore.QEvent.Type.MouseButtonRelease):
            app.sendEvent(m, QtGui.QMouseEvent(t, QtCore.QPointF(p), QtCore.QPointF(m.mapToGlobal(p)), QtCore.Qt.MouseButton.RightButton, QtCore.Qt.MouseButton.RightButton, QtCore.Qt.KeyboardModifier.NoModifier))
    QtCore.QTimer.singleShot(600, inmenu)
    b.showMenu()
s.append(a3)
def a4():
    log("after pin: %s | json %s" % (visible_cmds(), item_state("solid","add","PartDesign_Revolution")))
    if "PartDesign_Revolution" not in visible_cmds(): log("ERR revolve not pinned")
    if App.ActiveDocument.Objects: log("ERR right click in the menu ran a command")
    if [w for w in app.topLevelWidgets() if isinstance(w, QtWidgets.QMenu) and w.isVisible()]: log("ERR group menu still open")
    shot("4_after_pin", 170)
s.append(a4)
# 5. disabled button (Pocket disabled without body?) -> check menu has pin entry
def a5():
    tabbtn("Primitives").click(); app.processEvents()
    b=btn("Part_Cut"); log("cut enabled %s" % b.isEnabled())
    grp=b.parentWidget()
    while grp.objectName()!="NyroUIRibbonGroup": grp=grp.parentWidget()
    QtCore.QTimer.singleShot(600, choose(None, "5_disabled"))
    rclick(grp, b.mapTo(grp, b.rect().center()))
s.append(a5)
# 6. empty area of page
def a6():
    page=bar().body.currentWidget()
    QtCore.QTimer.singleShot(600, choose(None, "6_empty"))
    rclick(page, QtCore.QPoint(page.width()-50, 40))
s.append(a6)
# 7. Customize ribbon... starts the edit mode
def a7():
    def ed():
        from freecad.NyroUI import mode
        ribbon=mode.instance().active_component("ribbon"); shot("7_edit_mode", 700)
        log("edit mode: %s" % ribbon.is_editing)
        if not ribbon.is_editing: log("ERR edit mode not started")
        else: ribbon._edit.finish(False)
    QtCore.QTimer.singleShot(2000, ed)
    QtCore.QTimer.singleShot(600, choose("Customize ribbon...", "7_ctx"))
    rclick(bar().body.currentWidget(), QtCore.QPoint(bar().body.currentWidget().width()-50, 40))
s.append(a7)
def end():
    for d in list(App.listDocuments()): App.closeDocument(d)
    app.quit()
s.append(end)
def _run(i=0):
    if i < len(s):
        try: s[i]()
        except Exception:
            import traceback; log("ERR step %d: %s" % (i, traceback.format_exc()))
        QtCore.QTimer.singleShot(2500, lambda: _run(i+1))
QtCore.QTimer.singleShot(3000, _run)

# SPDX-License-Identifier: MIT
# Quick edits in the open ring menu: right click on a button -> Replace (command
# popover), right click on a free place -> Add (the same command again: duplicates
# are allowed), Remove, and Remove in an automatic ring (the workbench's
# automatic rings become own rings). Env: TAG (default "quick"), NYROUI_TEST_OUT.
import os, json, FreeCAD as App, FreeCADGui as Gui
from PySide import QtCore, QtGui, QtWidgets
from PySide6.QtTest import QTest
TAG=os.environ.get("TAG","quick"); OUT=os.environ.get("NYROUI_TEST_OUT","/tmp/nyroui-tests")+"/"; os.makedirs(OUT, exist_ok=True)
mw=Gui.getMainWindow(); app=QtWidgets.QApplication.instance()
def log(m): open(OUT+TAG+"_log.txt","a").write(m+"\n")
def shot(n):
    app.processEvents(); QtGui.QGuiApplication.primaryScreen().grabWindow(0).save(OUT+TAG+"_"+n+".png")
def ring():
    w=app.activePopupWidget(); return w if w is not None and w.objectName()=="NyroUIRingMenu" else None
def component():
    from freecad.NyroUI import mode
    return mode.instance().active_component("ringmenu")
def store():
    from freecad.NyroUI.components.ringmenu.component import store as s
    return s()
def stored():
    s=store(); return json.load(open(s.user_path)) if s.has_user_changes() else None
def stored_ring(ring_id):
    d=stored(); return next((r for r in d["contexts"] if r["id"]==ring_id), None) if d else None
def center_view():
    v=mw.centralWidget(); return v.mapToGlobal(v.rect().center())
def open_ring():
    QtGui.QCursor.setPos(center_view()); mw.activateWindow(); app.processEvents()
    Gui.runCommand("NyroUI_RingMenu"); app.processEvents()
    return ring()
def right_click(r, point):
    p=QtCore.QPointF(point)
    app.sendEvent(r, QtGui.QMouseEvent(QtCore.QEvent.Type.MouseButtonRelease, p, QtCore.QPointF(r.mapToGlobal(point)),
        QtCore.Qt.MouseButton.RightButton, QtCore.Qt.MouseButton.NoButton, QtCore.Qt.KeyboardModifier.NoModifier))
def choose(prefix, name, then=None):
    """Picks the context menu entry starting with prefix."""
    def f():
        m=app.activePopupWidget()
        if not isinstance(m, QtWidgets.QMenu): log("ERR %s: no context menu" % name); return
        texts=[a.text() for a in m.actions()]; log("%s menu: %s" % (name, texts))
        shot(name)
        hit=[a for a in m.actions() if a.text().startswith(prefix)]
        if not hit: log("ERR %s: no entry %r" % (name, prefix)); m.close(); return
        m.setActiveAction(hit[0]); QTest.keyClick(m, QtCore.Qt.Key_Return)
        if then: QtCore.QTimer.singleShot(800, then)
    return f
def pick(command_id, name):
    def f():
        from freecad.NyroUI.prefs.ring_popover import CommandPopover
        pops=[w for w in app.topLevelWidgets() if isinstance(w, CommandPopover) and w.isVisible()]
        if not pops: log("ERR %s: no command popover" % name); return
        p=pops[0]; shot(name)
        items=[p.list.item(i) for i in range(p.list.count()) if p.list.item(i).data(QtCore.Qt.ItemDataRole.UserRole)]
        hit=[i for i in items if i.data(QtCore.Qt.ItemDataRole.UserRole)==command_id] or items[:1]
        log("%s: %d commands offered, picking %s" % (name, len(items), hit[0].data(QtCore.Qt.ItemDataRole.UserRole)))
        p._clicked(hit[0])
    return f
state={}
s=[]
def s0():
    from freecad.NyroUI import mode
    if store().has_user_changes(): store().reset()
    if mode.instance().is_active: mode.instance().deactivate()
    mode.instance().activate()
    doc=App.newDocument("T")
    g=QtGui.QGuiApplication.primaryScreen().geometry(); mw.setGeometry(0,0,g.width(),g.height())
    body=doc.addObject("PartDesign::Body","Body"); body.newObject("PartDesign::AdditiveBox","Box"); doc.recompute()
    Gui.activateWorkbench("PartDesignWorkbench"); Gui.SendMsgToActiveView("ViewFit")
    for w in app.topLevelWidgets():
        if isinstance(w, QtWidgets.QDialog) and w.isVisible(): w.close()
s.append(s0)
# 1. replace the first button
def s1():
    Gui.Selection.clearSelection(); r=open_ring()
    if r is None: log("ERR no ring"); return
    ring_model=component()._shown[0]; state["id"]=ring_model.id
    log("ring %s items %s" % (ring_model.id, [i.command or i.title for i in ring_model.items]))
    QtCore.QTimer.singleShot(600, choose("Replace", "1_ctx", pick("Std_ViewFitAll", "1_popover")))
    right_click(r, r._ring_center(0).toPoint())
s.append(s1)
def s2():
    r=ring(); log("reopened: %s" % (r is not None))
    d=stored_ring(state["id"]); first=d["items"][0] if d else None
    log("stored first item %s" % first)
    if not first or first.get("command")!="Std_ViewFitAll": log("ERR replace not stored")
    if r is None: return
    used={e.slot for e in r._entries}; free=[x for x in range(8) if x not in used]
    if not free: log("ERR no free place"); r.close(); return
    state["slot"]=free[0]
    from freecad.NyroUI.components.ringmenu.ring import RING_RADIUS, _slot_angle
    point=r._point(_slot_angle(free[0]), RING_RADIUS).toPoint()
    QtCore.QTimer.singleShot(600, choose("Add command", "2_ctx", pick("Std_ViewFitAll", "2_popover")))
    right_click(r, point)
s.append(s2)
def s3():
    d=stored_ring(state["id"]); cmds=[i.get("command") for i in d["items"]]
    log("after add: %s" % cmds)
    state["count"]=cmds.count("Std_ViewFitAll")
    if state["count"]<2: log("ERR duplicate not added")
    r=ring()
    if r is None: log("ERR ring not reopened"); return
    index=next(n for n,e in enumerate(r._entries) if e.slot==state["slot"])
    QtCore.QTimer.singleShot(600, choose("Remove", "3_ctx"))
    right_click(r, r._ring_center(index).toPoint())
s.append(s3)
def s4():
    d=stored_ring(state["id"]); cmds=[i.get("command") for i in d["items"]]
    log("after remove: %s" % cmds)
    if cmds.count("Std_ViewFitAll")!=state["count"]-1 or state["slot"] in [i.get("slot") for i in d["items"]]: log("ERR remove failed")
    if ring() is not None: ring().close()
    # 5. automatic ring of a workbench without own rings
    Gui.activateWorkbench("MeshWorkbench")
s.append(s4)
def s5():
    Gui.Selection.clearSelection(); r=open_ring()
    if r is None: log("ERR no automatic ring"); return
    log("automatic ring %s" % component()._shown[0].id)
    QtCore.QTimer.singleShot(600, choose("Remove", "5_ctx"))
    right_click(r, r._ring_center(0).toPoint())
s.append(s5)
def s6():
    d=stored(); mesh=[r for r in d["contexts"] if "MeshWorkbench" in r.get("workbenches",[])]
    log("mesh rings stored: %s" % [(r["id"], r.get("selection"), len(r["items"])) for r in mesh])
    if len(mesh)<2: log("ERR automatic rings not kept as own rings")
    if ring() is not None: ring().close()
s.append(s6)
def end():
    store().reset()
    for d in list(App.listDocuments()): App.closeDocument(d)
    app.quit()
s.append(end)
def _run(i=0):
    if i < len(s):
        try: s[i]()
        except Exception:
            import traceback; log("ERR step %d: %s" % (i, traceback.format_exc()))
        QtCore.QTimer.singleShot(3000, lambda: _run(i+1))
QtCore.QTimer.singleShot(3000, _run)
